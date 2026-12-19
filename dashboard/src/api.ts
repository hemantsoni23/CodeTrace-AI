import type { components } from '../../contracts/api';

type Schemas = components['schemas'];
export type Repository = Schemas['RepositoryRecord'];
export type RepositoryDetail = Schemas['RepositoryDetail'];
export type RepositoryCreate = Schemas['RepositoryCreate'];
export type Changes = Schemas['ChangesResponse'];
export type Diff = Schemas['DiffResponse'];
export type DiffFile = Schemas['DiffFile'];
export type Scope = Changes['scope'];
export type Status = Schemas['ServiceStatus'];
export type ReviewJob = Schemas['ReviewJob'];
export type JobSummary = Schemas['JobSummary'];
export type Finding = Schemas['Finding'];
export type ReviewCreate = Schemas['ReviewCreate'];
export type JobPage = Schemas['JobPage'];
export type ReviewComparison = Schemas['ReviewComparison'];
export type ComparisonGroup = Schemas['ComparisonGroup'];
export type FindingFeedback = Schemas['FindingFeedback'];
export type RetentionSettings = Schemas['RetentionSettings'];
export type LocalModelOptions = Schemas['LocalModelOptions'];
export type ProviderReadiness = Schemas['ProviderReadiness'];
export type RuntimeProbe = Schemas['RuntimeProbe'];
export type HistoryFilters = { status?: string; scope?: string; created_from?: string; created_before?: string; offset?: number };
export type EvaluationCreate = Schemas['EvaluationCreate'];
export type EvaluationJob = Schemas['EvaluationJob'];
export type EvaluationComparison = Schemas['EvaluationComparison'];
export type EvaluationSummary = Schemas['EvaluationSummary'];
export type EvaluationDataset = Schemas['DatasetDetail'];
export type EvaluationEvidence = Schemas['EvaluationEvidence'];
export type JudgmentCreate = Schemas['JudgmentCreate'];
type Session = Schemas['SessionResult'];

export class ApiError extends Error {
  constructor(public code: string, message: string, public status = 0, public requestId?: string) {
    super(message);
  }
}

export class ApiClient {
  private csrf: string | null = null;

