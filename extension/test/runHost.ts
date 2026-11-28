import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtemp, mkdir, readdir, rm, writeFile } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { resolveCliArgsFromVSCodeExecutablePath, runTests } from '@vscode/test-electron';

async function main(): Promise<void> {
  const temporary = await mkdtemp(path.join(os.tmpdir(), 'codetrace-host-'));
  const workspace = path.join(temporary, 'workspace');
  const profile = path.join(temporary, 'profile');
  try {
    await mkdir(workspace);
    await mkdir(path.join(profile, 'User'), { recursive: true });
    await writeFile(path.join(profile, 'User', 'settings.json'), JSON.stringify({
      'telemetry.telemetryLevel': 'off', 'update.mode': 'none',
      'extensions.autoUpdate': false, 'chat.disableAIFeatures': true, 'git.enabled': false,
    }));
    const gitEnv = Object.fromEntries(Object.entries(process.env).filter(([key]) => !key.startsWith('GIT_')));
    execFileSync('git', ['init', '-q', workspace], { env: gitEnv });
    await writeFile(path.join(workspace, 'sample.py'), 'value = 1\n');
    execFileSync('git', ['add', 'sample.py'], { cwd: workspace, env: gitEnv });
    await writeFile(path.join(workspace, 'sample.py'), 'value = 2\n');
    await writeFile(path.join(workspace, 'new file.py'), 'new_value = 3\n');
    const executable = process.env.CODETRACE_VSCODE_EXECUTABLE;
    let developmentPath = path.resolve(__dirname, '../..');
    if (process.env.CODETRACE_VSIX) {
      assert.ok(executable, 'Set CODETRACE_VSCODE_EXECUTABLE for package installation tests');
      const extensionDirectory = path.join(temporary, 'extensions');
      const [cli, ...cliArgs] = resolveCliArgsFromVSCodeExecutablePath(executable, { reuseMachineInstall: true });
      execFileSync(cli, [...cliArgs, '--user-data-dir', profile, '--extensions-dir', extensionDirectory,
        '--install-extension', path.resolve(process.env.CODETRACE_VSIX), '--force'], { encoding: 'utf8', timeout: 30000 });
      const installed = (await readdir(extensionDirectory)).find(name => name.startsWith('codetrace-local.codetrace-local-review-'));
      assert.ok(installed, 'VSIX installed in isolated extensions directory');
      developmentPath = path.join(extensionDirectory, installed);
    }
    await runTests({
      extensionDevelopmentPath: developmentPath,
      extensionTestsPath: path.resolve(__dirname, 'hostSuite.js'),
      vscodeExecutablePath: executable,
      launchArgs: [workspace, '--disable-extensions', '--disable-workspace-trust',
        '--user-data-dir', profile, '--extensions-dir', path.join(temporary, 'extensions'), '--skip-welcome', '--skip-release-notes'],
    });
    console.log('Stage 1 editor smoke passed: index/disk scopes, snapshot diff, hunk, untracked file, restart; source/index unchanged.');
  } finally { await rm(temporary, { recursive: true, force: true }); }
}

void main().catch(error => { console.error(error); process.exitCode = 1; });
