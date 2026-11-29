import * as vscode from 'vscode';
import path from 'node:path';
import { randomUUID } from 'node:crypto';
import { BackendClient, Inspection } from './backendClient';
import { ClientError, defaultTokenFile, serviceAddress } from './credentials';
import { DiffFile, RepositoryDetail } from './apiTypes';
import { editorLine, resolveWorkspacePath } from './navigation';
import { ChangeItem, ChangesProvider, HunkItem } from './views';
import { ReviewViews } from './reviewViews';

let controller: ChangeController | undefined;
interface EditorInspection extends Inspection { generation: number }

class ChangeController {
  private client?: BackendClient;
  private provider = new ChangesProvider();
  private workspace?: vscode.WorkspaceFolder;
  private repository?: RepositoryDetail;
  private connecting?: Promise<void>;
  private refreshing?: Promise<EditorInspection>;
  private generation = 0;
  private inspection?: Inspection;
  private snapshots = new Map<string, string>();
  private output = vscode.window.createOutputChannel('CodeTrace');
  private view = vscode.window.createTreeView('codetrace.changes', { treeDataProvider: this.provider, showCollapseAll: true });
  private reviews: ReviewViews;

  constructor(context: vscode.ExtensionContext) {
    this.reviews = new ReviewViews(context, {
      connection: async () => {
        await this.ensureConnection(); this.checkTrust();
        if (!this.client || !this.workspace) throw new Error('Reconnect to the backend first.');
        return { client: this.client, root: this.workspace.uri.fsPath };
      },
      inspection: () => this.refresh(), snapshot: (file, content) => this.snapshotUri(file, content, 'review-evidence'),
      report: error => this.report(error),
    });
    this.view.message = 'Start the backend and register this trusted Git root, then refresh changes.';
    context.subscriptions.push(this.output, this.provider, this.view,
      vscode.workspace.registerTextDocumentContentProvider('codetrace', {
        provideTextDocumentContent: uri => {
          const content = this.snapshots.get(uri.toString());
          if (content === undefined) throw new Error('Snapshot expired. Refresh changes and reopen the diff.');
          return content;
        },
      }),
      vscode.workspace.onDidChangeTextDocument(event => {
        if (event.document.uri.scheme === 'file') this.view.message = 'Files may have changed. Refresh to collect a new saved snapshot.';
      }),
      vscode.workspace.onDidChangeWorkspaceFolders(() => {
        this.disconnect();
        this.view.message = 'Workspace changed. Refresh to select a registered repository.';
      }),
      vscode.workspace.onDidChangeConfiguration(event => {
        if (event.affectsConfiguration('codetrace')) {
          this.disconnect();
          this.view.message = 'Connection settings changed. Run CodeTrace: Reconnect to Backend.';
        }
      }),
    );
    const commands: Record<string, (...args: never[]) => unknown> = {
      open: async () => { await vscode.commands.executeCommand('workbench.view.extension.codetrace'); return this.refresh(); },
      refresh: () => this.refresh(), reconnect: () => { this.disconnect(); return this.refresh(); },
      settings: () => vscode.commands.executeCommand('workbench.action.openSettings', 'codetrace'),
      openDashboard: () => {
        const url = serviceAddress(vscode.workspace.getConfiguration('codetrace').get('serviceUrl', 'http://127.0.0.1:8765'));
        return vscode.env.openExternal(vscode.Uri.parse(url.href));
      },
      inspectChange: (item: ChangeItem) => this.inspectChange(item),
      inspectUntracked: (file: string, generation?: number) => this.inspectUntracked(file, generation),
      openHunk: (item: HunkItem) => this.openHunk(item),
    };
    for (const [name, handler] of Object.entries(commands)) {
      context.subscriptions.push(vscode.commands.registerCommand(`codetrace.${name}`, async (...args: never[]) => {
        try { return await handler(...args); }
        catch (error) {
          this.report(error);
          throw error;
        }
      }));
    }
  }