  clearSession() { this.csrf = null; }

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers = new Headers(init.headers);
    if (init.body) headers.set('Content-Type', 'application/json');
    if (this.csrf) headers.set('X-CSRF-Token', this.csrf);
    const timeout = AbortSignal.timeout(15_000);
    const signal = init.signal ? AbortSignal.any([init.signal, timeout]) : timeout;
    let response: Response;
    try {
      response = await fetch(`/api/v1${path}`, { ...init, headers, signal,
        credentials: 'same-origin', cache: 'no-store', redirect: 'error' });
    } catch (error) {
      if (init.signal?.aborted) throw error;
      throw new ApiError('SERVICE_UNAVAILABLE', 'Cannot reach the local service. Check its terminal, then retry.');
    }
    if (!response.ok) {
      const payload = await response.json().catch(() => null);
      throw new ApiError(payload?.error?.code ?? 'HTTP_ERROR',
        payload?.error?.message ?? 'The service could not complete this request.', response.status,
        payload?.error?.request_id);
    }
    if (response.status === 204) return undefined as T;
    try { return await response.json() as T; }
    catch { throw new ApiError('INVALID_RESPONSE', 'The service returned an unreadable response.'); }
  }

  async health() {
    const health = await this.request<Schemas['Health']>('/health');
    if (health.service !== 'codetrace' || health.api_version !== 1 || health.status !== 'ready') {
      throw new ApiError('API_VERSION_UNSUPPORTED', 'This dashboard needs CodeTrace API version 1.');
    }
    return health;
  }

  async restore() {
    const session = await this.request<Session>('/session/inspect', { method: 'POST' });
    this.csrf = session.csrf_token;
  }

  async signIn(token: string) {
    const session = await this.request<Session>('/session', { method: 'POST', body: JSON.stringify({ token }) });
    this.csrf = session.csrf_token;
  }

  async signOut() {
    await this.request<void>('/session', { method: 'DELETE' });
    this.clearSession();
  }

  async status() {
    const status = await this.request<Status>('/status');
    if (status.api_version !== 1) throw new ApiError('API_VERSION_UNSUPPORTED', 'This dashboard needs CodeTrace API version 1.');
    return status;
  }

  repositories(offset = 0) {
    return this.request<Schemas['RepositoryPage']>(`/repositories?limit=50&offset=${offset}`);
  }
  evaluationDatasets(signal?: AbortSignal) { return this.request<Schemas['DatasetPage']>('/evaluation-datasets', { signal }); }
  evaluationDataset(id: string, signal?: AbortSignal) { return this.request<EvaluationDataset>(`/evaluation-datasets/${encodeURIComponent(id)}`, { signal }); }
  evaluations(offset: number, status: string, split: string, signal?: AbortSignal) {
    const query = new URLSearchParams({ limit: '20', offset: String(offset) });
    if (status) query.set('status', status); if (split) query.set('split', split);
    return this.request<Schemas['EvaluationPage']>(`/evaluations?${query}`, { signal });
  }
  evaluation(id: string, signal?: AbortSignal) { return this.request<EvaluationJob>(`/evaluations/${encodeURIComponent(id)}`, { signal }); }
  compareEvaluations(baselineId: string, candidateId: string, signal?: AbortSignal) {
    return this.request<EvaluationComparison>(`/evaluations/compare?${new URLSearchParams({ baseline_id: baselineId, candidate_id: candidateId })}`, { signal });
  }
  startEvaluation(payload: EvaluationCreate, key: string, signal?: AbortSignal) { return this.request<EvaluationJob>('/evaluations', { method: 'POST', headers: { 'Idempotency-Key': key }, body: JSON.stringify(payload), signal }); }
  cancelEvaluation(id: string, signal?: AbortSignal) { return this.request<EvaluationJob>(`/evaluations/${encodeURIComponent(id)}/cancel`, { method: 'POST', signal }); }
  retryEvaluation(id: string, key: string, signal?: AbortSignal) { return this.request<EvaluationJob>(`/evaluations/${encodeURIComponent(id)}/retry`, { method: 'POST', headers: { 'Idempotency-Key': key }, signal }); }
  deleteEvaluation(id: string, signal?: AbortSignal) { return this.request<Schemas['EvaluationDeletion']>(`/evaluations/${encodeURIComponent(id)}`, { method: 'DELETE', signal }); }
  evaluationEvidence(id: string, caseId: string, signal?: AbortSignal) { return this.request<EvaluationEvidence>(`/evaluations/${encodeURIComponent(id)}/cases/${encodeURIComponent(caseId)}/evidence`, { signal }); }
  judgeEvaluation(id: string, caseId: string, payload: JudgmentCreate, signal?: AbortSignal) { return this.request<EvaluationJob>(`/evaluations/${encodeURIComponent(id)}/cases/${encodeURIComponent(caseId)}/judgment`, { method: 'PUT', body: JSON.stringify(payload), signal }); }
  clearEvaluationJudgment(id: string, caseId: string, revision: number, signal?: AbortSignal) { return this.request<EvaluationJob>(`/evaluations/${encodeURIComponent(id)}/cases/${encodeURIComponent(caseId)}/judgment?expected_revision=${revision}`, { method: 'DELETE', signal }); }
  active() { return this.request<Schemas['ActiveRepository']>('/repositories/active'); }
  select(repository_id: string) {
    return this.request<Schemas['ActiveRepository']>('/repositories/active', {
      method: 'PUT', body: JSON.stringify({ repository_id }),
    });
  }
  register(payload: RepositoryCreate) {
    return this.request<RepositoryDetail>('/repositories', { method: 'POST', body: JSON.stringify(payload) });
  }
  remove(id: string) { return this.request<void>(`/repositories/${encodeURIComponent(id)}`, { method: 'DELETE' }); }
  detail(id: string, signal?: AbortSignal) {
    return this.request<RepositoryDetail>(`/repositories/${encodeURIComponent(id)}`, { signal });
  }
  changes(id: string, scope: Scope, signal?: AbortSignal) {
    return this.request<Changes>(`/repositories/${encodeURIComponent(id)}/changes?scope=${scope}`, { signal });
  }
  diff(id: string, scope: Scope, hash: string | null, filePath?: string, signal?: AbortSignal) {
    const query = new URLSearchParams({ scope });
    if (hash) query.set('snapshot_hash', hash);
    if (filePath) query.set('path', filePath);
    return this.request<Diff>(`/repositories/${encodeURIComponent(id)}/diff?${query}`, { signal });
  }

  adapters(signal?: AbortSignal) { return this.request<AdapterCapabilities>('/provenance/adapters', { signal }); }
  inspectCodexHook(id: string, event: CodexHookInput, signal?: AbortSignal) { return this.request<CodexHookInspection>(`/repositories/${encodeURIComponent(id)}/provenance/codex/inspect`, { method: 'POST', body: JSON.stringify({ event }), signal }); }
  provenance(id: string, scope: Scope, paths: string[] = [], hash: string | null = null, signal?: AbortSignal) {
    const query = new URLSearchParams({ scope });
    for (const path of paths) query.append('path', path);
    if (hash) query.set('snapshot_hash', hash);
    return this.request<ProvenanceReport>(`/repositories/${encodeURIComponent(id)}/provenance?${query}`, { signal });
  }
  sourceLabels(id: string, offset = 0, signal?: AbortSignal) { return this.request<LabelPage>(`/repositories/${encodeURIComponent(id)}/provenance/labels?limit=20&offset=${offset}`, { signal }); }
  labelSource(payload: LabelCreate, signal?: AbortSignal) { return this.request<SourceLabel>('/provenance/labels', { method: 'POST', body: JSON.stringify(payload), signal }); }
  deleteSourceLabel(id: string, signal?: AbortSignal) { return this.request<Schemas['LabelDeletion']>(`/provenance/labels/${encodeURIComponent(id)}`, { method: 'DELETE', signal }); }

  search(id: string, query: string, kind: SearchPage['kind'] = 'all', offset = 0, signal?: AbortSignal) { return this.request<SearchPage>(`/repositories/${encodeURIComponent(id)}/search?${new URLSearchParams({ q: query, kind, limit: '20', offset: String(offset) })}`, { signal }); }
  indexedSource(id: string, generation: string, path: string, hash: string, start = 1, end = 80, signal?: AbortSignal) { return this.request<IndexedSource>(`/repositories/${encodeURIComponent(id)}/source?${new URLSearchParams({ generation_id: generation, path, content_hash: hash, line_start: String(start), line_end: String(end) })}`, { signal }); }
  previewContext(id: string, payload: Schemas['ContextPreviewCreate'], signal?: AbortSignal) { return this.request<ContextPreview>(`/repositories/${encodeURIComponent(id)}/context/preview`, { method: 'POST', body: JSON.stringify(payload), signal }); }
  indexStatus(id: string, signal?: AbortSignal) { return this.request<IndexStatus>(`/repositories/${encodeURIComponent(id)}/index`, { signal }); }
  indexFiles(id: string, offset = 0, signal?: AbortSignal) { return this.request<IndexedFilePage>(`/repositories/${encodeURIComponent(id)}/index/files?limit=20&offset=${offset}`, { signal }); }
  indexFile(id: string, path: string, signal?: AbortSignal) { return this.request<IndexedFile>(`/repositories/${encodeURIComponent(id)}/index/file?${new URLSearchParams({ path })}`, { signal }); }
  startIndex(id: string, key: string) { return this.request<IndexJob>(`/repositories/${encodeURIComponent(id)}/index`, { method: 'POST', body: '{}', headers: { 'Idempotency-Key': key } }); }
  changeIndex(job: string, action: 'cancel' | 'retry', key?: string) { return this.request<IndexJob>(`/index-jobs/${encodeURIComponent(job)}/${action}`, { method: 'POST', ...(key ? { headers: { 'Idempotency-Key': key } } : {}) }); }
  clearIndex(id: string) { return this.request<Schemas['IndexDeletion']>(`/repositories/${encodeURIComponent(id)}/index`, { method: 'DELETE' }); }

  inspectModel(payload: RuntimeProbe, signal?: AbortSignal) {
    return this.request<ProviderReadiness>('/providers/local-model/inspect', { method: 'POST', body: JSON.stringify(payload), signal });
  }
  jobs(repositoryId: string, signal?: AbortSignal, filters: HistoryFilters = {}) {
    const query = new URLSearchParams({ repository_id: repositoryId, limit: '20' });
    for (const [key, value] of Object.entries(filters)) if (value !== undefined && value !== '') query.set(key, String(value));
    return this.request<JobPage>(`/jobs?${query}`, { signal });
  }
  feedback(id: string, signal?: AbortSignal) { return this.request<Schemas['JobFeedback']>(`/jobs/${encodeURIComponent(id)}/feedback`, { signal }); }
  setFeedback(job: string, finding: string, rating: FindingFeedback['rating'], signal?: AbortSignal) {
    return this.request<FindingFeedback>(`/jobs/${encodeURIComponent(job)}/findings/${encodeURIComponent(finding)}/feedback`, { method: 'PUT', body: JSON.stringify({ rating }), signal });
  }
  deleteJob(id: string, signal?: AbortSignal) { return this.request<Schemas['HistoryDeletion']>(`/jobs/${encodeURIComponent(id)}`, { method: 'DELETE', signal }); }
  clearHistory(repository: string | null, signal?: AbortSignal) { return this.request<Schemas['HistoryDeletion']>(`/jobs${repository ? `?repository_id=${encodeURIComponent(repository)}` : ''}`, { method: 'DELETE', signal }); }
  retention(signal?: AbortSignal) { return this.request<RetentionSettings>('/history/retention', { signal }); }
  saveRetention(value: RetentionSettings, signal?: AbortSignal) { return this.request<RetentionSettings>('/history/retention', { method: 'PUT', body: JSON.stringify(value), signal }); }
  prune(signal?: AbortSignal) { return this.request<Schemas['HistoryDeletion']>('/history/prune', { method: 'POST', signal }); }
  job(id: string, signal?: AbortSignal) {
    return this.request<ReviewJob>(`/jobs/${encodeURIComponent(id)}`, { signal });
  }
  compareReviews(baseline: string, candidate: string, signal?: AbortSignal) {
    return this.request<ReviewComparison>(`/reviews/compare?${new URLSearchParams({ baseline_id: baseline, candidate_id: candidate })}`, { signal });
  }
  startReview(payload: ReviewCreate, key: string, signal?: AbortSignal) {
    return this.request<ReviewJob>('/reviews', { method: 'POST', body: JSON.stringify(payload),
      headers: { 'Idempotency-Key': key }, signal });
  }
  cancelReview(id: string, signal?: AbortSignal) {
    return this.request<ReviewJob>(`/jobs/${encodeURIComponent(id)}/cancel`, { method: 'POST', signal });
  }
  retryReview(id: string, key: string, signal?: AbortSignal) {
    return this.request<ReviewJob>(`/jobs/${encodeURIComponent(id)}/retry`, {
      method: 'POST', headers: { 'Idempotency-Key': key }, signal,
    });
  }
  reviewEvidence(job: ReviewJob, signal?: AbortSignal) {
    const query = new URLSearchParams({ scope: job.scope, snapshot_hash: job.snapshot_hash });
    for (const filePath of job.paths) query.append('path', filePath);
    return this.request<Diff>(`/repositories/${encodeURIComponent(job.repository_id)}/diff?${query}`, { signal });
  }
}

