import copy
import threading
import unittest
from unittest.mock import patch

from codetrace_backend.errors import ServiceError
from codetrace_backend.review_rules import ReviewCancelled, analyze, validate_result

AFTER = "def load():\n    try:\n        return 1\n    except:\n        pass\n"


def snapshot(before="", after=AFTER, added=None):
    return {
        "snapshot_hash": "a" * 64,
        "limitations": [],
        "files": [
            {
                "path": "sample.py",
                "before": before,
                "after": after,
                "added_lines": added
                if added is not None
                else list(range(1, len(after.splitlines()) + 1)),
                "skip_reason": None,
            }
        ],
    }


def review(value):
    cancel = threading.Event()
    return validate_result(value, analyze(value, cancel), cancel)


class RuleTests(unittest.TestCase):
    def test_new_bare_pass_has_validated_after_evidence_and_unknown_attribution(self):
        result = review(snapshot())
        self.assertEqual(result["checks_run"], 1)
        finding = result["findings"][0]
        self.assertEqual(
            (finding["path"], finding["line_start"], finding["line_end"]), ("sample.py", 4, 5)
        )
        self.assertEqual(finding["rule_id"], "PY001")
        self.assertEqual(finding["source_attribution"], "unknown")
        self.assertEqual(finding["severity"], "warning")
        self.assertNotIn(AFTER, str(result))

    def test_typed_handler_handling_code_and_string_patterns_do_not_match(self):
        for source in (
            AFTER.replace("except:", "except ValueError:"),
            AFTER.replace("pass", "raise"),
            'pattern = "except: pass"\n# except: pass\n',
        ):
            with self.subTest(source=source):
                self.assertEqual(review(snapshot(after=source))["findings"], [])

    def test_preexisting_and_moved_handler_are_not_claimed_as_new(self):
        result = review(
            snapshot(before=AFTER, after=AFTER.replace("return 1", "return 2"), added=[3])
        )
        self.assertEqual(result["findings"], [])
        result = review(snapshot(before=AFTER, after="new_value = 1\n" + AFTER))
        self.assertEqual(result["findings"], [])

    def test_added_handler_alongside_unchanged_handler_is_detected(self):
        before = AFTER
        extra = "    try:\n        return 2\n    except:\n        pass\n"
        result = review(snapshot(before=before, after=before + extra, added=[6, 7, 8, 9]))
        self.assertEqual(len(result["findings"]), 1)
        self.assertEqual(result["findings"][0]["line_start"], 8)

    def test_invalid_before_after_and_deleted_only_report_skips_without_success_claim(self):
        for value in (
            snapshot(after="def broken(:\n"),
            snapshot(before="def broken(:\n"),
            snapshot(added=[]),
        ):
            result = review(value)
            self.assertEqual(result["checks_run"], 0)
            self.assertEqual(result["summary"], "No checks ran for this snapshot.")
            self.assertTrue(result["skipped"])
            self.assertEqual(result["findings"], [])

    def test_no_findings_message_is_limited_to_the_checks_that_ran(self):
        self.assertEqual(
            review(snapshot(after="value = 1\n"))["summary"],
            "No findings from the checks that ran.",
        )

    def test_analysis_never_executes_source_and_can_cancel(self):
        result = review(snapshot(after="raise RuntimeError('must not execute')\n" + AFTER))
        self.assertEqual(len(result["findings"]), 1)
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(ReviewCancelled):
            analyze(snapshot(), cancel)

    def test_location_validation_rejects_fabricated_paths_ranges_and_ast_patterns(self):
        for replacement in (
            {"path": "../outside.py"},
            {"line_start": 0},
            {"line_end": 999},
            {"line_start": 2, "line_end": 3},
        ):
            value = snapshot()
            raw = analyze(value, threading.Event())
            raw["candidates"][0].update(replacement)
            with self.subTest(replacement=replacement), self.assertRaises(ServiceError):
                validate_result(value, raw, threading.Event())

    def test_duplicate_findings_are_removed_and_identity_is_stable(self):
        value = snapshot()
        raw = analyze(value, threading.Event())
        raw["candidates"].append(copy.deepcopy(raw["candidates"][0]))
        result = validate_result(value, raw, threading.Event())
        self.assertEqual(len(result["findings"]), 1)
        self.assertEqual(
            result["findings"][0]["fingerprint"], review(value)["findings"][0]["fingerprint"]
        )

    def test_ast_and_finding_caps_have_explicit_limitations(self):
        with patch("codetrace_backend.review_rules.MAX_AST_NODES", 1):
            result = review(snapshot())
            self.assertEqual(result["checks_run"], 0)
        value = snapshot()
        value["files"].append({**value["files"][0], "path": "second.py"})
        with patch("codetrace_backend.review_rules.MAX_FINDINGS", 1):
            result = review(value)
        self.assertEqual(len(result["findings"]), 1)
        self.assertTrue(any("cap" in item["reason"] for item in result["skipped"]))
