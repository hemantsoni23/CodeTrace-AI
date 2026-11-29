import * as vscode from 'vscode';
import { randomUUID } from 'node:crypto';
import { BackendClient, Inspection } from './backendClient';
import { Finding, JobSummary, ReviewJob, Scope } from './apiTypes';
import { ClientError } from './credentials';
import { editorLine, resolveWorkspacePath } from './navigation';
import { pending, retryable, reviewText } from './reviews';

type Item = JobItem | FindingItem | vscode.TreeItem;
class JobItem extends vscode.TreeItem {
  constructor(readonly job: JobSummary, selected: boolean) {
    super(`${job.scope} · ${job.status} · ${job.id.slice(0, 8)}`, selected ? vscode.TreeItemCollapsibleState.Expanded : vscode.TreeItemCollapsibleState.None);
    this.id = job.id; this.description = job.cancel_requested ? 'cancelling' : job.stage ?? undefined;
    this.tooltip = `${job.id}\n${job.created_at}\nSnapshot ${job.snapshot_hash}`;
    this.command = { command: 'codetrace.openReview', title: 'Open review', arguments: [job.id] };
    this.contextValue = pending(job) ? 'pendingReview' : retryable(job) ? 'retryableReview' : 'completedReview';
    this.iconPath = new vscode.ThemeIcon(pending(job) ? 'sync~spin' : job.status === 'completed' ? 'check' : 'circle-slash');
  }
}
class FindingItem extends vscode.TreeItem {
  constructor(readonly finding: Finding) {
    super(`${finding.rule_id} · ${finding.path}:${finding.line_start}`);
    this.id = finding.id; this.tooltip = `${finding.title}\n${finding.id}\nSource: ${finding.source_attribution}`;
    this.iconPath = new vscode.ThemeIcon('warning');
    this.command = { command: 'codetrace.openFinding', title: 'Open evidence', arguments: [finding.id] };
  }
}

interface Host {
  connection(): Promise<{ client: BackendClient; root: string }>;
  inspection(): Promise<Inspection>;
  snapshot(file: string, content: string): vscode.Uri;
  report(error: unknown): void;
}

export class ReviewViews implements vscode.TreeDataProvider<Item>, vscode.Disposable {
  private changed = new vscode.EventEmitter<void>();
  readonly onDidChangeTreeData = this.changed.event;
  private documentChanged = new vscode.EventEmitter<vscode.Uri>();
  private view = vscode.window.createTreeView('codetrace.reviews', { treeDataProvider: this });
  private items: JobSummary[] = [];
  private selected?: ReviewJob;
  private epoch = 0;
  private timer?: ReturnType<typeof setTimeout>;
  private busy = false;
  private attempt?: { body: string; key: string };
  private retryAttempt?: { id: string; key: string };

  constructor(context: vscode.ExtensionContext, private host: Host) {
    this.view.message = 'Review saved changes or open a persisted review by ID.';
    context.subscriptions.push(this, this.view, vscode.workspace.registerTextDocumentContentProvider('codetrace-review', {
      onDidChange: this.documentChanged.event,
      provideTextDocumentContent: uri => this.selected && uri.path === `/${this.selected.id}.txt`
        ? reviewText(this.selected) : 'Review selection changed. Open this review by ID to refresh its metadata.',
    }));
    const commands: Record<string, (...args: any[]) => unknown> = {
      review: (scope?: Scope) => this.start(scope), refreshReviews: () => this.refresh(),
      openReview: (id?: string | JobItem) => this.open(typeof id === 'string' ? id : id?.job.id),
      cancelReview: (item?: JobItem) => this.mutate('cancel', item?.job.id),
      retryReview: (item?: JobItem) => this.mutate('retry', item?.job.id),
      openFinding: (id?: string) => this.openFinding(id),
      openReviewDashboard: () => this.dashboard(),
    };
    for (const [name, handler] of Object.entries(commands)) context.subscriptions.push(vscode.commands.registerCommand(`codetrace.${name}`, async (...args: any[]) => {
      try { return await handler(...args); } catch (error) { this.fail(error); throw error; }
    }));
  }

