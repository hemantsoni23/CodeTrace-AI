import * as vscode from 'vscode';
import path from 'node:path';
import { randomUUID } from 'node:crypto';
import { EngineClient } from './engineClient';
import { editorLine, resolveWorkspacePath } from './navigation';
import { Snapshot } from './protocol';
import { ChangeItem, ChangesProvider, HunkItem } from './views';

let controller: ChangeController | undefined;

interface ChangesResult { staged: Snapshot; unstaged: Snapshot }

class ChangeController {
  private client: EngineClient;
  private provider = new ChangesProvider();
  private workspace?: vscode.WorkspaceFolder;
  private starting?: Promise<void>;
  private snapshots = new Map<string, string>();
  private output = vscode.window.createOutputChannel('CodeTrace');
  private view: vscode.TreeView<vscode.TreeItem>;

  constructor(private readonly context: vscode.ExtensionContext) {
    this.client = new EngineClient(text => this.output.appendLine(text));
    this.view = vscode.window.createTreeView('codetrace.changes', { treeDataProvider: this.provider, showCollapseAll: true });
    this.view.message = 'Open a trusted local Git repository, then refresh changes.';
    context.subscriptions.push(this.output, this.provider, this.view,
      this.client.onEvent(event => {
        if (event.event === 'engine.error' || event.event === 'engine.exit') {
          this.view.message = event.params.message ?? 'Engine unavailable. Run CodeTrace: Restart Engine.';
          this.output.appendLine(this.view.message);
        }
      }),
      vscode.workspace.registerTextDocumentContentProvider('codetrace', {
        provideTextDocumentContent: uri => {
          const content = this.snapshots.get(uri.toString());
          if (content === undefined) { throw new Error('Snapshot expired. Refresh changes and reopen the diff.'); }
          return content;
        },
      }),
      vscode.workspace.onDidChangeTextDocument(event => {
        if (event.document.uri.scheme === 'file') {
          this.view.message = 'Files may have changed. Refresh to collect a new saved snapshot.';
        }
      }),
      vscode.workspace.onDidChangeWorkspaceFolders(async () => {
        await this.client.stop();
        this.workspace = undefined;
        this.provider.clear();
        this.view.message = 'Workspace changed. Refresh to select a repository.';
      }),
    );
    const commands: Record<string, (...args: never[]) => unknown> = {
      open: () => this.open(), refresh: () => this.refresh(), restart: () => this.restart(),
      settings: () => vscode.commands.executeCommand('workbench.action.openSettings', 'codetrace'),
      inspectChange: (item: ChangeItem) => this.inspectChange(item),
      inspectUntracked: (file: string) => this.inspectUntracked(file),
      openHunk: (item: HunkItem) => this.openHunk(item),
    };
    for (const [name, handler] of Object.entries(commands)) {
      context.subscriptions.push(vscode.commands.registerCommand(`codetrace.${name}`, async (...args: never[]) => {
        try { return await handler(...args); }
        catch (error) {
          const message = error instanceof Error ? error.message : String(error);
          this.view.message = message;
          this.output.appendLine(message);
          void vscode.window.showErrorMessage(`CodeTrace: ${message}`);
          throw error;
        }
      }));
    }
  }

  private async ensureEngine(): Promise<void> {
    if (!vscode.workspace.isTrusted) { throw new Error('Trust the workspace before inspecting changes.'); }
    if (vscode.env.remoteName) { throw new Error('This version supports local desktop workspaces only.'); }
    if (this.client.running) { return; }
    if (this.starting) { return this.starting; }
    this.starting = this.startEngine();
    try { await this.starting; } finally { this.starting = undefined; }
  }

  private async startEngine(): Promise<void> {
    const folders = vscode.workspace.workspaceFolders ?? [];
    if (!folders.length) { throw new Error('Open a local Git repository folder first.'); }
    const selected = folders.length === 1 ? folders[0] : await vscode.window.showWorkspaceFolderPick({ placeHolder: 'Select one repository for CodeTrace' });
    if (!selected) { throw new Error('No workspace selected.'); }
    if (selected.uri.scheme !== 'file') { throw new Error('Select a local filesystem workspace.'); }
    this.workspace = selected;
    const config = vscode.workspace.getConfiguration('codetrace', selected.uri);
    await this.client.start(config.get('pythonPath', 'python3'),
      this.context.asAbsolutePath('engine/launcher.py'), selected.uri.fsPath,
      config.get<string[]>('exclusions', []));
    const info = await this.client.request<{ name: string; branch: string }>('workspace.inspect');
    this.view.title = `Changes · ${info.name}`;
    this.view.description = info.branch;
  }

