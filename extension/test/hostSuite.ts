import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';
import * as vscode from 'vscode';
import { Inspection } from '../src/backendClient';
import { browserHeaders, jsonRequest } from './backendFixture';
import { modelFixture } from './modelFixture';
import { ChangeItem, HunkItem } from '../src/views';

type EditorInspection = Inspection & { generation: number };

export async function run(): Promise<void> {
  const extension = vscode.extensions.getExtension('codetrace-local.codetrace-local-review');
  assert.ok(extension);
  await extension.activate();
  const commands = await vscode.commands.getCommands(true);
  assert.ok(commands.includes('codetrace.refresh'));
  assert.ok(commands.includes('codetrace.reconnect'));
  assert.ok(!commands.includes('codetrace.restart'), 'stdio restart command is retired');
  assert.ok(commands.includes('codetrace.review'));
  assert.ok(commands.includes('codetrace.reviewModel'));
  assert.ok(vscode.workspace.isTrusted);
  const result = await vscode.commands.executeCommand<EditorInspection>('codetrace.refresh');
  assert.ok(result);
  const staged = result.staged.files.find(change => change.path === 'sample.py');
  const unstaged = result.unstaged.files.find(change => change.path === 'sample.py');
  assert.ok(staged); assert.ok(unstaged);
  assert.ok(!('after' in unstaged), 'tree metadata contains no source');
  assert.ok(result.unstaged.untracked.includes('new file.py'));
  const address = process.env.CODETRACE_TEST_SERVICE_URL!;
  const headers = await browserHeaders(address, process.env.CODETRACE_TEST_TOKEN_FILE!);
  for (const scope of ['staged', 'unstaged'] as const) {
    const browser = await jsonRequest(address, `/api/v1/repositories/${result.repository.id}/changes?scope=${scope}`, 'GET', headers);
    assert.equal(browser.status, 200);
    assert.equal(browser.body.repository_id, result[scope].repository_id);
    assert.equal(browser.body.snapshot_hash, result[scope].snapshot_hash);
  }
  const stagedItem = new ChangeItem(staged, 'staged', result.repository.id, result.staged.snapshot_hash, result.generation);
  const item = new ChangeItem(unstaged, 'unstaged', result.repository.id, result.unstaged.snapshot_hash, result.generation);
  await vscode.commands.executeCommand('codetrace.inspectChange', stagedItem);
  assert.ok(vscode.workspace.textDocuments.some(document => document.uri.scheme === 'codetrace' && document.getText() === 'value = 1\n'));
  await vscode.commands.executeCommand('codetrace.inspectChange', item);
  assert.ok(vscode.workspace.textDocuments.some(document => document.uri.scheme === 'codetrace' && document.getText() === 'value = 2\n'));
  await vscode.commands.executeCommand('codetrace.openHunk', new HunkItem(item, unstaged.hunks[0]));
  const deleted = result.unstaged.files.find(change => change.path === 'deleted.py');
  assert.ok(deleted);
  const deletedItem = new ChangeItem(deleted, 'unstaged', result.repository.id, result.unstaged.snapshot_hash, result.generation);
  await vscode.commands.executeCommand('codetrace.openHunk', new HunkItem(deletedItem, deleted.hunks[0]));
  assert.equal(vscode.window.activeTextEditor?.document.getText(), 'old_value = 3\n');
  await vscode.commands.executeCommand('codetrace.inspectUntracked', 'new file.py', result.generation);
  assert.ok(vscode.workspace.textDocuments.some(document => document.uri.scheme === 'codetrace' && document.getText() === 'new_value = 3\n'));
  const root = vscode.workspace.workspaceFolders![0].uri.fsPath;
  await writeFile(path.join(root, 'sample.py'), 'value = 9\n');
  await assert.rejects(async () => vscode.commands.executeCommand('codetrace.inspectChange', item), /Saved scope changed/);
  await writeFile(path.join(root, 'sample.py'), 'value = 2\n');
  const reconnected = await vscode.commands.executeCommand<EditorInspection>('codetrace.reconnect');
  assert.equal(reconnected?.repository.id, result.repository.id);
  assert.equal(reconnected?.unstaged.snapshot_hash, result.unstaged.snapshot_hash);
  assert.equal(await readFile(path.join(root, 'sample.py'), 'utf8'), 'value = 2\n');
  const reviewSource = 'try:\n    work()\nexcept:\n    pass\n';
  await writeFile(path.join(root, 'sample.py'), reviewSource);
  let reviewId = process.env.CODETRACE_SHARED_REVIEW_ID;
  if (!reviewId) {
    const submitted = await jsonRequest(address, '/api/v1/reviews', 'POST', headers, { repository_id: result.repository.id, scope: 'unstaged' });
    assert.equal(submitted.status, 202); reviewId = submitted.body.id;
  }
  let review = await vscode.commands.executeCommand<import('../src/apiTypes').ReviewJob>('codetrace.openReview', reviewId);
  const deadline = Date.now() + 5000;
  while (review && ['queued', 'running'].includes(review.status) && Date.now() < deadline) {
    await new Promise(resolve => setTimeout(resolve, 100));
    review = await vscode.commands.executeCommand('codetrace.openReview', reviewId);
  }
  assert.equal(review?.status, 'completed');
  const finding = review!.result!.findings![0]; assert.ok(finding);
  if (process.env.CODETRACE_SHARED_FINDING_ID) {
    assert.equal(finding.id, process.env.CODETRACE_SHARED_FINDING_ID);
    assert.ok(vscode.window.activeTextEditor?.document.getText().includes(`${finding.id}: not_useful`));
  }
  const browserReview = await jsonRequest(address, `/api/v1/jobs/${reviewId}`, 'GET', headers);
  assert.deepEqual(browserReview.body, review);
  assert.ok(vscode.window.activeTextEditor?.document.getText().includes(finding.id));
  await vscode.commands.executeCommand('codetrace.rateFinding', finding.id, 'useful');
  assert.equal((await jsonRequest(address, `/api/v1/jobs/${reviewId}/feedback`, 'GET', headers)).body.items[0].rating, 'useful');
  await vscode.commands.executeCommand('codetrace.openFinding', finding.id);
  assert.equal(vscode.window.activeTextEditor?.document.getText(), reviewSource);
  assert.equal(vscode.window.activeTextEditor?.selection.start.line, 2);
  await writeFile(path.join(root, 'sample.py'), reviewSource + '# changed\n');
  await assert.rejects(async () => vscode.commands.executeCommand('codetrace.openFinding', finding.id), /Saved scope changed/);
  assert.equal((await jsonRequest(address, `/api/v1/jobs/${reviewId}`, 'GET', headers)).body.result.findings[0].id, finding.id);
  await writeFile(path.join(root, 'sample.py'), reviewSource);
  const editorStarted = await vscode.commands.executeCommand<import('../src/apiTypes').ReviewJob>('codetrace.review', 'unstaged');
  assert.ok(editorStarted);
  assert.equal((await jsonRequest(address, `/api/v1/jobs/${editorStarted.id}`, 'GET', headers)).body.id, editorStarted.id);
  const runtime = process.env.CODETRACE_REAL_MODEL_ORIGIN
    ? { origin: process.env.CODETRACE_REAL_MODEL_ORIGIN, model: 'qwen2.5-coder:7b', close: async () => {} }
    : await modelFixture();
  try {
    const submitted = await jsonRequest(address, '/api/v1/reviews', 'POST', headers, { repository_id: result.repository.id, provider: 'local_model', local_model: { runtime_url: runtime.origin, model: runtime.model, local_only: true } });
    assert.equal(submitted.status, 202);
    let modelJob = submitted.body;
    const deadline = Date.now() + (process.env.CODETRACE_REAL_MODEL_ORIGIN ? 120000 : 5000);
    while (['queued', 'running'].includes(modelJob.status) && Date.now() < deadline) {
      await new Promise(resolve => setTimeout(resolve, 50));
      modelJob = (await jsonRequest(address, `/api/v1/jobs/${modelJob.id}`, 'GET', headers)).body;
    }
    assert.equal(modelJob.status, 'completed');
    const opened = await vscode.commands.executeCommand<import('../src/apiTypes').ReviewJob>('codetrace.openReview', modelJob.id);
    assert.equal(opened?.result?.provider, 'local_model');
    assert.ok(vscode.window.activeTextEditor?.document.getText().includes(`Model: ${runtime.model}`));
    const modelFinding = opened!.result!.findings![0];
    assert.equal(modelFinding.rule_id, 'LLM001');
    await vscode.commands.executeCommand('codetrace.openFinding', modelFinding.id);
    assert.equal(vscode.window.activeTextEditor?.document.getText(), reviewSource);
    assert.equal(vscode.window.activeTextEditor?.selection.start.line, modelFinding.line_start - 1);
    console.log(`Model reader verified: ${runtime.model}, ${opened!.result!.latency_ms}ms, ${modelFinding.id}`);
  } finally { await runtime.close(); }
  await writeFile(path.join(root, 'sample.py'), 'value = 2\n');
  const gitEnv = Object.fromEntries(Object.entries(process.env).filter(([key]) => !key.startsWith('GIT_')));
  assert.equal(execFileSync('git', ['show', ':sample.py'], { cwd: root, encoding: 'utf8', env: gitEnv }), 'value = 1\n');
}