  getTreeItem(item: Item): vscode.TreeItem { return item; }
  getChildren(item?: Item): Item[] {
    if (!item) {
      const jobs = [...this.items];
      if (this.selected && !jobs.some(job => job.id === this.selected!.id)) jobs.unshift(this.selected);
      return jobs.map(job => new JobItem(job.id === this.selected?.id ? this.selected : job, job.id === this.selected?.id));
    }
    if (item instanceof JobItem && item.job.id === this.selected?.id) {
      const result = this.selected.result;
      if (!result) return [new vscode.TreeItem(this.selected.error_code ?? this.selected.stage ?? this.selected.status)];
      const findings = (result.findings ?? []).map(finding => new FindingItem(finding));
      return findings.length ? findings : [new vscode.TreeItem(`${result.checks_run} checks · ${result.summary}`)];
    }
    return [];
  }

  async refresh(): Promise<void> {
    const epoch = this.epoch;
    const { client } = await this.host.connection();
    const page = await client.jobs();
    if (epoch !== this.epoch) return;
    this.items = page.items; this.changed.fire();
    this.view.message = `Latest ${page.items.length} of ${page.total} persisted reviews. Open an older run by ID. No model required.`;
  }

  private uri(id: string) { return vscode.Uri.from({ scheme: 'codetrace-review', path: `/${id}.txt` }); }

  private async open(id?: string): Promise<ReviewJob | undefined> {
    id ??= await vscode.window.showInputBox({ prompt: 'Open a review UUID from this registered repository', ignoreFocusOut: true });
    if (!id) return;
    clearTimeout(this.timer);
    const epoch = ++this.epoch;
    this.selected = undefined; this.changed.fire();
    const { client } = await this.host.connection();
    const job = await client.job(id.trim());
    if (epoch !== this.epoch) return;
    this.update(job);
    await this.refresh();
    if (epoch !== this.epoch) return;
    await vscode.window.showTextDocument(await vscode.workspace.openTextDocument(this.uri(job.id)), { preview: true });
    if (pending(job)) this.poll(client, job.id, epoch);
    return job;
  }

  private update(job: ReviewJob): void {
    const previous = this.selected;
    this.selected = job;
    this.items = this.items.map(item => item.id === job.id ? job : item);
    this.changed.fire();
    if (previous && previous.id !== job.id) this.documentChanged.fire(this.uri(previous.id));
    this.documentChanged.fire(this.uri(job.id));
  }

  private poll(client: BackendClient, id: string, epoch: number): void {
    this.timer = setTimeout(() => void (async () => {
      try {
        const job = await client.job(id);
        if (epoch !== this.epoch) return;
        this.update(job);
        if (pending(job)) this.poll(client, id, epoch);
        else await this.refresh();
      } catch (error) { if (epoch === this.epoch) this.fail(error); }
    })(), 1000);
  }