  private async open(): Promise<ChangesResult> {
    await vscode.commands.executeCommand('workbench.view.extension.codetrace');
    return this.refresh();
  }

  async refresh(): Promise<ChangesResult> {
    await this.ensureEngine();
    const [staged, unstaged] = await Promise.all([
      this.client.request<Snapshot>('changes.list', { scope: 'staged' }),
      this.client.request<Snapshot>('changes.list', { scope: 'unstaged' }),
    ]);
    this.provider.update(staged, unstaged);
    const dirty = vscode.workspace.textDocuments.filter(document => document.isDirty && document.uri.scheme === 'file'
      && document.fileName.startsWith(this.workspace!.uri.fsPath + path.sep)).length;
    this.view.message = `Engine ready · saved snapshots${dirty ? ` · ${dirty} unsaved file(s) excluded` : ''}`;
    return { staged, unstaged };
  }

  private snapshotUri(file: string, content: string, side: string): vscode.Uri {
    if (this.snapshots.size >= 100) {
      const open = new Set(vscode.workspace.textDocuments.map(document => document.uri.toString()));
      for (const key of this.snapshots.keys()) { if (!open.has(key)) { this.snapshots.delete(key); } }
    }
    const uri = vscode.Uri.from({ scheme: 'codetrace', path: `/${path.basename(file)}`, query: `${side}-${randomUUID()}` });
    this.snapshots.set(uri.toString(), content);
    return uri;
  }

  private async inspectChange(item: ChangeItem, line?: number): Promise<void> {
    await this.ensureEngine();
    if (item.change.skip_reason) { throw new Error(item.change.skip_reason); }
    await resolveWorkspacePath(this.workspace!.uri.fsPath, item.change.path);
    if (item.change.old_path) { await resolveWorkspacePath(this.workspace!.uri.fsPath, item.change.old_path); }
    const before = this.snapshotUri(item.change.old_path ?? item.change.path, item.change.before, 'before');
    const after = this.snapshotUri(item.change.path, item.change.after, 'after');
    const selection = line === undefined ? undefined : new vscode.Range(line, 0, line, 0);
    await vscode.commands.executeCommand('vscode.diff', before, after,
      `${item.change.path} (${item.scope} snapshot)`, { preview: true, selection });
  }

  private async openHunk(item: HunkItem): Promise<void> {
    const change = item.parent.change;
    if (item.hunk.new_count > 0) {
      const line = editorLine(item.hunk.new_start, change.after.split('\n').length);
      await this.inspectChange(item.parent, line);
    } else {
      await this.ensureEngine();
      await resolveWorkspacePath(this.workspace!.uri.fsPath, change.old_path ?? change.path);
      const uri = this.snapshotUri(change.old_path ?? change.path, change.before, 'deleted-evidence');
      const document = await vscode.workspace.openTextDocument(uri);
      const line = editorLine(item.hunk.old_start, document.lineCount);
      await vscode.window.showTextDocument(document, { preview: true, selection: new vscode.Range(line, 0, line, 0) });
    }
  }

  private async inspectUntracked(file: string): Promise<void> {
    await this.ensureEngine();
    const snapshot = await this.client.request<Snapshot>('changes.list', { scope: 'untracked', paths: [file] });
    if (snapshot.changes[0]) { await this.inspectChange(new ChangeItem(snapshot.changes[0], 'untracked')); }
  }

  private async restart(): Promise<ChangesResult> {
    await this.client.stop();
    this.provider.clear();
    return this.refresh();
  }

  async stop(): Promise<void> { await this.client.stop(); }
}

export function activate(context: vscode.ExtensionContext): void {
  controller = new ChangeController(context);
}

export async function deactivate(): Promise<void> {
  await controller?.stop();
  controller = undefined;
}
