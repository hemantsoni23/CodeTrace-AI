import { request as httpRequest, ClientRequest } from 'node:http';
import { realpath } from 'node:fs/promises';
import { ClientError, readToken, serviceAddress } from './credentials';
import { Health, Status, RepositoryPage, RepositoryDetail, RepositoryRecord, Snapshot, DiffSnapshot, Scope } from './apiTypes';

const MAX_RESPONSE = 4 * 1024 * 1024;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const HASH = /^[0-9a-f]{64}$/;
const errors: Record<string, string> = {
  UNAUTHENTICATED: 'Token rejected. Check Service URL and Token File, then reconnect.',
  REPOSITORY_NOT_FOUND: 'Registration was removed. Register the trusted root in the dashboard, then reconnect.',
  REPOSITORY_UNAVAILABLE: 'The registered repository is unavailable. Restore it or remove its registration.',
  REPOSITORY_IDENTITY_CHANGED: 'The registered root or Git metadata changed. Register it again explicitly, then reconnect.',
  SNAPSHOT_CHANGED: 'Saved scope changed. Refresh changes before reopening the diff.',
  BUSY: 'The backend is inspecting another snapshot. Retry after it completes.',
  GIT_UNAVAILABLE: 'Git is unavailable to the backend. Check the service terminal.',
  GIT_TIMEOUT: 'Git inspection timed out. Check the repository and retry.',
  LIMIT_EXCEEDED: 'Inspection exceeded a collection limit. Check repository settings in the dashboard.',
  RESPONSE_TOO_LARGE: 'The snapshot exceeds the response limit. Reduce collection limits in the dashboard.',
};

function invalid(): never { throw new ClientError('INVALID_API_RESPONSE', 'The service returned an invalid or incompatible response. Check the running CodeTrace version.'); }
function object(value: unknown): value is Record<string, unknown> { return !!value && typeof value === 'object' && !Array.isArray(value); }
function count(value: unknown): value is number { return Number.isSafeInteger(value) && Number(value) >= 0; }
function strings(value: unknown): value is string[] { return Array.isArray(value) && value.every(item => typeof item === 'string'); }

function repository(value: unknown): asserts value is RepositoryRecord {
  if (!object(value) || typeof value.id !== 'string' || !UUID.test(value.id) || typeof value.root !== 'string'
      || typeof value.name !== 'string' || !strings(value.exclusions) || !object(value.limits)
      || !count(value.limits.max_files) || !count(value.limits.max_file_bytes) || !count(value.limits.max_context_bytes)) invalid();
}

function snapshot(value: unknown, id: string, scope: Scope, source: boolean): asserts value is DiffSnapshot {
  if (!object(value) || value.repository_id !== id || value.scope !== scope || typeof value.snapshot_hash !== 'string'
      || !HASH.test(value.snapshot_hash) || !strings(value.untracked) || !strings(value.limitations)
      || !Array.isArray(value.files) || value.files.length > 100) invalid();
  for (const file of value.files) {
    if (!object(file) || typeof file.path !== 'string' || !(file.old_path === null || typeof file.old_path === 'string')
        || typeof file.status !== 'string' || !count(file.additions) || !count(file.deletions)
        || !(file.skip_reason === null || typeof file.skip_reason === 'string') || !Array.isArray(file.hunks)
        || typeof file.target_hash !== 'string') invalid();
    for (const hunk of file.hunks) {
      if (!object(hunk) || ![hunk.old_start, hunk.old_count, hunk.new_start, hunk.new_count].every(count)) invalid();
    }
    if (source && (typeof file.before !== 'string' || typeof file.after !== 'string' || typeof file.diff !== 'string'
        || !Array.isArray(file.added_lines) || !file.added_lines.every(count)
        || !Array.isArray(file.removed_lines) || !file.removed_lines.every(count))) invalid();
  }
}

export interface Inspection { repository: RepositoryDetail; staged: Snapshot; unstaged: Snapshot }

export class BackendClient {
  readonly address: URL;
  private requests = new Set<ClientRequest>();
  private disposed = false;
  private instance?: string;
  private root?: string;
  private workspace?: string;
  private selected?: RepositoryRecord;

  constructor(address: string, private readonly tokenFile: string, private readonly timeoutMs = 30_000) {
    this.address = serviceAddress(address);
  }

