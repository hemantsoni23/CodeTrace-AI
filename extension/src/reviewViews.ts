import * as vscode from 'vscode';
import { randomUUID } from 'node:crypto';
import { BackendClient, Inspection } from './backendClient';
import { Finding, JobSummary, ReviewJob, Scope, HistoryFilters, FindingFeedback, LocalModelOptions, ContextOptions, IndexedSourceRequest } from './apiTypes';
import { ClientError } from './credentials';
import { editorLine, resolveWorkspacePath } from './navigation';
import { pending, retryable, reviewText, emptyFindingFilters, FindingFilters, matchesFinding, normalizeFindingFilters } from './reviews';
import { comparisonText, sameReviewTarget, visibleComparisonGroups } from './comparison';
import { ReviewComparison } from './apiTypes';
import { ProvenanceReport } from './apiTypes';
import { adapterCapabilitiesText, provenanceText } from './provenance';
import { selectLocalModel } from './modelSelection';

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
  private filters: HistoryFilters = {};
  private total = 0;
  private listEpoch = 0;
  private feedback: Record<string, FindingFeedback> = {};
  private timer?: ReturnType<typeof setTimeout>;
  private busy = false;
  private attempt?: { body: string; key: string };
  private retryAttempt?: { id: string; key: string };
  private findingFilters: FindingFilters = { ...emptyFindingFilters };
  private comparison?: ReviewComparison;
  private comparisonIds?: { baseline: string; candidate: string };
  private comparisonEpoch = 0;
  private comparisonRequest?: AbortController;
  private comparisonStatus = '';

  constructor(context: vscode.ExtensionContext, private host: Host) {
    this.view.message = 'Review saved changes or open a persisted review by ID.';
    context.subscriptions.push(this, this.view, vscode.workspace.registerTextDocumentContentProvider('codetrace-review', {
      onDidChange: this.documentChanged.event,
      provideTextDocumentContent: uri => this.selected && uri.path === `/${this.selected.id}.txt`
        ? reviewText(this.selected, this.findingFilters) + '\n\nFeedback (latest explicit ratings; not ground truth):\n' + Object.values(this.feedback).map(item => `${item.finding_id}: ${item.rating} (${item.updated_at})`).join('\n') : 'Review selection changed. Open this review by ID to refresh its metadata.',
    }), vscode.workspace.registerTextDocumentContentProvider('codetrace-comparison', {
      onDidChange: this.documentChanged.event,
      provideTextDocumentContent: () => this.comparison ? comparisonText(this.comparison, this.findingFilters, this.comparisonStatus) : 'Comparison cleared or unavailable. Compare or refresh the saved review IDs to recheck retained history.',
    }));
    const commands: Record<string, (...args: any[]) => unknown> = {
      review: (scope?: Scope) => this.start(scope), reviewModel: () => this.startModel(), refreshReviews: () => { this.invalidateComparison(); return this.refresh(); },
      openReview: (id?: string | JobItem) => this.open(typeof id === 'string' ? id : id?.job.id),
      cancelReview: (item?: JobItem) => this.mutate('cancel', item?.job.id),
      retryReview: (item?: JobItem) => this.mutate('retry', item?.job.id),
      openFinding: (id?: string) => this.openFinding(id),
      openReviewDashboard: () => this.dashboard(),
      filterReviews: () => this.filter(), nextReviewPage: () => this.page(20), previousReviewPage: () => this.page(-20),
      rateFinding: (id?: string, rating?: FindingFeedback['rating']) => this.rate(id, rating),
      deleteReview: () => this.remove(false), clearReviewHistory: () => this.remove(true),
      configureRetention: () => this.configureRetention(), searchCode: () => this.searchCode(),
      adapterStatus: () => this.showAdapterSupport(),
      compareReviews: (baseline?: string, candidate?: string) => this.compareReviews(baseline, candidate),
      refreshComparison: () => this.compareReviews(this.comparisonIds?.baseline, this.comparisonIds?.candidate),
      clearComparison: () => this.invalidateComparison(true),
      openComparisonFinding: (job?: string, finding?: string) => this.openComparisonFinding(job, finding),
      filterFindings: (input?: Partial<FindingFilters>, status?: string) => this.filterFindings(input, status),
      clearFindingFilters: () => this.filterFindings({}, ''),
      showProvenance: (scope?: Scope) => this.showProvenance(scope), labelChange: () => this.labelChange(), removeSourceLabel: () => this.removeSourceLabel(),
      openIndexedSource: (input: IndexedSourceRequest) => this.openIndexedSource(input),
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
      const findings = (result.findings ?? []).filter(finding => matchesFinding(finding, this.findingFilters)).map(finding => new FindingItem(finding));
      return findings.length ? findings : [new vscode.TreeItem(`${findings.length}/${result.findings?.length ?? 0} findings match filters · ${result.checks_run} checks · ${result.summary}`)];
    }
    return [];
  }

  async refresh(): Promise<void> {
    const epoch = this.epoch, listEpoch = ++this.listEpoch;
    const { client } = await this.host.connection();
    const page = await client.jobs({ ...this.filters });
    if (epoch !== this.epoch || listEpoch !== this.listEpoch) return;
    this.total = page.total;
    if ((this.filters.offset ?? 0) > 0 && (this.filters.offset ?? 0) >= this.total) { this.filters.offset = 0; return this.refresh(); }
    this.items = page.items; this.changed.fire();
    const selected = this.selected;
    if (selected) {
      try {
        const job = await client.job(selected.id);
        const feedback = await client.feedback(job);
        if (epoch !== this.epoch || listEpoch !== this.listEpoch || this.selected?.id !== selected.id) return;
        this.feedback = Object.fromEntries(feedback.items.map(item => [item.finding_id, item])); this.update(job);
      } catch (error) {
        if (!(error instanceof ClientError && error.code === 'JOB_NOT_FOUND')) throw error;
        if (epoch !== this.epoch || listEpoch !== this.listEpoch) return;
        this.selected = undefined; this.feedback = {}; clearTimeout(this.timer);
        this.documentChanged.fire(this.uri(selected.id)); this.changed.fire();
      }
    }
    this.view.message = `Page ${Math.floor((this.filters.offset ?? 0) / 20) + 1} · ${page.total} matching reviews. Newest first; opened run stays pinned outside filters. Refresh/open to sync feedback.`;
  }

  private uri(id: string) { return vscode.Uri.from({ scheme: 'codetrace-review', path: `/${id}.txt` }); }

  private async open(id?: string): Promise<ReviewJob | undefined> {
    id ??= await vscode.window.showInputBox({ prompt: 'Open a review UUID from this registered repository', ignoreFocusOut: true });
    if (!id) return;
    clearTimeout(this.timer);
    const epoch = ++this.epoch;
    this.selected = undefined; this.feedback = {}; this.changed.fire();
    const { client } = await this.host.connection();
    const job = await client.job(id.trim());
    if (epoch !== this.epoch) return;
    const feedback = await client.feedback(job);
    if (epoch !== this.epoch) return;
    this.feedback = Object.fromEntries(feedback.items.map(item => [item.finding_id, item]));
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
        if (!pending(job)) {
          const feedback = await client.feedback(job);
          if (epoch !== this.epoch) return;
          this.feedback = Object.fromEntries(feedback.items.map(item => [item.finding_id, item]));
        }
        this.update(job);
        if (pending(job)) this.poll(client, id, epoch);
        else await this.refresh();
      } catch (error) { if (epoch === this.epoch) this.fail(error); }
    })(), 1000);
  }

  private async showAdapterSupport() {
    const epoch = this.epoch;
    const { client } = await this.host.connection();
    const value = await client.adapters();
    if (epoch !== this.epoch) throw new ClientError('REQUEST_CANCELLED', 'Repository connection changed.');
    await vscode.window.showTextDocument(this.host.snapshot('provenance/adapter-support.txt', adapterCapabilitiesText(value)), { preview: true });
    return value;
  }

  private comparisonUri() { return vscode.Uri.from({ scheme: 'codetrace-comparison', path: '/comparison.txt' }); }

  private invalidateComparison(clearIds = false) {
    this.comparisonEpoch++; this.comparisonRequest?.abort(); this.comparison = undefined;
    if (clearIds) this.comparisonIds = undefined;
    this.documentChanged.fire(this.comparisonUri());
  }

  private async compareReviews(baseline?: string, candidate?: string): Promise<ReviewComparison | undefined> {
    const epoch = this.comparisonEpoch;
    baseline ??= await vscode.window.showInputBox({ prompt: 'Baseline completed review UUID from this repository', value: this.comparisonIds?.baseline ?? (this.selected?.status === 'completed' ? this.selected.id : ''), ignoreFocusOut: true });
    if (!baseline) return;
    candidate ??= await vscode.window.showInputBox({ prompt: 'Candidate completed review UUID from the same repository', value: this.comparisonIds?.candidate ?? (this.selected?.status === 'completed' && this.selected.id !== baseline ? this.selected.id : ''), ignoreFocusOut: true });
    if (!candidate || epoch !== this.comparisonEpoch) return;
    this.invalidateComparison(); const revision = this.comparisonEpoch;
    this.comparisonIds = { baseline: baseline.trim().toLowerCase(), candidate: candidate.trim().toLowerCase() };
    const ids = this.comparisonIds, controller = new AbortController(); this.comparisonRequest = controller;
    return vscode.window.withProgress({ location: vscode.ProgressLocation.Notification, title: 'Comparing saved CodeTrace reviews', cancellable: true }, async (_progress, token) => {
      const cancellation = token.onCancellationRequested(() => controller.abort());
      try {
        const { client } = await this.host.connection();
        const value = await client.compareReviews(ids.baseline, ids.candidate, controller.signal);
        if (controller.signal.aborted || revision !== this.comparisonEpoch) return;
        this.comparison = value; this.documentChanged.fire(this.comparisonUri());
        await vscode.window.showTextDocument(await vscode.workspace.openTextDocument(this.comparisonUri()), { preview: true });
        return value;
      } catch (error) {
        if (controller.signal.aborted) return;
        if (revision === this.comparisonEpoch) this.invalidateComparison();
        throw error;
      } finally {
        cancellation.dispose(); if (this.comparisonRequest === controller) this.comparisonRequest = undefined;
      }
    });
  }

  private async filterFindings(input?: Partial<FindingFilters>, status = this.comparisonStatus) {
    if (input === undefined) {
      const severity = await vscode.window.showQuickPick(['All severities', 'warning', 'info'], { placeHolder: 'Finding severity' });
      if (!severity) return;
      const category = await vscode.window.showQuickPick(['All categories', 'correctness', 'security', 'performance', 'maintainability'], { placeHolder: 'Finding category' });
      if (!category) return;
      const rule = await vscode.window.showQuickPick(['All rules', 'PY001', 'LLM001'], { placeHolder: 'Finding rule' });
      if (!rule) return;
      const path = await vscode.window.showInputBox({ prompt: 'Finding path contains (literal, case-insensitive; blank for all)', value: this.findingFilters.path });
      if (path === undefined) return;
      if (this.comparison) {
        const group = await vscode.window.showQuickPick(['All comparison groups', 'added', 'resolved', 'persisting', 'ambiguous'], { placeHolder: 'Comparison group status' });
        if (!group) return;
        status = group === 'All comparison groups' ? '' : group;
      }
      input = { severity: severity === 'All severities' ? '' : severity, category: category === 'All categories' ? '' : category, rule: rule === 'All rules' ? '' : rule, path };
    }
    if (!['', 'added', 'resolved', 'persisting', 'ambiguous'].includes(status)) throw new Error('Choose a valid comparison group filter.');
    this.findingFilters = normalizeFindingFilters(input); this.comparisonStatus = status; this.comparisonEpoch++; this.comparisonRequest?.abort();
    this.changed.fire(); if (this.selected) this.documentChanged.fire(this.uri(this.selected.id)); this.documentChanged.fire(this.comparisonUri());
    return this.findingFilters;
  }

  private async openComparisonFinding(jobId?: string, findingId?: string) {
    const value = this.comparison, revision = this.comparisonEpoch;
    if (!value) throw new Error('Compare two completed reviews first.');
    const choices = visibleComparisonGroups(value, this.findingFilters, this.comparisonStatus).flatMap(group => [value.baseline, value.candidate].flatMap((job, side) =>
      (side ? group.candidate_finding_ids : group.baseline_finding_ids).map(id => {
        const finding = job.result!.findings!.find(item => item.id === id)!;
        return { label: `${side ? 'Candidate' : 'Baseline'} · ${finding.path}:${finding.line_start}`, description: `${group.status}: ${finding.title}`, jobId: job.id, findingId: id };
      })));
    if (!jobId || !findingId) {
      const choice = await vscode.window.showQuickPick(choices, { placeHolder: 'Recheck the original retained run and saved evidence' });
      if (!choice) return;
      jobId = choice.jobId; findingId = choice.findingId;
    }
    const saved = [value.baseline, value.candidate].find(job => job.id === jobId);
    const original = saved?.result?.findings?.find(finding => finding.id === findingId);
    if (!saved || !original) throw new ClientError('INVALID_FINDING', 'Choose a finding from this comparison.');
    const { client, root } = await this.host.connection();
    let checked: Awaited<ReturnType<BackendClient['evidence']>>;
    try { checked = await client.evidence(saved.id, original.id); }
    catch (error) { if (error instanceof ClientError && error.code === 'JOB_NOT_FOUND') this.invalidateComparison(); throw error; }
    const { job, file, finding } = checked;
    if (!sameReviewTarget(saved, job) || finding.fingerprint !== original.fingerprint) throw new ClientError('EVIDENCE_INVALID', 'The retained review no longer matches this comparison. Refresh comparison.');
    await resolveWorkspacePath(root, file.path);
    if (revision !== this.comparisonEpoch || value !== this.comparison) throw new ClientError('REQUEST_CANCELLED', 'Comparison changed.');
    const document = await vscode.workspace.openTextDocument(this.host.snapshot(file.path, file.after));
    const start = editorLine(finding.line_start, document.lineCount), end = editorLine(finding.line_end, document.lineCount);
    await vscode.window.showTextDocument(document, { preview: true, selection: new vscode.Range(start, 0, end, document.lineAt(end).text.length) });
  }

  private async collectProvenance(scope?: Scope) {
    const epoch = this.epoch;
    const { client, root } = await this.host.connection();
    let hash: string | null = null, paths: string[] = [];
    if (!scope) {
      const choice = await vscode.window.showQuickPick([
        ...(this.selected ? [{ label: 'Selected review snapshot', scope: this.selected.scope, review: true }] : []),
        { label: 'Current unstaged changes', scope: 'unstaged' as const, review: false },
        { label: 'Current staged changes', scope: 'staged' as const, review: false },
        { label: 'Explicit untracked selection', scope: 'untracked' as const, review: false },
      ], { placeHolder: 'Inspect source evidence for an exact saved scope' });
      if (!choice) return;
      scope = choice.scope;
      if (choice.review && this.selected) { hash = this.selected.snapshot_hash; paths = this.selected.paths; }
    }
    if (scope === 'untracked' && !hash) {
      const inspection = await this.host.inspection();
      const selected = await vscode.window.showQuickPick(inspection.unstaged.untracked.map(label => ({ label })), { canPickMany: true, placeHolder: 'Select 1–20 explicit untracked files' });
      if (!selected?.length) return;
      if (selected.length > 20) throw new ClientError('INVALID_SELECTION', 'Select at most 20 paths.');
      paths = selected.map(item => item.label).sort();
      for (const file of paths) await resolveWorkspacePath(root, file);
    }
    const report = await client.provenance(scope, paths, hash);
    if (epoch !== this.epoch) throw new ClientError('REQUEST_CANCELLED', 'Repository connection changed.');
    return { client, report, epoch };
  }

  private async displayProvenance(report: ProvenanceReport) {
    await vscode.window.showTextDocument(this.host.snapshot('provenance/source-labels.txt', provenanceText(report)), { preview: true });
    return report;
  }

  private async showProvenance(scope?: Scope) {
    const current = await this.collectProvenance(scope);
    if (current) return this.displayProvenance(current.report);
  }

  private async labelChange() {
    const current = await this.collectProvenance(); if (!current) return;
    const { client, report, epoch } = current;
    const file = await vscode.window.showQuickPick(report.files.filter(file => file.labelable).map(file => ({ label: file.path, file })), { placeHolder: 'Label a saved change; this is a self-report, not authorship proof' });
    if (!file) return;
    const target = await vscode.window.showQuickPick([
      { label: 'All changed after-side lines in this file', range: null },
      ...file.file.ranges.filter(range => range.end - range.start < 1000).map(range => ({ label: `Changed lines ${range.start}–${range.end}`, range: { start: range.start, end: range.end } })),
    ], { placeHolder: 'Choose file-change or changed-range label' });
    if (!target) return;
    const label = await vscode.window.showQuickPick([
      { label: 'User-labelled human', value: 'user_labelled_human' as const },
      { label: 'User-labelled AI-assisted', value: 'user_labelled_ai' as const },
    ], { placeHolder: 'Record an explicit user label; no agent/model will be inferred' });
    if (!label) return;
    if (epoch !== this.epoch) throw new ClientError('REQUEST_CANCELLED', 'Repository connection changed.');
    await client.labelSource({ scope: report.scope, paths: report.paths, snapshot_hash: report.snapshot_hash, path: file.file.path, range: target.range, label: label.value });
    const updated = await client.provenance(report.scope, report.paths);
    if (epoch === this.epoch) return this.displayProvenance(updated);
  }

  private async removeSourceLabel() {
    const epoch = this.epoch;
    const { client } = await this.host.connection();
    let offset = 0;
    while (epoch === this.epoch) {
      const page = await client.sourceLabels(offset);
      const choice = await vscode.window.showQuickPick([
        ...page.items.map(label => ({ label: `${label.path} · ${label.label}`, description: `${label.scope} · ${label.snapshot_hash.slice(0, 12)}`, detail: label.id, id: label.id, next: false })),
        ...(offset + page.items.length < page.total ? [{ label: 'Next labels page', id: '', next: true }] : []),
      ], { placeHolder: 'Choose a historical source label to remove' });
      if (!choice) return;
      if (choice.next) { offset += 50; continue; }
      if ((await vscode.window.showWarningMessage(`Remove label ${choice.id}? Source, Git and original review results stay intact. Backups can retain this label.`, { modal: true }, 'Remove label')) !== 'Remove label') return;
      if (epoch !== this.epoch) throw new ClientError('REQUEST_CANCELLED', 'Repository connection changed.');
      await client.deleteSourceLabel(choice.id);
      await vscode.window.showInformationMessage('Source label removed. Refresh source evidence to see the latest labels.');
      return;
    }
  }

  private async searchCode() {
    const epoch = this.epoch;
    const { client } = await this.host.connection();
    const query = await vscode.window.showInputBox({ prompt: 'Search indexed filenames, definitions and identifiers; comments and strings are excluded', ignoreFocusOut: true });
    if (!query?.trim()) return;
    const page = await client.search(query);
    if (epoch !== this.epoch) throw new ClientError('REQUEST_CANCELLED', 'Repository connection changed.');
    if (!page.items.length) { await vscode.window.showInformationMessage('No indexed metadata matched. Refresh the Python index in the dashboard if needed.'); return; }
    const selected = await vscode.window.showQuickPick(page.items.map(hit => ({ label: hit.symbol ?? hit.path, description: `${hit.kind} · ${hit.path}`, detail: hit.reasons.join(' '), hit })), { placeHolder: 'Historical metadata; opening checks saved source. First 20 results.' });
    if (!selected || !page.generation_id || !selected.hit.content_hash) return;
    if (epoch !== this.epoch) throw new ClientError('REQUEST_CANCELLED', 'Repository connection changed.');
    return this.openIndexedSource({ generation_id: page.generation_id, path: selected.hit.path, content_hash: selected.hit.content_hash, line_start: selected.hit.line_start ?? 1, line_end: selected.hit.line_end ?? 80 });
  }

  private async openIndexedSource(input: IndexedSourceRequest) {
    const epoch = this.epoch;
    const { client, root } = await this.host.connection();
    const source = await client.indexedSource(input);
    await resolveWorkspacePath(root, source.path);
    if (epoch !== this.epoch) throw new ClientError('REQUEST_CANCELLED', 'Repository connection changed.');
    const text = [`Saved indexed source: ${source.path}:${source.line_start}-${source.line_end}`, `Hash: ${source.content_hash}`, `Generation: ${source.generation_id}`, 'Source matched at read time; later edits need another check.', source.truncated ? 'Excerpt truncated by bounds.' : '', '', ...source.lines.map(line => `${line.line}  ${line.text}`)].join('\n');
    await vscode.window.showTextDocument(this.host.snapshot(`indexed/${source.path}.txt`, text), { preview: true });
    return source;
  }

  private async startModel(): Promise<ReviewJob | undefined> {
    const epoch = this.epoch;
    const { client } = await this.host.connection();
    const options = await selectLocalModel(
      probe => vscode.window.withProgress({ location: vscode.ProgressLocation.Window, title: 'CodeTrace: inspecting local model runtime' }, () => client.inspectModel(probe)),
      {
        runtime: () => vscode.window.showInputBox({ prompt: 'Exact local-only Ollama runtime origin; CodeTrace will not start or install it', value: 'http://127.0.0.1:11434', ignoreFocusOut: true }),
        confirm: async () => (await vscode.window.showInformationMessage('Confirm this runtime is trusted and has cloud features disabled. A bounded saved-code review will be sent to it; validated suggestion text can quote source and is retained in local history.', { modal: true }, 'Confirm local-only')) === 'Confirm local-only',
        choose: async models => (await vscode.window.showQuickPick(models.map(model => ({ label: model.name, description: `${(model.size_bytes / 1e9).toFixed(1)} GB · ${model.digest.slice(0, 12)}`, model: model.name })), { placeHolder: 'Explicitly choose one installed local GGUF model' }))?.model,
        empty: async () => { await vscode.window.showInformationMessage('No supported installed GGUF models were found. Install a model separately, then try again. Deterministic review remains available.'); },
      },
    );
    if (!options) return;
    if (epoch !== this.epoch) throw new ClientError('REQUEST_CANCELLED', 'Repository connection changed.');
    const context = await vscode.window.showQuickPick([
      { label: 'Diff only', mode: 'diff_only' as const, description: 'Bounded changed-line context' },
      { label: 'Diff and Python structure', mode: 'diff_ast' as const, description: 'Add enclosing definitions and imports' },
      { label: 'Diff, structure and related candidates', mode: 'related' as const, description: 'Opt in to checked tracked saved-file excerpts' },
    ], { placeHolder: 'Choose local-model context; related code cannot become finding locations' });
    if (!context) return;
    if (epoch !== this.epoch) throw new ClientError('REQUEST_CANCELLED', 'Repository connection changed.');
    return this.start(undefined, options, { mode: context.mode, max_related_files: 3 });
  }

  private async start(scope?: Scope, localModel?: LocalModelOptions, context?: ContextOptions): Promise<ReviewJob | undefined> {
    if (this.busy) return;
    if (scope !== undefined && !['staged', 'unstaged', 'untracked'].includes(scope)) throw new Error('Choose staged, unstaged or explicit untracked scope.');
    scope ??= (await vscode.window.showQuickPick([
      { label: 'Unstaged', description: 'Index → saved files', scope: 'unstaged' as const },
      { label: 'Staged', description: 'HEAD → index', scope: 'staged' as const },
      { label: 'Untracked', description: 'Select up to 20 explicit files', scope: 'untracked' as const },
    ], { placeHolder: localModel ? `Review saved Python changes with ${localModel.model}` : 'Review saved Python changes with deterministic PY001' }))?.scope;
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
      const input = { provider: localModel ? 'local_model' as const : 'deterministic' as const, ...(localModel ? { local_model: localModel, ...(context ? { context } : {}) } : {}), scope, paths, snapshot_hash: scope === 'untracked' ? null : inspection[scope].snapshot_hash };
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
    const filters = this.findingFilters;
    if (!selected) throw new Error('Open a completed review first.');
    id ??= (await vscode.window.showQuickPick((selected.result?.findings ?? []).filter(finding => matchesFinding(finding, this.findingFilters)).map(finding => ({ label: `${finding.rule_id} · ${finding.path}:${finding.line_start}`, description: finding.title, id: finding.id })), { placeHolder: 'Open validated after-side evidence' }))?.id;
    if (!id) return;
    const epoch = this.epoch;
    const { client, root } = await this.host.connection();
    const { file, finding } = await client.evidence(selected.id, id);
    await resolveWorkspacePath(root, file.path);
    if (epoch !== this.epoch || selected.id !== this.selected?.id || filters !== this.findingFilters) throw new ClientError('REQUEST_CANCELLED', 'Review selection or finding filters changed.');
    const uri = this.host.snapshot(file.path, file.after);
    const document = await vscode.workspace.openTextDocument(uri);
    const start = editorLine(finding.line_start, document.lineCount), end = editorLine(finding.line_end, document.lineCount);
    await vscode.window.showTextDocument(document, { preview: true, selection: new vscode.Range(start, 0, end, document.lineAt(end).text.length) });
  }

  private async filter(): Promise<void> {
    const status = await vscode.window.showQuickPick(['All statuses', 'queued','running','completed','failed','cancelled','interrupted'], { placeHolder: 'History status' });
    if (!status) return;
    const scope = await vscode.window.showQuickPick(['All scopes','staged','unstaged','untracked'], { placeHolder: 'History scope' });
    if (!scope) return;
    const from = await vscode.window.showInputBox({ prompt: 'Created from, inclusive (ISO timestamp with timezone); blank for no limit', value: this.filters.created_from ?? '' });
    if (from === undefined) return;
    const before = await vscode.window.showInputBox({ prompt: 'Created before, exclusive (ISO timestamp with timezone); blank for no limit', value: this.filters.created_before ?? '' });
    if (before === undefined) return;
    for (const date of [from, before]) if (date && (!/(Z|[+-]\d{2}:\d{2})$/i.test(date) || !Number.isFinite(Date.parse(date)))) throw new Error('Use an ISO timestamp with timezone.');
    this.filters = { status: status === 'All statuses' ? undefined : status, scope: scope === 'All scopes' ? undefined : scope, created_from: from ? new Date(from).toISOString() : undefined, created_before: before ? new Date(before).toISOString() : undefined, offset: 0 };
    await this.refresh();
  }
  private async page(delta: number): Promise<void> {
    const offset = Math.max(0, (this.filters.offset ?? 0) + delta);
    if (offset >= this.total && offset !== 0) return;
    this.filters.offset = offset; await this.refresh();
  }
  private async rate(id?: string, rating?: FindingFeedback['rating']) {
    const job = this.selected;
    if (!job) throw new Error('Open a completed review first.');
    const epoch = this.epoch;
    id ??= (await vscode.window.showQuickPick((job.result?.findings ?? []).map(item => ({ label: `${item.path}:${item.line_start}`, description: item.title, id: item.id })), { placeHolder: 'Select finding to rate' }))?.id;
    if (!id) return;
    rating ??= (await vscode.window.showQuickPick([{ label: 'Useful', value: 'useful' as const }, { label: 'Not useful', value: 'not_useful' as const }, { label: 'Unresolved', value: 'unresolved' as const }], { placeHolder: 'Feedback is a usefulness signal, not ground truth' }))?.value;
    if (!rating) return;
    if (epoch !== this.epoch) throw new ClientError('REQUEST_CANCELLED', 'Review selection changed.');
    const { client } = await this.host.connection();
    const value = await client.setFeedback(job.id, id, rating);
    if (epoch === this.epoch) { this.feedback[id] = value; this.documentChanged.fire(this.uri(job.id)); }
    return value;
  }
  private async remove(all: boolean): Promise<void> {
    if (this.busy) return;
    const job = this.selected, epoch = this.epoch;
    if (!all && !job) throw new Error('Open a finished review first.');
    const scope = all ? await vscode.window.showQuickPick(['This repository', 'All repositories'], { placeHolder: 'Clear finished history scope' }) : undefined;
    if (all && !scope) return;
    const answer = await vscode.window.showWarningMessage(`Permanently delete ${all ? `finished history: ${scope}` : `review ${job!.id}`}? Findings, feedback and submission keys are removed. Pending jobs, repository files and independent backups remain.`, { modal: true }, 'Delete history');
    if (answer !== 'Delete history') return;
    if (epoch !== this.epoch) throw new ClientError('REQUEST_CANCELLED', 'Review selection changed.');
    this.busy = true;
    try {
      const { client } = await this.host.connection();
      const result = all ? await client.clearHistory(scope === 'All repositories') : await client.deleteJob(job!.id);
      if (epoch !== this.epoch) return;
      this.reset(); await this.refresh();
      this.view.message = `Deleted ${result.deleted_jobs} finished reviews; ${result.pending_jobs} pending jobs preserved in scope.`;
    } finally { this.busy = false; }
  }
  private async configureRetention(): Promise<void> {
    const { client } = await this.host.connection();
    const policy = await client.retention();
    const maxAge = await vscode.window.showInputBox({ prompt: 'Global maximum finished-job age in days (1–3650); blank disables age retention', value: String(policy.max_age_days ?? '') });
    if (maxAge === undefined) return;
    const maxCount = await vscode.window.showInputBox({ prompt: 'Global maximum finished jobs (1–1000); blank disables count retention', value: String(policy.max_terminal_jobs ?? '') });
    if (maxCount === undefined) return;
    const value = { max_age_days: maxAge ? Number(maxAge) : null, max_terminal_jobs: maxCount ? Number(maxCount) : null };
    if ((maxAge && (!Number.isInteger(value.max_age_days) || value.max_age_days! < 1 || value.max_age_days! > 3650)) || (maxCount && (!Number.isInteger(value.max_terminal_jobs) || value.max_terminal_jobs! < 1 || value.max_terminal_jobs! > 1000))) throw new Error('Retention limits are out of range.');
    const answer = await vscode.window.showWarningMessage('Save global automatic retention? Enabled limits permanently delete finished jobs/findings/feedback across all repositories at startup and about every minute. Pending jobs and backups remain. Blank limits disable pruning.', { modal: true }, 'Save retention');
    if (answer === 'Save retention') { await client.retention(value); this.invalidateComparison(); }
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
    this.epoch++; this.listEpoch++; clearTimeout(this.timer);
    this.invalidateComparison(true); this.findingFilters = { ...emptyFindingFilters }; this.comparisonStatus = '';
    const previous = this.selected;
    this.selected = undefined;
    if (previous) this.documentChanged.fire(this.uri(previous.id)); this.items = []; this.changed.fire();
    this.attempt = undefined; this.retryAttempt = undefined; this.filters = {}; this.feedback = {}; this.total = 0;
    this.view.message = 'Connection closed. Backend jobs continue. Reconnect, then refresh reviews or open a review ID.';
  }
  dispose(): void { this.reset(); this.changed.dispose(); this.documentChanged.dispose(); }
}
