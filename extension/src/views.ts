import * as vscode from 'vscode';
import { Change, Hunk, Scope, Snapshot } from './apiTypes';

export class ChangeItem extends vscode.TreeItem {
  constructor(readonly change: Change, readonly scope: Scope, readonly repositoryId: string,
    readonly snapshotHash: string, readonly generation: number) {
    super(change.path, change.hunks.length ? vscode.TreeItemCollapsibleState.Collapsed : vscode.TreeItemCollapsibleState.None);
    this.description = change.skip_reason ? `Skipped · ${change.skip_reason}` : change.status;
    this.tooltip = [change.path, change.old_path ? `Renamed from ${change.old_path}` : '',
      change.skip_reason ?? `${change.hunks.length} changed range(s) · ${scope} snapshot`].filter(Boolean).join('\n');
    this.iconPath = new vscode.ThemeIcon(change.skip_reason ? 'circle-slash' : 'file-code');
    if (!change.skip_reason) {
      this.command = { command: 'codetrace.inspectChange', title: 'Inspect Snapshot Diff', arguments: [this] };
    }
  }
}

export class HunkItem extends vscode.TreeItem {
  constructor(readonly parent: ChangeItem, readonly hunk: Hunk) {
    super(`Old ${hunk.old_start} (${hunk.old_count} lines) → New ${hunk.new_start} (${hunk.new_count} lines)`);
    this.iconPath = new vscode.ThemeIcon('diff');
    this.command = { command: 'codetrace.openHunk', title: 'Open Changed Lines', arguments: [this] };
  }
}

class ScopeItem extends vscode.TreeItem {
  constructor(label: string, readonly children: vscode.TreeItem[]) {
    super(label, vscode.TreeItemCollapsibleState.Expanded);
    this.description = `${children.length} file(s)`;
  }
}

export class ChangesProvider implements vscode.TreeDataProvider<vscode.TreeItem> {
  private change = new vscode.EventEmitter<void>();
  readonly onDidChangeTreeData = this.change.event;
  private items: vscode.TreeItem[] = [];

  update(staged: Snapshot, unstaged: Snapshot, generation: number): void {
    this.items = [staged, unstaged].map(snapshot => new ScopeItem(
      snapshot.scope === 'staged' ? 'Staged · HEAD → index' : 'Unstaged · index → saved files',
      snapshot.files.map(change => new ChangeItem(change, snapshot.scope, snapshot.repository_id, snapshot.snapshot_hash, generation))));
    this.items.push(new ScopeItem('Untracked · select to inspect', unstaged.untracked.map(file => {
      const item = new vscode.TreeItem(file);
      item.description = 'Not included in staged or unstaged';
      item.command = { command: 'codetrace.inspectUntracked', title: 'Inspect Untracked File', arguments: [file, generation] };
      return item;
    })));
    if (!staged.files.length && !unstaged.files.length && !unstaged.untracked.length) {
      this.items = [new vscode.TreeItem('No saved changes found')];
    }
    this.change.fire();
  }

  clear(): void { this.items = []; this.change.fire(); }
  getTreeItem(item: vscode.TreeItem): vscode.TreeItem { return item; }
  getChildren(item?: vscode.TreeItem): vscode.TreeItem[] {
    if (item instanceof ScopeItem) { return item.children; }
    if (item instanceof ChangeItem) { return item.change.hunks.map(hunk => new HunkItem(item, hunk)); }
    return item ? [] : this.items;
  }
  dispose(): void { this.change.dispose(); }
}