export function errorText(error: unknown): string {
  if (error instanceof ApiError) {
    return `${error.message}${error.requestId ? ` Request: ${error.requestId}` : ''}`;
  }
  return 'Something went wrong. Retry the action.';
}

export type IndexStatus = Schemas['IndexStatus'];
export type IndexJob = Schemas['IndexJob'];
export type IndexedFilePage = Schemas['IndexedFilePage'];
export type IndexedFile = Schemas['IndexedFileDetail'];
export type SearchPage = Schemas['SearchPage'];
export type SearchHit = Schemas['SearchHit'];
export type IndexedSource = Schemas['IndexedSource'];
export type ContextOptions = Schemas['ContextOptions'];
export type ContextPreview = Schemas['ContextPreview'];
export type ContextSelection = Schemas['ContextSelection'];

export type ProvenanceReport = Schemas['ProvenanceReport'];
export type ProvenanceFile = Schemas['ProvenanceFile'];
export type LabelCreate = Schemas['LabelCreate'];
export type SourceLabel = Schemas['SourceLabel'];
export type LabelPage = Schemas['LabelPage'];

export type AdapterCapabilities = Schemas['AdapterCapabilities'];
export type CodexHookInput = Schemas['CodexHookInput'];
export type CodexHookInspection = Schemas['CodexHookInspection'];