  private report(error: unknown): void {
    if (error instanceof ClientError && error.code === 'REQUEST_CANCELLED') return;
    if (error instanceof ClientError && ['UNAUTHENTICATED', 'SERVICE_RESTARTED', 'REPOSITORY_NOT_FOUND',
      'REPOSITORY_IDENTITY_CHANGED', 'WORKSPACE_CHANGED', 'SERVICE_UNAVAILABLE'].includes(error.code)) this.disconnect();
    if (error instanceof ClientError && error.code === 'SNAPSHOT_CHANGED') {
      this.provider.clear(); this.inspection = undefined; this.snapshots.clear();
    }
    const message = error instanceof Error ? error.message : 'The local request failed. Reconnect and retry.';
    this.view.message = message;
    this.output.appendLine(message);
    void vscode.window.showErrorMessage(`CodeTrace: ${message}`);
  }

  private checkTrust(): void {
    if (!vscode.workspace.isTrusted) throw new Error('Trust the workspace before connecting to CodeTrace.');
    if (vscode.env.remoteName) throw new Error('This version supports local desktop workspaces only.');
  }

  private assertCurrent(client: BackendClient, generation: number): void {
    this.checkTrust();
    if (client !== this.client || generation !== this.generation) throw new ClientError('REQUEST_CANCELLED', 'The local connection changed. Refresh to try again.');
  }

  private async ensureConnection(): Promise<void> {
    this.checkTrust();
    if (this.connecting) return this.connecting;
    if (this.repository && this.client) return;
    this.connecting = this.connect();
    const pending = this.connecting;
    try { await pending; }
    finally { if (this.connecting === pending) this.connecting = undefined; }
  }

  private async connect(): Promise<void> {
    const generation = this.generation;
    const folders = vscode.workspace.workspaceFolders ?? [];
    if (!folders.length) throw new Error('Open a local Git repository root first.');
    const selected = folders.length === 1 ? folders[0] : await vscode.window.showWorkspaceFolderPick({ placeHolder: 'Select one registered Git root for CodeTrace' });
    this.checkTrust();
    if (generation !== this.generation) throw new ClientError('REQUEST_CANCELLED', 'Workspace selection changed.');
    if (!selected) throw new Error('No workspace selected.');
    if (selected.uri.scheme !== 'file') throw new Error('Select a local filesystem workspace.');
    const config = vscode.workspace.getConfiguration('codetrace');
    const client = new BackendClient(config.get('serviceUrl', 'http://127.0.0.1:8765'), config.get<string>('tokenFile', '') || defaultTokenFile());
    this.client = client;
    this.view.message = 'Connecting to the local backend…';
    try {
      const repository = await client.connect(selected.uri.fsPath);
      this.assertCurrent(client, generation);
      this.workspace = selected; this.repository = repository;
      this.view.title = `Changes · ${repository.name}`;
      this.view.description = repository.branch;
    } catch (error) {
      client.dispose();
      if (this.client === client) this.client = undefined;
      throw error;
    }
  }

  async refresh(): Promise<EditorInspection> {
    this.checkTrust();
    if (this.refreshing) return this.refreshing;
    const pending = this.collect();
    this.refreshing = pending;
    try { return await pending; }
    finally { if (this.refreshing === pending) this.refreshing = undefined; }
  }

  private async collect(): Promise<EditorInspection> {
    const generation = ++this.generation;
    await this.ensureConnection();
    const client = this.client;
    if (!client || generation !== this.generation) throw new ClientError('REQUEST_CANCELLED', 'The local connection changed.');
    this.view.message = 'Collecting saved changes from the shared backend…';
    this.inspection = undefined;
    this.provider.clear(); this.snapshots.clear();
    const result = await client.refresh();
    this.assertCurrent(client, generation);
    this.repository = result.repository; this.inspection = result;
    this.provider.update(result.staged, result.unstaged, generation);
    this.view.description = result.repository.branch;
    const dirty = vscode.workspace.textDocuments.filter(document => document.isDirty && document.uri.scheme === 'file'
      && document.fileName.startsWith(this.workspace!.uri.fsPath + path.sep)).length;
    const notes = [...new Set([...result.staged.limitations, ...result.unstaged.limitations])];
    this.view.message = `Backend connected · saved snapshots${dirty ? ` · ${dirty} unsaved file(s) excluded` : ''}${notes.length ? ` · ${notes.join(' ')}` : ''}`;
    await this.reviews.refresh();
    this.assertCurrent(client, generation);
    return { ...result, generation };
  }

  private snapshotUri(file: string, content: string, side: string): vscode.Uri {
    if (this.snapshots.size >= 100) {
      const open = new Set(vscode.workspace.textDocuments.map(document => document.uri.toString()));
      for (const key of this.snapshots.keys()) if (!open.has(key)) this.snapshots.delete(key);
    }
    const uri = vscode.Uri.from({ scheme: 'codetrace', path: `/${path.basename(file)}`, query: `${side}-${randomUUID()}` });
    this.snapshots.set(uri.toString(), content);
    return uri;
  }

