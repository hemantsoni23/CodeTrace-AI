import type { EvaluationJob } from '../api';

export const evaluation: EvaluationJob = {
  "id": "6afd1b30-d98a-4fd6-8a03-793d0ea10688",
  "kind": "evaluation",
  "status": "completed",
  "stage": null,
  "dataset_sha256": "f854fde8d42d3674bb19ef6e9232f24d3db6848e71e1d5800726b6b78de802ca",
  "dataset": {
    "format_version": 1,
    "id": "python-review-v1",
    "version": 1,
    "title": "Synthetic Python review changes",
    "license": "MIT",
    "labelled_by": "CodeTrace implementation: AI-assisted initial labels, not independently reviewed",
    "label_status": "draft",
    "independently_reviewed": false,
    "limitations": [
      "24 synthetic cases, with 16 development and 8 designated held-out cases. Source is authorised project fixture data.",
      "Initial labels and explanations were drafted during implementation. They have not been independently reviewed and do not represent user feedback or production accuracy.",
      "The held-out split is public and implementation-authored, not a blinded external benchmark. Keep it separate when tuning on development cases.",
      "Known issue kinds extend beyond PY001. Unsupported kinds have no automatic rule matcher and remain misses in deterministic runs.",
      "Contextual clean and ambiguous examples require human judgment. Exact rule/anchor scores are proxies, not proof of useful or correct suggestions.",
      "Git indexes and worktrees are synthetic, without commits. History rewriting, committed renames and staged-review coverage are separate future checks."
    ],
    "sha256": "f854fde8d42d3674bb19ef6e9232f24d3db6848e71e1d5800726b6b78de802ca",
    "case_count": 1,
    "splits": {
      "development": 1,
      "held_out": 0
    },
    "labels": {
      "issue": 1,
      "clean": 0,
      "ambiguous": 0
    },
    "known_issues": 1,
    "cases": [
      {
        "id": "new-bare-handler",
        "split": "development",
        "title": "New bare handler hides a required operation failure",
        "label": "issue",
        "rationale": "The changed operation must surface unexpected failures; silently passing violates the fixture contract.",
        "tags": [
          "exception",
          "positive"
        ],
        "issues": [
          {
            "id": "issue-1",
            "kind": "bare_except_pass",
            "path": "sample.py",
            "line_start": 3,
            "line_end": 4,
            "rule_id": "PY001",
            "rule_version": 1,
            "explanation": "The newly introduced bare pass-only handler suppresses the required operation failure."
          }
        ],
        "limits": {
          "max_files": 20,
          "max_file_bytes": 524288,
          "max_context_bytes": 204800
        },
        "paths": [
          "sample.py"
        ]
      }
    ]
  },
  "options": {
    "dataset_id": "python-review-v1",
    "split": "development",
    "provider": "local_model",
    "local_model": {
      "runtime_url": "http://127.0.0.1:11434",
      "local_only": true,
      "model": "fixture-code:1",
      "timeout_seconds": 90,
      "max_context_bytes": 8192
    },
    "context": {
      "mode": "diff_only",
      "max_related_files": 3
    },
    "timeout_seconds": 60,
    "expected_sha256": null
  },
  "backend_version": "0.16.0",
  "matching_policy": "exact_rule_anchor_v1",
  "processed_cases": 1,
  "total_cases": 1,
  "cancel_requested": false,
  "retry_of": null,
  "created_at": "2026-12-13T15:04:03.173867Z",
  "started_at": "2026-12-13T15:04:03.126872Z",
  "finished_at": "2026-12-13T15:04:03.170020Z",
  "error_code": null,
  "error_message": null,
  "result": {
    "format_version": 1,
    "id": "6afd1b30-d98a-4fd6-8a03-793d0ea10688",
    "status": "completed",
    "started_at": "2026-12-13T15:04:03.126872Z",
    "finished_at": "2026-12-13T15:04:03.170020Z",
    "duration_ms": 43.069,
    "dataset": {
      "format_version": 1,
      "id": "python-review-v1",
      "version": 1,
      "title": "Synthetic Python review changes",
      "license": "MIT",
      "labelled_by": "CodeTrace implementation: AI-assisted initial labels, not independently reviewed",
      "label_status": "draft",
      "independently_reviewed": false,
      "limitations": [
        "24 synthetic cases, with 16 development and 8 designated held-out cases. Source is authorised project fixture data.",
        "Initial labels and explanations were drafted during implementation. They have not been independently reviewed and do not represent user feedback or production accuracy.",
        "The held-out split is public and implementation-authored, not a blinded external benchmark. Keep it separate when tuning on development cases.",
        "Known issue kinds extend beyond PY001. Unsupported kinds have no automatic rule matcher and remain misses in deterministic runs.",
        "Contextual clean and ambiguous examples require human judgment. Exact rule/anchor scores are proxies, not proof of useful or correct suggestions.",
        "Git indexes and worktrees are synthetic, without commits. History rewriting, committed renames and staged-review coverage are separate future checks."
      ],
      "sha256": "f854fde8d42d3674bb19ef6e9232f24d3db6848e71e1d5800726b6b78de802ca",
      "case_count": 1,
      "splits": {
        "development": 1,
        "held_out": 0
      },
      "labels": {
        "issue": 1,
        "clean": 0,
        "ambiguous": 0
      },
      "known_issues": 1
    },
    "split": "development",
    "configuration": {
      "provider": "local_model",
      "rules": {
        "LLM001": 1
      },
      "context_mode": "diff_only",
      "local_model": {
        "runtime_url": "http://127.0.0.1:11434",
        "local_only": true,
        "model": "fixture-code:1",
        "timeout_seconds": 90,
        "max_context_bytes": 8192
      },
      "context": {
        "mode": "diff_only",
        "max_related_files": 3
      },
      "scope": "unstaged",
      "timeout_seconds": 60
    },
    "environment": {
      "backend_version": "0.16.0",
      "engine_version": "0.1.0",
      "python": "3.13.7",
      "git": "git version 2.50.1",
      "system": "Darwin",
      "machine": "arm64"
    },
    "matching_policy": "exact_rule_anchor_v1",
    "metric_basis": "Model quality is unscored until explicit human judgments.",
    "limitations": [
      "Development is the default split. The designated held-out split is public, implementation-authored and not an independent blind benchmark.",
      "Duplicates beyond one exact issue match are false positives; partial ranges receive no credit. Ambiguous labels are unscored.",
      "Known issues remain in recall denominators when skipped, failed, cancelled or not run. Inspect completion and coverage with scores.",
      "Only PY001 runs. Other issue kinds remain misses. No model/context-mode comparison is implemented by this offline runner.",
      "Synthetic Git indexes are created without commits. This is not a committed-history or staged-review benchmark.",
      "Durations include fixture preparation, Git collection, analysis and cleanup; UUIDs, timestamps and timings vary between runs.",
      "Reports omit raw source/diffs and prompts; model suggestion text can quote source. Absolute workspace paths and credentials are omitted. Provenance is not evaluated."
    ],
    "metrics": {
      "cases": 1,
      "completed_cases": 1,
      "failed_cases": 0,
      "not_run_cases": 0,
      "cancelled_cases": 0,
      "scored_cases": 0,
      "ambiguous_cases": 0,
      "clean_cases": 0,
      "known_issues": 1,
      "true_positives": null,
      "false_positives": null,
      "false_negatives": null,
      "precision": null,
      "recall": null,
      "false_positives_per_clean_change": null,
      "findings": 1,
      "unscored_findings": 1,
      "location_validity": 1.0,
      "failure_rate": 0.0,
      "completion_rate": 1.0,
      "skipped_files": 0,
      "no_checks_cases": 0,
      "mean_duration_ms": 43.026,
      "p95_duration_ms": 43.026
    },
    "provenance": {
      "status": "not_evaluated",
      "coverage": null,
      "accuracy": null,
      "unknown_rate": null,
      "ambiguity_rate": null
    },
    "cases": [
      {
        "id": "new-bare-handler",
        "split": "development",
        "label": "issue",
        "status": "completed",
        "error_code": null,
        "duration_ms": 43.026,
        "snapshot_hash": "8bfd5c53abc47af0a5269f69336aead9cc307723e82027de79cec88157fba035",
        "limits": {
          "max_files": 20,
          "max_file_bytes": 524288,
          "max_context_bytes": 204800
        },
        "checks_run": 1,
        "skipped": [],
        "limitations": [
          "PY001 only checks newly introduced bare except handlers with a pass-only body; it does not prove a runtime bug or code safety.",
          "Existing matching handlers are counted within enclosing named scopes. This is a conservative heuristic: moves, renames, or replacements can be missed or misclassified."
        ],
        "files": [
          {
            "path": "sample.py",
            "status": "M",
            "old_path": null,
            "added_lines": [
              1,
              2,
              3,
              4
            ],
            "skip_reason": null
          }
        ],
        "findings": [
          {
            "id": "d09d8699-f182-43bb-8333-e3f8410da7e5",
            "fingerprint": "3e0ccbe5711f61dab72354745c0e90507f704337db666d541f7b77e79d229b3c",
            "rule_id": "LLM001",
            "rule_version": 1,
            "category": "correctness",
            "severity": "warning",
            "title": "<img src=x onerror=alert(1)>",
            "description": "This changed handler catches all exceptions and only passes. Unexpected failures may be hidden; this is a review warning, not proof of a runtime bug.",
            "path": "sample.py",
            "side": "after",
            "line_start": 3,
            "line_end": 4,
            "snapshot_hash": "8bfd5c53abc47af0a5269f69336aead9cc307723e82027de79cec88157fba035",
            "location_status": "validated",
            "evidence": "AST pattern: bare except handler with a single pass statement on changed after-side lines. Source text is not retained.",
            "suggested_action": "Catch specific expected exceptions and handle or re-raise them; document any intentional suppression.",
            "source_attribution": "unknown"
          }
        ],
        "score": {
          "policy": "exact_rule_anchor_v1",
          "scored": false,
          "true_positives": null,
          "false_positives": null,
          "false_negatives": null,
          "known_issues": 1,
          "matched": [],
          "unmatched_finding_ids": [],
          "missed_issue_ids": [],
          "partial_finding_ids": [],
          "invalid_location_ids": [],
          "unscored_findings": 1,
          "valid_locations": 1,
          "finding_count": 1
        },
        "reviewer": null
      }
    ]
  },
  "judgments": [],
  "judgment_summary": {
    "policy": "human_issue_assignment_v1",
    "eligible_cases": 1,
    "judged_cases": 0,
    "pending_cases": 1,
    "uncertain_findings": 0,
    "complete": false,
    "known_issues": 1,
    "true_positives": null,
    "false_positives": null,
    "false_negatives": null,
    "precision": null,
    "recall": null,
    "false_positives_per_clean_change": null
  }
};