  private async start(scope?: Scope): Promise<ReviewJob | undefined> {
    if (this.busy) return;
    if (scope !== undefined && !['staged', 'unstaged', 'untracked'].includes(scope)) throw new Error('Choose staged, unstaged or explicit untracked scope.');
    scope ??= (await vscode.window.showQuickPick([
      { label: 'Unstaged', description: 'Index → saved files', scope: 'unstaged' as const },
      { label: 'Staged', description: 'HEAD → index', scope: 'staged' as const },
      { label: 'Untracked', description: 'Select up to 20 explicit files', scope: 'untracked' as const },
    ], { placeHolder: 'Review saved Python changes with deterministic PY001' }))?.scope;
    if (!scope) return;
    this.busy = true;
    const epoch = this.epoch;
    try {
      const inspection = await this.host.inspection();
      const { client, root } = await this.host.connection();
      let paths: string[] = [];
      if (scope === 'untracked') {
        const selected = await vscode.window.showQuickPick(inspection.unstaged.untracked.map(label => ({ label })), { canPickMany: true, placeHolder: 'Select 1–20 untracked files for this review' });
        if (!selected?.length) return;
        if (selected.length > 20) throw new Error('Select at most 20 untracked files.');
        paths = selected.map(item => item.label).sort();
        for (const file of paths) await resolveWorkspacePath(root, file);
      }
      if (epoch !== this.epoch || client.repositoryId !== inspection.repository.id) throw new ClientError('REQUEST_CANCELLED', 'Repository selection changed.');
      const input = { scope, paths, snapshot_hash: scope === 'untracked' ? null : inspection[scope].snapshot_hash };
      const body = JSON.stringify({ repository_id: inspection.repository.id, ...input });
      if (this.attempt?.body !== body) this.attempt = { body, key: randomUUID() };
      const job = await client.startReview(input, this.attempt.key);
      this.attempt = undefined;
      if (epoch !== this.epoch) return;
      await this.open(job.id);
      return job;
    } finally { this.busy = false; }
  }

  private async mutate(action: 'cancel' | 'retry', id = this.selected?.id): Promise<ReviewJob | undefined> {
    if (this.busy) return;
    if (!id) throw new Error('Open a review first.');
    this.busy = true;
    const epoch = this.epoch;
    try {
      const { client } = await this.host.connection();
      if (action === 'retry' && this.retryAttempt?.id !== id) this.retryAttempt = { id, key: randomUUID() };
      const job = await client.changeJob(id, action, action === 'retry' ? this.retryAttempt!.key : undefined);
      if (action === 'retry') this.retryAttempt = undefined;
      if (epoch !== this.epoch) return;
      await this.open(job.id);
      return job;
    } finally { this.busy = false; }
  }

  private async openFinding(id?: string): Promise<void> {
    const selected = this.selected;
    if (!selected) throw new Error('Open a completed review first.');
    id ??= (await vscode.window.showQuickPick((selected.result?.findings ?? []).map(finding => ({ label: `${finding.rule_id} · ${finding.path}:${finding.line_start}`, description: finding.title, id: finding.id })), { placeHolder: 'Open validated after-side evidence' }))?.id;
    if (!id) return;
    const epoch = this.epoch;
    const { client, root } = await this.host.connection();
    const { file, finding } = await client.evidence(selected.id, id);
    await resolveWorkspacePath(root, file.path);
    if (epoch !== this.epoch || selected.id !== this.selected?.id) throw new ClientError('REQUEST_CANCELLED', 'Review selection changed.');
    const uri = this.host.snapshot(file.path, file.after);
    const document = await vscode.workspace.openTextDocument(uri);
    const start = editorLine(finding.line_start, document.lineCount), end = editorLine(finding.line_end, document.lineCount);
    await vscode.window.showTextDocument(document, { preview: true, selection: new vscode.Range(start, 0, end, document.lineAt(end).text.length) });
  }

  private async dashboard(): Promise<void> {
    const { client } = await this.host.connection();
    const address = new URL(client.address.href);
    if (this.selected) address.hash = `review=${this.selected.id}`;
    await vscode.env.openExternal(vscode.Uri.parse(address.href));
  }

  private fail(error: unknown): void {
    if (error instanceof ClientError && error.code === 'REQUEST_CANCELLED') return;
    this.view.message = error instanceof Error ? error.message : 'Review request failed. Refresh reviews.';
    this.host.report(error);
  }

  reset(): void {
    this.epoch++; clearTimeout(this.timer);
    const previous = this.selected;
    this.selected = undefined;
    if (previous) this.documentChanged.fire(this.uri(previous.id)); this.items = []; this.changed.fire();
    this.attempt = undefined; this.retryAttempt = undefined;
    this.view.message = 'Connection closed. Backend jobs continue. Reconnect, then refresh reviews or open a review ID.';
  }
  dispose(): void { this.reset(); this.changed.dispose(); this.documentChanged.dispose(); }
}
