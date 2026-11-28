import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { readFile } from 'node:fs/promises';
import path from 'node:path';
import * as vscode from 'vscode';
import { Snapshot } from '../src/protocol';
import { ChangeItem, HunkItem } from '../src/views';

export async function run(): Promise<void> {
  const extension = vscode.extensions.getExtension('codetrace-local.codetrace-local-review');
  assert.ok(extension, 'CodeTrace is available in the isolated editor');
  await extension.activate();
  const commands = await vscode.commands.getCommands(true);
  assert.ok(commands.includes('codetrace.refresh'));
  assert.ok(!commands.includes('codetrace.review'), 'Stage 1 does not expose review features');
  assert.ok(vscode.workspace.isTrusted);
  const result = await vscode.commands.executeCommand<{ staged: Snapshot; unstaged: Snapshot }>('codetrace.refresh');
  assert.ok(result);
  const staged = result.staged.changes.find(change => change.path === 'sample.py');
  const unstaged = result.unstaged.changes.find(change => change.path === 'sample.py');
  assert.equal(staged?.after, 'value = 1\n');
  assert.equal(unstaged?.before, 'value = 1\n');
  assert.equal(unstaged?.after, 'value = 2\n');
  assert.ok(unstaged);
  assert.ok(result.unstaged.untracked.includes('new file.py'));
  const item = new ChangeItem(unstaged, 'unstaged');
  await vscode.commands.executeCommand('codetrace.inspectChange', item);
  assert.ok(vscode.workspace.textDocuments.some(document => document.uri.scheme === 'codetrace' && document.getText() === 'value = 2\n'));
  await vscode.commands.executeCommand('codetrace.openHunk', new HunkItem(item, unstaged.hunks[0]));
  await vscode.commands.executeCommand('codetrace.inspectUntracked', 'new file.py');
  await vscode.commands.executeCommand('codetrace.restart');
  const root = vscode.workspace.workspaceFolders![0].uri.fsPath;
  assert.equal(await readFile(path.join(root, 'sample.py'), 'utf8'), 'value = 2\n');
  const gitEnv = Object.fromEntries(Object.entries(process.env).filter(([key]) => !key.startsWith('GIT_')));
  assert.equal(execFileSync('git', ['show', ':sample.py'], { cwd: root, encoding: 'utf8', env: gitEnv }), 'value = 1\n');
}
