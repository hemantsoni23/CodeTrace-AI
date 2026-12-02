import { request as httpRequest, ClientRequest } from 'node:http';
import { realpath } from 'node:fs/promises';
import { ClientError, readToken, serviceAddress } from './credentials';
import { Health, Status, RepositoryPage, RepositoryDetail, RepositoryRecord, Snapshot, DiffSnapshot, Scope, ReviewJob, JobPage, ReviewCreate } from './apiTypes';
import { FindingFeedback, JobFeedback, RetentionSettings, HistoryDeletion, HistoryFilters, RuntimeProbe, ProviderReadiness } from './apiTypes';
import { SearchPage, IndexedSource, IndexedSourceRequest } from './apiTypes';
import { AdapterCapabilities, ProvenanceReport, SourceLabel, LabelCreate, LabelPage, ReviewComparison } from './apiTypes';
import { validateComparison } from './comparison';
import { validateProvenance, validateSourceLabel, sameLabelTarget, validateAdapterCapabilities } from './provenance';
import { validateJob, findingEvidence } from './reviews';

const MAX_RESPONSE = 4 * 1024 * 1024;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const HASH = /^[0-9a-f]{64}$/;
const errors: Record<string, string> = {
  COMPARISON_SAME_RUN: 'Choose two distinct saved reviews.',
  COMPARISON_NOT_COMPLETED: 'Both selected reviews must have completed results.',
  COMPARISON_REPOSITORY_MISMATCH: 'Choose reviews from the same registered repository.',
  COMPARISON_LIMIT: 'Comparison supports at most 100 retained findings per run.',
  COMPARISON_UNAVAILABLE: 'A retained result cannot be compared with the current contract.',
  LABEL_TARGET_INVALID: 'Choose a collected Python change with added lines.',
  LABEL_RANGE_INVALID: 'Choose at most 1000 contiguous changed after-side lines.',
  LABEL_NOT_FOUND: 'This source label was removed. Refresh source labels.',
  PROVENANCE_LIMIT: 'This repository retains 500 labels. Remove older labels before adding more.',
  INDEX_CHANGED: 'Index generation changed. Search or refresh the index again.',
  SOURCE_CHANGED: 'Saved source no longer matches the indexed hash. Refresh the index.',
  SOURCE_UNAVAILABLE: 'The indexed source is no longer included or available.',
  INDEX_FILE_NOT_FOUND: 'File metadata is not present in the current index.',
  SOURCE_RANGE_INVALID: 'Requested source range is no longer available.',
  SOURCE_EXCERPT_TOO_LARGE: 'The source line exceeds the excerpt byte limit.',
  CONTEXT_TIMEOUT: 'Context collection exceeded its deadline.',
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
  MODEL_RUNTIME_UNAVAILABLE: 'Cannot reach the selected local runtime. Start it explicitly with cloud features disabled.',
  MODEL_RUNTIME_ERROR: 'Local runtime rejected readiness or generation. Check its version and installed model.',
  MODEL_RUNTIME_INVALID: 'Local runtime returned invalid or oversized data.',
  MODEL_NOT_LOCAL: 'Selected model is not identified as supported local GGUF metadata.',
  MODEL_TIMEOUT: 'Local runtime readiness or model request timed out.',
  VALIDATION_ERROR: 'History filters or submitted fields are invalid. Check the scope, timezone-aware dates and retention bounds.',
  JOB_ACTIVE: 'Cancel this review and wait for it to finish before deletion.',
  FINDING_NOT_FOUND: 'This finding is no longer present in the selected review.',
  JOB_NOT_FOUND: 'This review no longer exists. Refresh recent reviews.',
  JOB_NOT_RETRYABLE: 'Only failed, cancelled or interrupted reviews can be retried.',
  IDEMPOTENCY_CONFLICT: 'This submission key belongs to different inputs. Refresh reviews before submitting again.',
  QUEUE_FULL: 'The review queue is full. Wait for pending reviews or cancel one.',
  JOB_LIMIT: 'Review storage is full. Manage retained jobs through the service.',
  SERVICE_STOPPING: 'The backend is stopping. Reconnect after it starts again.',
};

