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
  assert.ok(commands.includes('codetrace.searchCode'));
  assert.ok(commands.includes('codetrace.showProvenance'));
  assert.ok(commands.includes('codetrace.adapterStatus'));
  for (const command of ['compareReviews', 'refreshComparison', 'clearComparison', 'openComparisonFinding', 'filterFindings', 'clearFindingFilters']) assert.ok(commands.includes(`codetrace.${command}`));
  assert.ok(commands.includes('codetrace.labelChange'));
  assert.ok(commands.includes('codetrace.removeSourceLabel'));
  assert.ok(commands.includes('codetrace.openIndexedSource'));
  assert.ok(vscode.workspace.isTrusted);
  const adapters = await vscode.commands.executeCommand<import('../src/apiTypes').AdapterCapabilities>('codetrace.adapterStatus');
  assert.equal(adapters?.items[0].enabled, false);
  assert.equal(adapters?.items[0].state, 'capture_not_validated');
  assert.ok(vscode.window.activeTextEditor?.document.getText().includes('not validated or enabled'));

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
  let candidate = (await jsonRequest(address, `/api/v1/jobs/${editorStarted.id}`, 'GET', headers)).body;
  const candidateDeadline = Date.now() + 30000;
  while (['queued', 'running'].includes(candidate.status) && Date.now() < candidateDeadline) {
    await new Promise(resolve => setTimeout(resolve, 50)); candidate = (await jsonRequest(address, `/api/v1/jobs/${editorStarted.id}`, 'GET', headers)).body;
  }
  assert.equal(candidate.status, 'completed');
  const comparison = await vscode.commands.executeCommand<import('../src/apiTypes').ReviewComparison>('codetrace.compareReviews', reviewId, candidate.id);
  assert.equal(comparison?.counts.persisting, 1);
  const comparisonDocument = vscode.window.activeTextEditor!.document;
  assert.equal(comparisonDocument.uri.scheme, 'codetrace-comparison');
  assert.ok(comparisonDocument.getText().includes('Full groups: 0 added; 0 resolved; 1 persisting'));
  async function documentContains(document: vscode.TextDocument, text: string) {
    const deadline = Date.now() + 5000;
    while (!document.getText().includes(text) && Date.now() < deadline) await new Promise(resolve => setTimeout(resolve, 25));
    assert.ok(document.getText().includes(text), text);
  }
  await vscode.commands.executeCommand('codetrace.filterFindings', { category: 'security' });
  await documentContains(comparisonDocument, 'Showing 0/1 groups');
  assert.ok(comparisonDocument.getText().includes('1 persisting'));
  await vscode.commands.executeCommand('codetrace.clearFindingFilters');
  await documentContains(comparisonDocument, 'Showing 1/1 groups');
  await vscode.commands.executeCommand('codetrace.openComparisonFinding', reviewId, finding.id);
  assert.equal(vscode.window.activeTextEditor?.document.getText(), reviewSource);
  await writeFile(path.join(root, 'sample.py'), reviewSource + '# comparison changed\n');
  await assert.rejects(async () => vscode.commands.executeCommand('codetrace.openComparisonFinding', reviewId, finding.id), /Saved scope changed/);
  await writeFile(path.join(root, 'sample.py'), reviewSource);
  assert.equal((await jsonRequest(address, `/api/v1/jobs/${candidate.id}`, 'DELETE', headers)).status, 200);
  await assert.rejects(async () => vscode.commands.executeCommand('codetrace.refreshComparison'), /no longer exists/);
  await documentContains(comparisonDocument, 'Comparison cleared or unavailable');
  await vscode.commands.executeCommand('codetrace.openReview', reviewId);
  const filteredReviewDocument = vscode.window.activeTextEditor!.document;
  await vscode.commands.executeCommand('codetrace.filterFindings', { category: 'security' });
  await documentContains(filteredReviewDocument, 'Showing 0 of 1 retained findings');
  await vscode.commands.executeCommand('codetrace.clearFindingFilters');
  await documentContains(filteredReviewDocument, `Finding ID: ${finding.id}`);
  await vscode.commands.executeCommand('codetrace.clearComparison');
  console.log('Saved comparison, filters, stale evidence and deleted-run invalidation verified in native host');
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
    const helper = 'def work():\n    return 1\n';
    await writeFile(path.join(root, 'helpers.py'), helper);
    const gitEnv = Object.fromEntries(Object.entries(process.env).filter(([key]) => !key.startsWith('GIT_')));
    execFileSync('git', ['add', '--', 'helpers.py'], { cwd: root, env: gitEnv });
    const indexed = await jsonRequest(address, `/api/v1/repositories/${result.repository.id}/index`, 'POST', headers, {});
    assert.equal(indexed.status, 202);
    let indexJob = indexed.body;
    const indexDeadline = Date.now() + 5000;
    while (['queued', 'running'].includes(indexJob.status) && Date.now() < indexDeadline) {
      await new Promise(resolve => setTimeout(resolve, 50));
      indexJob = (await jsonRequest(address, `/api/v1/index-jobs/${indexJob.id}`, 'GET', headers)).body;
    }
    assert.equal(indexJob.status, 'completed');
    const search = await jsonRequest(address, `/api/v1/repositories/${result.repository.id}/search?q=work&kind=symbol`, 'GET', headers);
    assert.equal(search.status, 200);
    const hit = search.body.items.find((item: { path: string }) => item.path === 'helpers.py');
    assert.ok(hit);
    const sourceRequest = { generation_id: search.body.generation_id, path: hit.path, content_hash: hit.content_hash, line_start: 1, line_end: 2 };
    const source = await vscode.commands.executeCommand<import('../src/apiTypes').IndexedSource>('codetrace.openIndexedSource', sourceRequest);
    assert.equal(source?.freshness, 'matched_at_read');
    assert.ok(vscode.window.activeTextEditor?.document.getText().includes('def work():'));
    assert.equal(vscode.window.activeTextEditor?.document.uri.scheme, 'codetrace');
    await writeFile(path.join(root, 'helpers.py'), 'def changed(): pass\n');
    await assert.rejects(async () => vscode.commands.executeCommand('codetrace.openIndexedSource', sourceRequest), /Saved source no longer matches/);
    await writeFile(path.join(root, 'helpers.py'), helper);
    const expanded = await jsonRequest(address, '/api/v1/reviews', 'POST', headers, {
      repository_id: result.repository.id, provider: 'local_model',
      local_model: { runtime_url: runtime.origin, model: runtime.model, local_only: true },
      context: { mode: 'related' },
    });
    assert.equal(expanded.status, 202);
    let contextJob = expanded.body;
    const contextDeadline = Date.now() + (process.env.CODETRACE_REAL_MODEL_ORIGIN ? 120000 : 5000);
    while (['queued', 'running'].includes(contextJob.status) && Date.now() < contextDeadline) {
      await new Promise(resolve => setTimeout(resolve, 50));
      contextJob = (await jsonRequest(address, `/api/v1/jobs/${contextJob.id}`, 'GET', headers)).body;
    }
    assert.equal(contextJob.status, 'completed');
    assert.equal(contextJob.result.context_selection.effective, 'related');
    assert.equal(contextJob.result.context_stale_at_completion, false);
    assert.ok(contextJob.result.context_selection.items.some((item: { path: string }) => item.path === 'helpers.py'));
    await vscode.commands.executeCommand('codetrace.openReview', contextJob.id);
    assert.ok(vscode.window.activeTextEditor?.document.getText().includes('helpers.py'));
    assert.equal(await readFile(path.join(root, 'helpers.py'), 'utf8'), helper);
    assert.equal(execFileSync('git', ['show', ':helpers.py'], { cwd: root, encoding: 'utf8', env: gitEnv }), helper);
    const provenance = await vscode.commands.executeCommand<import('../src/apiTypes').ProvenanceReport>('codetrace.showProvenance', 'unstaged');
    assert.ok(provenance);
    const labelled = await jsonRequest(address, '/api/v1/provenance/labels', 'POST', headers, { repository_id: result.repository.id, scope: 'unstaged', snapshot_hash: provenance.snapshot_hash, path: 'sample.py', label: 'user_labelled_ai' });
    assert.equal(labelled.status, 201);
    const refreshedLabels = await vscode.commands.executeCommand<import('../src/apiTypes').ProvenanceReport>('codetrace.showProvenance', 'unstaged');
    assert.equal(refreshedLabels?.files.find(file => file.path === 'sample.py')?.source_attribution, 'user_labelled_ai');
    assert.ok(vscode.window.activeTextEditor?.document.getText().includes(labelled.body.id));
    assert.ok(vscode.window.activeTextEditor?.document.getText().includes('self-reports'));
    assert.equal((await jsonRequest(address, `/api/v1/provenance/labels/${labelled.body.id}`, 'DELETE', headers)).status, 200);
    console.log('Indexed search, checked source/stale refusal, related context and snapshot labels verified in native host');
  } finally { await runtime.close(); }
  await writeFile(path.join(root, 'sample.py'), 'value = 2\n');
  const gitEnv = Object.fromEntries(Object.entries(process.env).filter(([key]) => !key.startsWith('GIT_')));
  assert.equal(execFileSync('git', ['show', ':sample.py'], { cwd: root, encoding: 'utf8', env: gitEnv }), 'value = 1\n');
  const workbench = vscode.workspace.getConfiguration('workbench');
  const originalTheme = workbench.get<string>('colorTheme');
  try {
    for (const [name, kind] of [['Default Light Modern', vscode.ColorThemeKind.Light], ['Default Dark Modern', vscode.ColorThemeKind.Dark]] as const) {
      await workbench.update('colorTheme', name, vscode.ConfigurationTarget.Global);
      const deadline = Date.now() + 10_000;
      while (vscode.window.activeColorTheme.kind !== kind && Date.now() < deadline) await new Promise(resolve => setTimeout(resolve, 50));
      assert.equal(vscode.window.activeColorTheme.kind, kind);
      await vscode.commands.executeCommand('codetrace.adapterStatus');
      assert.equal(vscode.window.activeTextEditor?.document.uri.scheme, 'codetrace');
      assert.ok(vscode.window.activeTextEditor?.document.getText().includes('not validated or enabled'));
    }
  } finally { await workbench.update('colorTheme', originalTheme, vscode.ConfigurationTarget.Global); }
}
