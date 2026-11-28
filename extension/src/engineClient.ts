import { ChildProcessWithoutNullStreams, spawn } from 'node:child_process';
import { EventEmitter } from 'node:events';
import { StringDecoder } from 'node:string_decoder';
import path from 'node:path';
import { EngineEvent, parseMessage } from './protocol';

const MAX_LINE = 4 * 1024 * 1024;

interface Pending {
  resolve: (value: unknown) => void;
  reject: (error: Error) => void;
  timer: NodeJS.Timeout;
}

export class EngineClient {
  private child?: ChildProcessWithoutNullStreams;
  private pending = new Map<string, Pending>();
  private sequence = 0;
  private ready = false;
  private stopping?: ChildProcessWithoutNullStreams;
  private events = new EventEmitter();

  constructor(private readonly log: (text: string) => void) {}

  onEvent(listener: (event: EngineEvent) => void): { dispose(): void } {
    this.events.on('event', listener);
    return { dispose: () => this.events.off('event', listener) };
  }

  get running(): boolean { return this.ready && !!this.child; }

  async start(python: string, launcher: string, workspace: string, exclusions: string[]): Promise<void> {
    if (this.child) { throw new Error('Stop the existing engine before restarting.'); }
    const args = ['-I', launcher, '--workspace', workspace];
    for (const pattern of exclusions) { args.push(`--exclude=${pattern}`); }
    const child = spawn(python, args, { cwd: path.dirname(launcher), shell: false, stdio: 'pipe' });
    this.child = child;
    const decoder = new StringDecoder('utf8');
    let buffer = '';
    let startupError = 'Install Python 3.11+ and configure CodeTrace: Python Path.';
    await new Promise<void>((resolve, reject) => {
      const timeout = setTimeout(() => fail(new Error('Engine startup timed out. Check the Python interpreter.')), 10000);
      const fail = (error: Error) => {
        clearTimeout(timeout);
        this.ready = false;
        this.rejectPending(error);
        if (this.child === child) { this.child = undefined; }
        child.kill();
        reject(error);
        this.events.emit('event', { event: 'engine.error', params: { message: error.message } });
      };
      child.on('error', () => fail(new Error(startupError)));
      child.stdin.on('error', () => fail(new Error('Engine input pipe closed. Restart the engine.')));
      child.stderr.on('data', (data: Buffer) => this.log(data.toString('utf8').slice(0, 4000)));
      child.on('exit', (code, signal) => {
        clearTimeout(timeout);
        if (this.child !== child) { return; }
        this.ready = false;
        const expected = this.stopping === child;
        if (expected) { this.stopping = undefined; }
        const error = new Error(`Engine exited (${signal ?? code}). ${startupError}`);
        this.rejectPending(error);
        if (this.child === child) { this.child = undefined; }
        reject(error);
        if (!expected) { this.events.emit('event', { event: 'engine.exit', params: { message: error.message } }); }
      });
      child.stdout.on('data', (chunk: Buffer) => {
        buffer += decoder.write(chunk);
        try {
          let end: number;
          while ((end = buffer.indexOf('\n')) !== -1) {
            const line = buffer.slice(0, end);
            buffer = buffer.slice(end + 1);
            if (Buffer.byteLength(line) > MAX_LINE) { throw new Error('Engine message exceeds 4 MiB.'); }
            const message = parseMessage(line);
            if (message.type === 'ready') {
              if (this.ready) { throw new Error('Duplicate engine handshake.'); }
              this.ready = true;
              clearTimeout(timeout);
              resolve();
            } else if (message.type === 'event') {
              const event = message as unknown as EngineEvent;
              if (event.event === 'engine.error') { startupError = event.params.message ?? startupError; }
              this.events.emit('event', event);
            } else {
              const pending = this.pending.get(String(message.id));
              if (!pending) { continue; }
              clearTimeout(pending.timer);
              this.pending.delete(String(message.id));
              if (message.error) {
                const error = message.error as { code?: string; message?: string };
                pending.reject(new Error(`${error.code ?? 'ENGINE_ERROR'}: ${error.message ?? 'Request failed.'}`));
              } else if ('result' in message) {
                pending.resolve(message.result);
              } else { pending.reject(new Error('Engine response has no result.')); }
            }
          }
          if (Buffer.byteLength(buffer) > MAX_LINE) { throw new Error('Unterminated engine message exceeds 4 MiB.'); }
        } catch (error) { fail(error instanceof Error ? error : new Error(String(error))); }
      });
    });
  }

  request<T>(method: string, params: Record<string, unknown> = {}, timeoutMs = 20000): Promise<T> {
    if (!this.running || !this.child) { return Promise.reject(new Error('Engine is unavailable. Run CodeTrace: Restart Engine.')); }
    const id = `request-${++this.sequence}`;
    const line = JSON.stringify({ type: 'request', id, method, params }) + '\n';
    if (Buffer.byteLength(line) > MAX_LINE) { return Promise.reject(new Error('Request exceeds 4 MiB.')); }
    return new Promise<T>((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error(`Engine request timed out: ${method}. Restart the engine if it is unresponsive.`));
      }, timeoutMs);
      this.pending.set(id, { resolve: value => resolve(value as T), reject, timer });
      this.child!.stdin.write(line);
    });
  }

  private rejectPending(error: Error): void {
    for (const pending of this.pending.values()) {
      clearTimeout(pending.timer);
      pending.reject(error);
    }
    this.pending.clear();
  }

  async stop(): Promise<void> {
    const child = this.child;
    if (!child) { return; }
    this.stopping = child;
    if (this.ready) {
      try { await this.request('engine.shutdown', {}, 2000); } catch { /* Process may already have exited. */ }
    }
    child.stdin.end();
    if (child.exitCode === null && child.signalCode === null) {
      await new Promise<void>(resolve => {
        const timer = setTimeout(() => { child.kill(); resolve(); }, 1000);
        child.once('exit', () => { clearTimeout(timer); resolve(); });
      });
    }
    if (this.child === child) { this.child = undefined; }
    this.ready = false;
    this.rejectPending(new Error('Engine stopped.'));
  }
}