function relativePath(path: unknown): path is string { return typeof path === 'string' && path.length > 0 && path.length <= 4096 && !path.startsWith('/') && !path.includes('\0') && !path.split(/[\\/]/).some(part => part === '..' || part === '.git'); }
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
  private historyCapabilities?: string[];
  private root?: string;
  private workspace?: string;
  private selected?: RepositoryRecord;

  constructor(address: string, private readonly tokenFile: string, private readonly timeoutMs = 30_000) {
    this.address = serviceAddress(address);
  }

  private async request<T>(endpoint: string, authenticated = true, options?: { body?: unknown; key?: string; post?: true; method?: 'GET' | 'PUT' | 'DELETE'; signal?: AbortSignal }): Promise<T> {
    if (this.disposed || options?.signal?.aborted) throw new ClientError('REQUEST_CANCELLED', 'The local request was cancelled.');
    const token = authenticated ? await readToken(this.tokenFile) : undefined;
    if (this.disposed || options?.signal?.aborted) throw new ClientError('REQUEST_CANCELLED', 'The local request was cancelled.');
    const body = options?.body === undefined ? undefined : JSON.stringify(options.body);
    if (body && Buffer.byteLength(body) > 65536) throw new ClientError('REQUEST_TOO_LARGE', 'Review request exceeds 64 KiB. Reduce selected paths.');
    return new Promise<T>((resolve, reject) => {
      const request = httpRequest({ hostname: '127.0.0.1', port: this.address.port, path: `/api/v1${endpoint}`,
        signal: options?.signal,
        method: options?.method ?? (options ? 'POST' : 'GET'), agent: false, headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}),
          ...(body ? { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(body) } : {}),
          ...(options?.key ? { 'Idempotency-Key': options.key } : {}) },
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
            if (response.statusCode !== 200 && !(options && (response.statusCode === 201 || response.statusCode === 202))) {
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
      const timer = setTimeout(() => request.destroy(new ClientError('REQUEST_TIMEOUT', options && options.method !== 'GET'
        ? 'Action response timed out; the backend may have accepted it. Refresh the affected data before repeating the action.'
        : 'Local service request timed out. Check its terminal and retry.')), this.timeoutMs);
      request.on('error', error => reject(options?.signal?.aborted ? new ClientError('REQUEST_CANCELLED', 'The local request was cancelled.') : error instanceof ClientError ? error : new ClientError('SERVICE_UNAVAILABLE', 'Cannot reach CodeTrace. Start the backend explicitly and check Service URL, then reconnect.')));
      request.on('close', () => { clearTimeout(timer); this.requests.delete(request); });
      request.end(body);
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
    this.historyCapabilities = status.capabilities;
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

  private async verify(reviews = false): Promise<RepositoryDetail> {
    if (!this.selected || !this.workspace || !this.root) throw new ClientError('NOT_CONNECTED', 'Reconnect to the backend first.');
    const status = await this.status();
    if (reviews && !['reviews', 'jobs'].every(item => status.capabilities.includes(item))) {
      throw new ClientError('API_VERSION_UNSUPPORTED', 'Review controls require a backend with review/job support (0.5.0 or later).');
    }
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

  private async verifyProvenance() {
    await this.verify(true);
    if (!this.historyCapabilities?.includes('provenance')) throw new ClientError('API_VERSION_UNSUPPORTED', 'Source labels require backend 0.10.0 or later.');
  }

  async adapters(): Promise<AdapterCapabilities> {
    await this.verify(true);
    if (!this.historyCapabilities?.includes('adapter_inspection')) throw new ClientError('API_VERSION_UNSUPPORTED', 'Adapter inspection requires backend 0.11.0 or later.');
    const result = await this.request<AdapterCapabilities>('/provenance/adapters');
    validateAdapterCapabilities(result);
    return result;
  }

  async provenance(scope: Scope, paths: string[] = [], expected: string | null = null): Promise<ProvenanceReport> {
    await this.verifyProvenance();
    const query = new URLSearchParams({ scope });
    for (const path of paths) query.append('path', path);
    if (expected) query.set('snapshot_hash', expected);
    const result = await this.request<ProvenanceReport>(`/repositories/${this.selected!.id}/provenance?${query}`);
    validateProvenance(result, this.selected!.id, scope, paths, expected);
    return result;
  }

  async sourceLabels(offset = 0): Promise<LabelPage> {
    await this.verifyProvenance();
    const result = await this.request<LabelPage>(`/repositories/${this.selected!.id}/provenance/labels?limit=50&offset=${offset}`);
    if (result.repository_id !== this.selected!.id || !Array.isArray(result.items) || result.items.length > 50 || !count(result.total) || result.offset !== offset || result.limit !== 50) invalid();
    for (const label of result.items) validateSourceLabel(label, this.selected!.id);
    return result;
  }

  async labelSource(input: Omit<LabelCreate, 'repository_id'>): Promise<SourceLabel> {
    await this.verifyProvenance();
    const result = await this.request<SourceLabel>('/provenance/labels', true, { post: true, body: { ...input, repository_id: this.selected!.id } });
    validateSourceLabel(result, this.selected!.id);
    if (!sameLabelTarget(result, input)) invalid();
    return result;
  }

  async deleteSourceLabel(id: string): Promise<void> {
    await this.verifyProvenance();
    if (!UUID.test(id)) throw new ClientError('INVALID_SELECTION', 'Select a valid source-label UUID.');
    const result = await this.request<{ id: string; deleted: boolean }>(`/provenance/labels/${id}`, true, { method: 'DELETE' });
    if (result.id !== id || result.deleted !== true) invalid();
  }

  async search(query: string): Promise<SearchPage> {
    await this.verify(true);
    if (!this.historyCapabilities?.includes('search')) throw new ClientError('API_VERSION_UNSUPPORTED', 'Indexed search requires backend 0.9.0 or later.');
    if (!query.trim() || query.length > 200) throw new ClientError('INVALID_SELECTION', 'Enter 1–200 search characters.');
    const result = await this.request<SearchPage>(`/repositories/${this.selected!.id}/search?${new URLSearchParams({ q: query.trim(), limit: '20' })}`);
    if (result.query !== query.trim() || result.kind !== 'all' || result.freshness !== 'not_checked' || result.repository_id !== this.selected!.id || result.generation_id !== null && !UUID.test(result.generation_id ?? '') || !Array.isArray(result.items) || result.items.length > 20 || !count(result.total)) invalid();
    for (const hit of result.items) {
      if (!relativePath(hit.path) || hit.content_hash !== null && !HASH.test(hit.content_hash) || !['filename','symbol','lexical'].includes(hit.kind) || !count(hit.score) || !strings(hit.reasons)
          || hit.line_start !== null && (!count(hit.line_start) || hit.line_start < 1 || !count(hit.line_end) || hit.line_end < hit.line_start)) invalid();
    }
    return result;
  }

  async indexedSource(input: IndexedSourceRequest): Promise<IndexedSource> {
    await this.verify(true);
    if (!this.historyCapabilities?.includes('search')) throw new ClientError('API_VERSION_UNSUPPORTED', 'Indexed source requires backend 0.9.0 or later.');
    if (!input || !object(input) || !relativePath(input.path) || !UUID.test(input.generation_id) || !HASH.test(input.content_hash)) invalid();
    const start = input.line_start ?? 1, end = Math.min(input.line_end ?? start + 79, start + 199);
    if (!count(start) || start < 1 || !count(end) || end < start) invalid();
    const result = await this.request<IndexedSource>(`/repositories/${this.selected!.id}/source?${new URLSearchParams({ path: input.path, generation_id: input.generation_id, content_hash: input.content_hash, line_start: String(start), line_end: String(end) })}`);
    if (result.repository_id !== this.selected!.id || result.path !== input.path || result.generation_id !== input.generation_id || result.content_hash !== input.content_hash || result.freshness !== 'matched_at_read' || result.source_scope !== 'saved_worktree'
        || !Array.isArray(result.lines) || !result.lines.length || result.lines.length > 200 || result.line_start !== start || result.line_end !== start + result.lines.length - 1 || result.line_end > end || typeof result.truncated !== 'boolean'
        || !result.lines.every((line, i) => line.line === start + i && typeof line.text === 'string') || result.lines.reduce((bytes, line) => bytes + Buffer.byteLength(line.text), 0) > 32768 || Buffer.byteLength(JSON.stringify(result.lines)) > 256 * 1024) invalid();
    return result;
  }

  async inspectModel(input: RuntimeProbe): Promise<ProviderReadiness> {
    await this.verify(true);
    if (!this.historyCapabilities?.includes('local_model')) throw new ClientError('API_VERSION_UNSUPPORTED', 'Local-model controls require backend 0.7.0 or later.');
    serviceAddress(input.runtime_url ?? 'http://127.0.0.1:11434');
    const result = await this.request<ProviderReadiness>('/providers/local-model/inspect', true, { post: true, body: input });
    if (result.provider !== 'local_model' || result.runtime_url !== (input.runtime_url ?? 'http://127.0.0.1:11434')
        || result.selected_model !== (input.model ?? null)
        || !['ready','model_missing','model_not_selected'].includes(result.state) || typeof result.runtime_version !== 'string'
        || !Array.isArray(result.models) || result.models.length > 200) invalid();
    for (const model of result.models) if (typeof model.name !== 'string' || model.name.length > 128 || !/^(sha256:)?[0-9a-f]{64}$/.test(model.digest) || !count(model.size_bytes) || model.size_bytes === 0) invalid();
    return result;
  }

  async jobs(filters: HistoryFilters = {}): Promise<JobPage> {
    await this.verifyHistory();
    const repository = this.selected!;
    const query = new URLSearchParams({ repository_id: repository.id, limit: '20' });
    for (const [key, value] of Object.entries(filters)) if (value !== undefined && value !== '') query.set(key, String(value));
    const page = await this.request<JobPage>(`/jobs?${query}`);
    if (!Array.isArray(page.items) || page.items.length > 20 || !count(page.total)) invalid();
    for (const item of page.items) validateJob(item, repository.id, false);
    return page;
  }

  async job(id: string): Promise<ReviewJob> {
    id = id.trim().toLowerCase();
    if (!UUID.test(id)) throw new ClientError('INVALID_JOB_ID', 'Enter a valid review UUID.');
    const repository = await this.verify(true);
    const result = await this.request<ReviewJob>(`/jobs/${id}`);
    validateJob(result, repository.id);
    if (result.id !== id) invalid();
    return result;
  }

  async compareReviews(baseline: string, candidate: string, signal?: AbortSignal): Promise<ReviewComparison> {
    baseline = baseline.trim().toLowerCase(); candidate = candidate.trim().toLowerCase();
    if (!UUID.test(baseline) || !UUID.test(candidate) || baseline === candidate) throw new ClientError('INVALID_JOB_ID', 'Choose two distinct review UUIDs.');
    if (signal?.aborted) throw new ClientError('REQUEST_CANCELLED', 'Comparison cancelled.');
    const repository = await this.verify(true);
    if (!this.historyCapabilities?.includes('comparison')) throw new ClientError('API_VERSION_UNSUPPORTED', 'Saved comparison requires backend 0.13.0 or later.');
    const result = await this.request<ReviewComparison>(`/reviews/compare?${new URLSearchParams({ baseline_id: baseline, candidate_id: candidate })}`, true, { method: 'GET', signal });
    validateComparison(result, repository.id, baseline, candidate);
    return result;
  }

  get repositoryId(): string | undefined { return this.selected?.id; }

  async startReview(input: Omit<ReviewCreate, 'repository_id'>, key: string): Promise<ReviewJob> {
    const repository = await this.verify(true);
    const result = await this.request<ReviewJob>('/reviews', true, { post: true, body: { ...input, repository_id: repository.id }, key });
    validateJob(result, repository.id);
    return result;
  }

  async changeJob(id: string, action: 'cancel' | 'retry', key?: string): Promise<ReviewJob> {
    id = (await this.job(id)).id;
    const result = await this.request<ReviewJob>(`/jobs/${id}/${action}`, true, { post: true, key });
    validateJob(result, this.selected!.id);
    if (action === 'cancel' ? result.id !== id : result.retry_of !== id) invalid();
    return result;
  }

  async evidence(jobId: string, findingId: string) {
    const job = await this.job(jobId);
    const finding = job.result?.findings?.find(item => item.id === findingId);
    if (!finding) throw new ClientError('INVALID_FINDING', 'This finding does not belong to the selected completed review.');
    const query = new URLSearchParams({ scope: job.scope, snapshot_hash: job.snapshot_hash });
    for (const file of job.paths) query.append('path', file);
    const diff = await this.request<DiffSnapshot>(`/repositories/${job.repository_id}/diff?${query}`);
    snapshot(diff, job.repository_id, job.scope, true);
    return { job, finding, file: findingEvidence(job, finding, diff) };
  }

  private async verifyHistory() {
    await this.verify(true);
    if (!['history', 'feedback', 'retention'].every(item => (this.historyCapabilities ?? []).includes(item))) {
      throw new ClientError('API_VERSION_UNSUPPORTED', 'History management requires CodeTrace backend 0.6.0 or later.');
    }
  }

  async feedback(job: ReviewJob): Promise<JobFeedback> {
    await this.verifyHistory();
    validateJob(job, this.selected!.id);
    const result = await this.request<JobFeedback>(`/jobs/${job.id}/feedback`);
    if (result.job_id !== job.id || !Array.isArray(result.items) || result.items.length > 100) invalid();
    for (const item of result.items) {
      if (!job.result?.findings?.some(finding => finding.id === item.finding_id) || !['useful','not_useful','unresolved'].includes(item.rating) || typeof item.updated_at !== 'string') invalid();
    }
    return result;
  }

  async setFeedback(jobId: string, findingId: string, rating: FindingFeedback['rating']): Promise<FindingFeedback> {
    const job = await this.job(jobId); await this.verifyHistory();
    if (!UUID.test(findingId) || !job.result?.findings?.some(item => item.id === findingId)) throw new ClientError('INVALID_FINDING', 'Select a finding from this completed review.');
    const result = await this.request<FindingFeedback>(`/jobs/${job.id}/findings/${findingId}/feedback`, true, { method: 'PUT', body: { rating } });
    if (result.finding_id !== findingId || result.rating !== rating || typeof result.updated_at !== 'string') invalid();
    return result;
  }

  private deletion(value: HistoryDeletion): HistoryDeletion {
    if (!count(value.deleted_jobs) || !count(value.pending_jobs)) invalid();
    return value;
  }
  async deleteJob(id: string): Promise<HistoryDeletion> {
    const job = await this.job(id); await this.verifyHistory();
    return this.deletion(await this.request<HistoryDeletion>(`/jobs/${job.id}`, true, { method: 'DELETE' }));
  }
  async clearHistory(all = false): Promise<HistoryDeletion> {
    await this.verifyHistory();
    return this.deletion(await this.request<HistoryDeletion>(`/jobs${all ? '' : `?repository_id=${this.selected!.id}`}`, true, { method: 'DELETE' }));
  }
  async retention(value?: RetentionSettings): Promise<RetentionSettings> {
    await this.verifyHistory();
    const result = await this.request<RetentionSettings>('/history/retention', true, value ? { method: 'PUT', body: value } : undefined);
    if (!(result.max_age_days === null || count(result.max_age_days) && result.max_age_days >= 1 && result.max_age_days <= 3650)
        || !(result.max_terminal_jobs === null || count(result.max_terminal_jobs) && result.max_terminal_jobs >= 1 && result.max_terminal_jobs <= 1000)) invalid();
    return result;
  }

  dispose(): void {
    this.disposed = true;
    for (const request of this.requests) request.destroy(new ClientError('REQUEST_CANCELLED', 'The local connection was closed.'));
    this.requests.clear();
  }
}