  private async loadChange(item: ChangeItem): Promise<DiffFile> {
    this.checkTrust();
    if (!this.client || !this.workspace || !this.inspection || item.generation !== this.generation
        || item.repositoryId !== this.repository?.id || item.scope === 'untracked'
        || item.snapshotHash !== this.inspection[item.scope].snapshot_hash) {
      throw new ClientError('SNAPSHOT_CHANGED', 'This tree item expired. Refresh changes and select it again.');
    }
    if (item.change.skip_reason) throw new Error(item.change.skip_reason);
    const client = this.client;
    await resolveWorkspacePath(this.workspace.uri.fsPath, item.change.path);
    if (item.change.old_path) await resolveWorkspacePath(this.workspace.uri.fsPath, item.change.old_path);
    const result = await client.diff(item.scope, item.snapshotHash);
    this.assertCurrent(client, item.generation);
    const file = result.files.find(file => file.path === item.change.path);
    if (!file || file.skip_reason) throw new ClientError('SNAPSHOT_CHANGED', 'The selected file changed or was skipped. Refresh changes.');
    return file;
  }

  private async showDiff(file: DiffFile, scope: string, line?: number): Promise<void> {
    const before = this.snapshotUri(file.old_path ?? file.path, file.before, 'before');
    const after = this.snapshotUri(file.path, file.after, 'after');
    await vscode.commands.executeCommand('vscode.diff', before, after, `${file.path} (${scope} snapshot)`, {
      preview: true, selection: line === undefined ? undefined : new vscode.Range(line, 0, line, 0),
    });
  }

  private async inspectChange(item: ChangeItem): Promise<void> { await this.showDiff(await this.loadChange(item), item.scope); }

  private async openHunk(item: HunkItem): Promise<void> {
    const file = await this.loadChange(item.parent);
    if (!file.hunks.some(hunk => hunk.old_start === item.hunk.old_start && hunk.old_count === item.hunk.old_count
        && hunk.new_start === item.hunk.new_start && hunk.new_count === item.hunk.new_count)) {
      throw new ClientError('SNAPSHOT_CHANGED', 'This range expired. Refresh changes.');
    }
    if (item.hunk.new_count > 0) {
      await this.showDiff(file, item.parent.scope, editorLine(item.hunk.new_start, file.after.split('\n').length));
    } else {
      const uri = this.snapshotUri(file.old_path ?? file.path, file.before, 'deleted-evidence');
      const document = await vscode.workspace.openTextDocument(uri);
      const line = editorLine(item.hunk.old_start, document.lineCount);
      await vscode.window.showTextDocument(document, { preview: true, selection: new vscode.Range(line, 0, line, 0) });
    }
  }

  private async inspectUntracked(file: string, expectedGeneration?: number): Promise<void> {
    this.checkTrust();
    if (!this.client || !this.workspace || !this.inspection
        || (expectedGeneration !== undefined && expectedGeneration !== this.generation)
        || !this.inspection.unstaged.untracked.includes(file)) {
      throw new ClientError('SNAPSHOT_CHANGED', 'Refresh changes and select a listed untracked file.');
    }
    const client = this.client;
    const generation = this.generation;
    await resolveWorkspacePath(this.workspace.uri.fsPath, file);
    const result = await client.diff('untracked', undefined, file);
    this.assertCurrent(client, generation);
    const change = result.files.find(change => change.path === file);
    if (!change || change.skip_reason) throw new Error(change?.skip_reason ?? 'Untracked file is unavailable. Refresh changes.');
    await this.showDiff(change, 'untracked');
  }

  disconnect(): void {
    this.generation++;
    this.reviews.reset();
    this.client?.dispose(); this.client = undefined;
    this.connecting = undefined; this.refreshing = undefined;
    this.workspace = undefined; this.repository = undefined; this.inspection = undefined;
    this.provider.clear(); this.snapshots.clear();
    this.view.title = 'Changes'; this.view.description = undefined;
  }
}

export function activate(context: vscode.ExtensionContext): void { controller = new ChangeController(context); }
export function deactivate(): void { controller?.disconnect(); controller = undefined; }
