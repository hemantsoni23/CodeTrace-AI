import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdir, readdir, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { resolveCliArgsFromVSCodeExecutablePath, runTests } from '@vscode/test-electron';
import { BackendFixture, jsonRequest } from './backendFixture';

async function main(): Promise<void> {
  const fixture = new BackendFixture();
  try {
    await fixture.initialise();
    const profile = path.join(fixture.directory, 'profile');
    await mkdir(path.join(profile, 'User'), { recursive: true });
    await writeFile(path.join(profile, 'User', 'settings.json'), JSON.stringify({
      'telemetry.telemetryLevel': 'off', 'update.mode': 'none',
      'extensions.autoUpdate': false, 'chat.disableAIFeatures': true, 'git.enabled': false,
      'codetrace.serviceUrl': fixture.address, 'codetrace.tokenFile': fixture.tokenFile,
    }));
    let shared: { jobId: string; findingId: string } | undefined;
    if (process.argv.includes('--browser')) {
      await writeFile(path.join(fixture.workspace, 'sample.py'), 'try:\n    work()\nexcept:\n    pass\n');
      shared = JSON.parse(execFileSync(process.execPath, [path.resolve(__dirname, '../../../dashboard/test/create-review.mjs')], {
        env: { ...process.env, CODETRACE_TEST_SERVICE_URL: fixture.address, CODETRACE_TEST_TOKEN_FILE: fixture.tokenFile }, encoding: 'utf8', timeout: 30000,
      }));
      await fixture.stop(); await fixture.start();
      await writeFile(path.join(fixture.workspace, 'sample.py'), 'value = 2\n');
    }
    const executable = process.env.CODETRACE_VSCODE_EXECUTABLE;
    let developmentPath = path.resolve(__dirname, '../..');
    if (process.env.CODETRACE_VSIX) {
      assert.ok(executable, 'Set CODETRACE_VSCODE_EXECUTABLE for package installation tests');
      const extensionDirectory = path.join(fixture.directory, 'extensions');
      const [cli, ...cliArgs] = resolveCliArgsFromVSCodeExecutablePath(executable, { reuseMachineInstall: true });
      execFileSync(cli, [...cliArgs, '--user-data-dir', profile, '--extensions-dir', extensionDirectory,
        '--install-extension', path.resolve(process.env.CODETRACE_VSIX), '--force'], { encoding: 'utf8', timeout: 30000 });
      const installed = (await readdir(extensionDirectory)).find(name => name.startsWith('codetrace-local.codetrace-local-review-'));
      assert.ok(installed, 'VSIX installed in isolated extensions directory');
      developmentPath = path.join(extensionDirectory, installed);
      await assert.rejects(readdir(path.join(developmentPath, 'engine')), 'the package contains no Python engine');
    }
    await runTests({
      version: '1.148.0',
      extensionDevelopmentPath: developmentPath,
      extensionTestsPath: path.resolve(__dirname, 'hostSuite.js'),
      vscodeExecutablePath: executable,
      extensionTestsEnv: { CODETRACE_TEST_SERVICE_URL: fixture.address, CODETRACE_TEST_TOKEN_FILE: fixture.tokenFile, CODETRACE_SHARED_REVIEW_ID: shared?.jobId, CODETRACE_SHARED_FINDING_ID: shared?.findingId, CODETRACE_REAL_MODEL_ORIGIN: process.env.CODETRACE_REAL_MODEL_ORIGIN },
      launchArgs: [fixture.workspace, '--disable-extensions', '--disable-workspace-trust',
        '--user-data-dir', profile, '--extensions-dir', path.join(fixture.directory, 'extensions'), '--skip-welcome', '--skip-release-notes'],
    });
    assert.equal((await jsonRequest(fixture.address, '/api/v1/health')).status, 200, 'the backend stays running after the editor closes');
    console.log('7C.2 editor smoke passed: shared API parity, review comparison and finding filters, stale/deleted comparison evidence refusal, scopes, diff/hunks, untracked, reconnect, source/index unchanged; reviews/findings/shared feedback, fixture-model/indexed search/context and source labels verified; backend survives editor exit.');
  } finally { await fixture.dispose(); }
}

void main().catch(error => { console.error(error); process.exitCode = 1; });
