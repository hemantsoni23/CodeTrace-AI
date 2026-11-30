import { ReviewJob } from '../src/apiTypes';

export const reviewJob: ReviewJob = { provider: 'deterministic', local_model: null,
  id: '33333333-3333-4333-8333-333333333333', repository_id: '11111111-1111-4111-8111-111111111111',
  kind: 'review', status: 'completed', stage: null, scope: 'untracked', paths: ['sample.py', 'other.py'], snapshot_hash: 'a'.repeat(64), base_ref: null,
  limits: { max_files: 20, max_file_bytes: 524288, max_context_bytes: 204800 }, exclusions: [], retry_of: null, cancel_requested: false,
  created_at: '2026-11-29T00:00:00Z', started_at: null, finished_at: null, error_code: null, error_message: null,
  result: { provider: 'deterministic', context_scope: 'deterministic_ast', context_bytes: 0, attempts: 0, latency_ms: 0, summary: '1 warning', files_considered: 2, files_analyzed: 2, checks_run: 2, skipped: [], limitations: ['Heuristic only'], stale_at_completion: false,
    findings: [{ id: '22222222-2222-4222-8222-222222222222', fingerprint: 'b'.repeat(64), rule_id: 'PY001', rule_version: 1, category: 'correctness', severity: 'warning', title: 'Bare handler', description: 'Description', path: 'sample.py', side: 'after', line_start: 3, line_end: 4, snapshot_hash: 'a'.repeat(64), location_status: 'validated', evidence: 'New handler', suggested_action: 'Handle specific exceptions', source_attribution: 'unknown' }] },
};
