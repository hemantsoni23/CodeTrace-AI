import { ChildProcess, execFileSync, spawn } from 'node:child_process';
import { mkdtemp, mkdir, rm, writeFile } from 'node:fs/promises';
import { createServer } from 'node:net';
import type { AddressInfo } from 'node:net';
import { request } from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { readToken } from '../src/credentials';

const project = path.resolve(__dirname, '../../..');
const python = path.join(project, 'backend/.venv/bin/python');

export function jsonRequest(address: string, endpoint: string, method = 'GET', headers: Record<string, string> = {}, payload?: unknown): Promise<{ status: number; body: any; cookie?: string }> {
  return new Promise((resolve, reject) => {
    const url = new URL(endpoint, address);
    const req = request({ hostname: '127.0.0.1', port: url.port, path: url.pathname + url.search,
      method, agent: false, headers: { ...headers, ...(payload === undefined ? {} : { 'Content-Type': 'application/json' }) },
    }, response => {
      let text = '';
      response.setEncoding('utf8'); response.on('data', chunk => { text += chunk; });
      response.on('end', () => {
        try { resolve({ status: response.statusCode!, body: text ? JSON.parse(text) : null, cookie: response.headers['set-cookie']?.[0].split(';')[0] }); }
        catch (error) { reject(error); }
      });
    });
    req.setTimeout(5000, () => req.destroy(new Error('Fixture request timed out')));
    req.on('error', reject); req.end(payload === undefined ? undefined : JSON.stringify(payload));
  });
}

export class BackendFixture {
  directory = '';
  workspace = '';
  address = '';
  tokenFile = '';
  repositoryId = '';
  private child?: ChildProcess;
  private port = 0;

  async initialise(): Promise<void> {
    this.directory = await mkdtemp(path.join(os.tmpdir(), 'codetrace-editor-api-'));
    this.workspace = path.join(this.directory, 'workspace');
    this.tokenFile = path.join(this.directory, 'state/access.token');
    await mkdir(this.workspace);
    const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => !key.startsWith('GIT_')));
    execFileSync('git', ['init', '-q', this.workspace], { env });
    await writeFile(path.join(this.workspace, 'sample.py'), 'value = 1\n');
    await writeFile(path.join(this.workspace, 'deleted.py'), 'old_value = 3\n');
    execFileSync('git', ['add', 'sample.py', 'deleted.py'], { cwd: this.workspace, env });
    await writeFile(path.join(this.workspace, 'sample.py'), 'value = 2\n');
    await rm(path.join(this.workspace, 'deleted.py'));
    await writeFile(path.join(this.workspace, 'new file.py'), 'new_value = 3\n');
    const listener = createServer();
    await new Promise<void>(resolve => listener.listen(0, '127.0.0.1', resolve));
    this.port = (listener.address() as AddressInfo).port;
    await new Promise<void>(resolve => listener.close(() => resolve()));
    this.address = `http://127.0.0.1:${this.port}`;
    await this.start();
    const registration = execFileSync(python, ['-m', 'codetrace_backend', 'repositories', 'register', this.workspace,
      '--trust', '--make-active', '--name', 'Editor fixture', '--data-dir', path.join(this.directory, 'state')], { cwd: project, encoding: 'utf8' });
    this.repositoryId = JSON.parse(registration).id;
  }

  async start(): Promise<void> {
    const child = spawn(python, ['-m', 'codetrace_backend', 'start', '--port', String(this.port),
      '--data-dir', path.join(this.directory, 'state')], { cwd: project, stdio: ['ignore', 'ignore', 'pipe'] });
    this.child = child;
    let failed = false;
    child.on('error', () => { failed = true; });
    child.stderr?.resume();
    const deadline = Date.now() + 10000;
    while (Date.now() < deadline) {
      if (failed || child.exitCode !== null) throw new Error('Disposable backend failed to start. Run sh scripts/setup-backend.sh first.');
      try {
        const health = await jsonRequest(this.address, '/api/v1/health');
        if (health.status === 200) return;
      } catch { /* Wait for the owned test listener. */ }
      await new Promise(resolve => setTimeout(resolve, 40));
    }
    throw new Error('Disposable backend did not become ready.');
  }

  async stop(): Promise<void> {
    const child = this.child;
    if (!child || child.exitCode !== null) return;
    child.kill('SIGTERM');
    await new Promise<void>(resolve => {
      const timer = setTimeout(() => { child.kill('SIGKILL'); resolve(); }, 5000);
      child.once('exit', () => { clearTimeout(timer); resolve(); });
    });
    this.child = undefined;
  }

  async browserHeaders(): Promise<Record<string, string>> {
    return browserHeaders(this.address, this.tokenFile);
  }

  async dispose(): Promise<void> {
    await this.stop();
    if (this.directory) await rm(this.directory, { recursive: true, force: true });
  }
}

export async function browserHeaders(address: string, tokenFile: string): Promise<Record<string, string>> {
  const response = await jsonRequest(address, '/api/v1/session', 'POST', { Origin: address }, { token: await readToken(tokenFile) });
  if (response.status !== 201 || !response.cookie) throw new Error('Fixture browser session failed.');
  return { Cookie: response.cookie, 'X-CSRF-Token': response.body.csrf_token, Origin: address };
}

