import type { EvaluationComparison } from '../api';
import { evaluation as job } from './evaluation';

export const baselineId = job.id;
export const candidateId = '77777777-7777-4777-8777-777777777777';

export function evaluationComparison(): EvaluationComparison {
  const { cases: _cases, ...dataset } = job.dataset;
  const quality: EvaluationComparison['baseline']['quality'] = { basis: 'human_judgment', policy: 'human_issue_assignment_v1', available: false, pending_cases: 1, uncertain_findings: 0, true_positives: null, false_positives: null, false_negatives: null, precision: null, recall: null, false_positives_per_clean_change: null };
  const baseline: EvaluationComparison['baseline'] = { id: baselineId, status: 'completed', report_status: 'completed', dataset_sha256: dataset.sha256, options: job.options, backend_version: job.backend_version, matching_policy: job.matching_policy, created_at: job.created_at, started_at: job.started_at, finished_at: job.finished_at, error_code: null, error_message: null, environment: job.result!.environment, metrics: job.result!.metrics, duration_ms: 10, quality };
  const candidate = { ...baseline, id: candidateId, duration_ms: 20 };
  const names = ['completed_cases', 'failed_cases', 'cancelled_cases', 'not_run_cases', 'findings', 'skipped_files', 'no_checks_cases', 'location_validity', 'completion_rate', 'failure_rate', 'mean_duration_ms', 'p95_duration_ms', 'duration_ms'] as const;
  const qualities = ['true_positives', 'false_positives', 'false_negatives', 'precision', 'recall', 'false_positives_per_clean_change'] as const;
  const result: EvaluationComparison['cases'][number]['baseline'] = { status: 'completed', error_code: null, checks_run: 1, findings: 1, skipped_files: 0, duration_ms: 10, snapshot_hash: job.result!.cases[0].snapshot_hash, model: 'fixture-code:1', model_digest: 'b'.repeat(64), runtime_version: 'fixture-runtime', requested_context: 'diff_only', effective_context: 'diff_only', context_bytes: 100, related_files: 0, judgment_revision: null, true_positives: null, false_positives: null, false_negatives: null };
  return { format_version: 1, comparison_policy: 'same_cases_and_scoring_v1', computed_at: job.created_at, dataset, selected_cases: 1, known_issues: 1, clean_cases: 0, ambiguous_cases: 0, baseline, candidate, quality_comparable: false, quality_blockers: ['baseline_quality_incomplete', 'candidate_quality_incomplete'], configuration_differences: [], environment_differences: [],
    structural_deltas: names.map(name => { const a = name === 'duration_ms' ? baseline.duration_ms : baseline.metrics[name]; const b = name === 'duration_ms' ? candidate.duration_ms : candidate.metrics[name]; return { name, baseline: a, candidate: b, delta: a === null || b === null ? null : b - a }; }),
    quality_deltas: qualities.map(name => ({ name, baseline: null, candidate: null, delta: null })),
    cases: [{ id: job.result!.cases[0].id, title: '<img src=x onerror=alert(1)>', split: 'development', label: 'issue', known_issues: 1, snapshot_hash: result.snapshot_hash, baseline: result, candidate: result, changed_fields: [] }], warnings: ['Draft labels and pending judgments.'] };
}