  private async request<T>(endpoint: string, authenticated = true): Promise<T> {
    if (this.disposed) throw new ClientError('REQUEST_CANCELLED', 'The local connection was closed.');
    const token = authenticated ? await readToken(this.tokenFile) : undefined;
    if (this.disposed) throw new ClientError('REQUEST_CANCELLED', 'The local connection was closed.');
    return new Promise<T>((resolve, reject) => {
      const request = httpRequest({ hostname: '127.0.0.1', port: this.address.port, path: `/api/v1${endpoint}`,
        method: 'GET', agent: false, headers: token ? { Authorization: `Bearer ${token}` } : {},
      }, response => {
        const chunks: Buffer[] = [];
        let bytes = 0;
        response.on('data', (chunk: Buffer) => {
          bytes += chunk.length;
          if (bytes > MAX_RESPONSE) { request.destroy(new ClientError('INVALID_API_RESPONSE', 'Service response exceeds 4 MiB. Reduce collection limits.')); return; }
          chunks.push(chunk);
        });
        response.on('error', () => request.destroy(new ClientError('SERVICE_UNAVAILABLE', 'The service disconnected. Check its terminal and reconnect.')));
        response.on('end', () => {
          try {
            if (response.statusCode !== 200) {
              if (response.statusCode && response.statusCode >= 300 && response.statusCode < 400) {
                throw new ClientError('REDIRECT_REJECTED', 'The local service redirected this request. Use its exact loopback address.');
              }
              let payload: unknown;
              try { payload = JSON.parse(Buffer.concat(chunks).toString('utf8')); } catch { invalid(); }
              const detail = object(payload) && object(payload.error) ? payload.error : {};
              const code = typeof detail.code === 'string' && Object.hasOwn(errors, detail.code) ? detail.code : 'API_ERROR';
              throw new ClientError(code, errors[code] ?? 'Local service request failed. Check its terminal and retry.');
            }
            if (!response.headers['content-type']?.includes('application/json')) invalid();
            const payload: unknown = JSON.parse(Buffer.concat(chunks).toString('utf8'));
            if (!object(payload)) invalid();
            resolve(payload as T);
          } catch (error) { reject(error instanceof ClientError ? error : new ClientError('INVALID_API_RESPONSE', 'The service returned unreadable JSON.')); }
        });
      });
      this.requests.add(request);
      const timer = setTimeout(() => request.destroy(new ClientError('REQUEST_TIMEOUT', 'Local service request timed out. Check its terminal and retry.')), this.timeoutMs);
      request.on('error', error => reject(error instanceof ClientError ? error : new ClientError('SERVICE_UNAVAILABLE', 'Cannot reach CodeTrace. Start the backend explicitly and check Service URL, then reconnect.')));
      request.on('close', () => { clearTimeout(timer); this.requests.delete(request); });
      request.end();
    });
  }

  private async status(): Promise<Status> {
    const status = await this.request<Status>('/status');
    if (status.api_version !== 1 || typeof status.instance_id !== 'string' || !UUID.test(status.instance_id)
        || !strings(status.capabilities) || !['repositories', 'changes'].every(item => status.capabilities.includes(item))) {
      throw new ClientError('API_VERSION_UNSUPPORTED', 'This extension requires CodeTrace API 1 with repository/change support.');
    }
    if (this.instance && this.instance !== status.instance_id) {
      throw new ClientError('SERVICE_RESTARTED', 'The backend restarted. Run CodeTrace: Reconnect to Backend before inspecting new snapshots.');
    }
    return status;
  }

  async connect(workspace: string): Promise<RepositoryDetail> {
    const health = await this.request<Health>('/health', false);
    if (health.service !== 'codetrace' || health.api_version !== 1 || health.status !== 'ready') {
      throw new ClientError('API_VERSION_UNSUPPORTED', 'The configured service is not a compatible CodeTrace API 1 instance.');
    }
    const status = await this.status();
    this.workspace = workspace;
    this.root = await realpath(workspace);
    for (let offset = 0; offset <= 100000; offset += 100) {
      const page = await this.request<RepositoryPage>(`/repositories?limit=100&offset=${offset}`);
      if (!Array.isArray(page.items) || page.items.length > 100 || !count(page.total)) invalid();
      for (const item of page.items) {
        repository(item);
        if (item.root === this.root) { this.selected = item; break; }
      }
      if (this.selected || offset + page.items.length >= page.total) break;
      if (!page.items.length) invalid();
    }
    if (!this.selected) throw new ClientError('REPOSITORY_NOT_REGISTERED', 'This workspace root is not registered. Register its exact Git root explicitly in the dashboard or CLI, then reconnect.');
    this.instance = status.instance_id;
    return this.verify();
  }

  private async verify(): Promise<RepositoryDetail> {
    if (!this.selected || !this.workspace || !this.root) throw new ClientError('NOT_CONNECTED', 'Reconnect to the backend first.');
    await this.status();
    let canonical: string;
    try { canonical = await realpath(this.workspace); }
    catch { throw new ClientError('WORKSPACE_UNAVAILABLE', 'The selected workspace is unavailable. Restore it and reconnect.'); }
    if (canonical !== this.root) throw new ClientError('WORKSPACE_CHANGED', 'The workspace now resolves to another directory. Reconnect after checking its registered root.');
    const detail = await this.request<RepositoryDetail>(`/repositories/${this.selected.id}`);
    repository(detail);
    if (detail.id !== this.selected.id || detail.root !== this.root || typeof detail.branch !== 'string') invalid();
    return detail;
  }

  async refresh(): Promise<Inspection> {
    const repository = await this.verify();
    const staged = await this.request<Snapshot>(`/repositories/${repository.id}/changes?scope=staged`);
    snapshot(staged, repository.id, 'staged', false);
    const unstaged = await this.request<Snapshot>(`/repositories/${repository.id}/changes?scope=unstaged`);
    snapshot(unstaged, repository.id, 'unstaged', false);
    return { repository, staged, unstaged };
  }

  async diff(scope: Scope, expectedHash?: string, filePath?: string): Promise<DiffSnapshot> {
    const repository = await this.verify();
    const query = new URLSearchParams({ scope });
    if (expectedHash) query.set('snapshot_hash', expectedHash);
    if (filePath) query.set('path', filePath);
    const result = await this.request<DiffSnapshot>(`/repositories/${repository.id}/diff?${query}`);
    snapshot(result, repository.id, scope, true);
    if (expectedHash && result.snapshot_hash !== expectedHash) invalid();
    return result;
  }

  dispose(): void {
    this.disposed = true;
    for (const request of this.requests) request.destroy(new ClientError('REQUEST_CANCELLED', 'The local connection was closed.'));
    this.requests.clear();
  }
}
