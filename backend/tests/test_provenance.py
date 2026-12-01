import json
import sqlite3
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

import test_reviews
from repo_fixtures import git

from codetrace_backend.errors import ServiceError
from codetrace_backend.provenance.mapping import FixtureAdapter, content_hash, resolve_ranges
from codetrace_backend.provenance.schemas import RecordedEvent
from codetrace_backend.provenance.store import ProvenanceStore
from codetrace_backend.storage import APPLICATION_ID, MIGRATIONS, Database


class MappingTests(unittest.TestCase):
    def event(self, before="value = 1\n", after="value = 2\n", **changes):
        return RecordedEvent.model_validate(
            dict(
                event_id=str(uuid4()),
                workspace_id=str(uuid4()),
                adapter="fixture",
                adapter_version="1",
                observed_at="2026-12-01T00:00:00Z",
                relative_path="sample.py",
                event_kind="replace",
                before_hash=content_hash(before),
                after_hash=content_hash(after),
                range_old={"start": 1, "end": 1},
                range_new={"start": 1, "end": 1},
                **changes,
            )
        )

    def map(self, event, before="value = 1\n", after="value = 2\n", **kwargs):
        return FixtureAdapter().normalise_event(
            event,
            scope=kwargs.get("scope", "unstaged"),
            snapshot_hash="a" * 64,
            before=before,
            after=after,
        )

    def test_exact_transition_and_ranges_match_without_inventing_agent_or_model(self):
        event = self.event()
        result = self.map(event)
        self.assertEqual(result.mapping_status, "exact_hunk")
        self.assertEqual(result.origin, "fixture")
        self.assertIsNone(result.event.agent_name)
        self.assertIsNone(result.event.model_name)
        event.agent_name = "Codex"
        self.assertIsNone(self.map(event).event.model_name)
        self.assertFalse(FixtureAdapter().supported())

    def test_missing_hashes_wrong_ranges_staged_rename_moves_undo_and_later_edits_remain_unknown(
        self,
    ):
        event = self.event()
        for field in ("before_hash", "after_hash"):
            missing = event.model_copy(update={field: None})
            self.assertEqual(self.map(missing).mapping_status, "unmapped")
        self.assertEqual(
            self.map(event, after="header = 0\nvalue = 2\n").mapping_status, "unmapped"
        )
        self.assertEqual(self.map(event, after="value = 1\n").mapping_status, "unmapped")
        self.assertEqual(self.map(event, scope="staged").mapping_status, "unmapped")
        self.assertEqual(
            self.map(event.model_copy(update={"event_kind": "rename"})).mapping_status, "unmapped"
        )
        wrong = event.model_copy(
            update={"range_new": event.range_new.model_copy(update={"start": 2, "end": 2})}
        )
        self.assertEqual(self.map(wrong).mapping_status, "ambiguous")
        no_change = self.event(after="value = 1\n")
        self.assertEqual(self.map(no_change, after="value = 1\n").mapping_status, "ambiguous")

    def test_file_only_insert_delete_bounds_and_schema_reject_raw_source(self):
        event = self.event().model_copy(update={"range_old": None, "range_new": None})
        self.assertEqual(self.map(event).mapping_status, "exact_file")
        for kind, before, after, old, new in (
            ("insert", "", "x = 1\n", None, {"start": 1, "end": 1}),
            ("delete", "x = 1\n", "", {"start": 1, "end": 1}, None),
        ):
            raw = self.event(before=before, after=after).model_dump(mode="json")
            raw.update(event_kind=kind, range_old=old, range_new=new)
            self.assertEqual(
                self.map(RecordedEvent.model_validate(raw), before, after).mapping_status,
                "exact_hunk",
            )
        long = "x = 1\n" * 1001
        self.assertEqual(self.map(self.event(before=long), before=long).mapping_status, "unmapped")
        raw = self.event().model_dump(mode="json")
        for field, value in (
            ("prompt", "source"),
            ("session_id", "unhashed"),
            ("relative_path", "../outside.py"),
            ("observed_at", "2026-12-01T00:00:00"),
            ("session_id_hash", "raw-session"),
        ):
            bad = {**raw, field: value}
            with self.assertRaises(ValueError):
                FixtureAdapter().validate_event(bad)

    def test_overlaps_partial_and_mixed_user_reports_do_not_become_recorded_ai(self):
        human = dict(id=str(uuid4()), label="user_labelled_human", range={"start": 2, "end": 3})
        ai = dict(id=str(uuid4()), label="user_labelled_ai", range={"start": 3, "end": 4})
        ranges, attribution, status, _ = resolve_ranges([2, 3, 4], [human, ai])
        self.assertEqual(attribution, "unknown")
        self.assertEqual(status, "conflicting")
        self.assertEqual(
            [item["source_attribution"] for item in ranges],
            ["user_labelled_human", "unknown", "user_labelled_ai"],
        )
        self.assertEqual(resolve_ranges([2, 3, 4], [human])[2], "partial")
        ai["range"] = {"start": 4, "end": 4}
        self.assertEqual(resolve_ranges([2, 3, 4], [human, ai])[2], "mixed_labels")
        self.assertEqual(resolve_ranges(list(range(1, 404, 2)), [])[1:3], ("unknown", "unknown"))


class ProvenanceApiTests(unittest.TestCase):
    setUp = test_reviews.ReviewApiTests.setUp

    @property
    def endpoint(self):
        return f"/api/v1/repositories/{self.repository['id']}/provenance"

    def report(self, **query):
        response = self.client.get(self.endpoint, params=query)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def label(self, report=None, **kwargs):
        report = report or self.report()
        payload = dict(
            repository_id=self.repository["id"],
            scope=report["scope"],
            paths=report["paths"],
            snapshot_hash=report["snapshot_hash"],
            path="sample.py",
            label="user_labelled_ai",
        )
        payload.update(kwargs)
        response = self.client.post("/api/v1/provenance/labels", json=payload)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_unknown_default_file_label_dedup_self_report_and_independent_review_result(self):
        report = self.report()
        self.assertEqual(report["files"][0]["source_attribution"], "unknown")
        self.assertEqual(report["adapter_state"], "unavailable")
        label = self.label(report)
        self.assertEqual(self.label(report)["id"], label["id"])
        file = self.report()["files"][0]
        self.assertEqual(file["source_attribution"], "user_labelled_ai")
        self.assertEqual(file["labels"][0]["source"], "user_action")
        self.assertNotIn("model_name", file["labels"][0])
        job = self.client.post(
            "/api/v1/reviews", json={"repository_id": self.repository["id"]}
        ).json()
        self.client.portal.call(self.worker.process_one)
        result = self.client.get("/api/v1/jobs/" + job["id"]).json()["result"]
        self.assertEqual(result["findings"][0]["source_attribution"], "unknown")
        self.assertEqual(self.client.get(self.endpoint + "/labels").json()["total"], 1)

    def test_range_conflict_delete_returns_unknown_and_history_is_separate(self):
        report = self.report()
        label = self.label(report, range={"start": 4, "end": 5})
        self.assertEqual(self.report()["files"][0]["status"], "partial")
        human = self.label(report, label="user_labelled_human", range={"start": 5, "end": 5})
        self.assertEqual(self.report()["files"][0]["status"], "conflicting")
        self.assertEqual(
            self.client.delete("/api/v1/provenance/labels/" + human["id"]).status_code, 200
        )
        self.assertEqual(self.report()["files"][0]["status"], "partial")
        self.client.delete("/api/v1/jobs")
        self.client.delete(self.endpoint.removesuffix("/provenance") + "/index")
        self.assertEqual(
            self.client.get(self.endpoint + "/labels").json()["items"][0]["id"], label["id"]
        )
        self.client.delete("/api/v1/provenance/labels/" + label["id"])
        self.assertEqual(self.report()["files"][0]["source_attribution"], "unknown")
        self.assertEqual(
            self.client.delete("/api/v1/provenance/labels/" + label["id"]).status_code, 404
        )

    def test_stale_scope_and_changed_file_are_not_silently_relabelled_and_undo_is_content_bound(
        self,
    ):
        report = self.report()
        label = self.label(report)
        original = (self.repo / "sample.py").read_text()
        (self.repo / "sample.py").write_text(original + "# changed\n")
        self.assertEqual(self.report()["files"][0]["source_attribution"], "unknown")
        self.assertEqual(
            self.client.get(
                self.endpoint, params={"snapshot_hash": report["snapshot_hash"]}
            ).status_code,
            409,
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/provenance/labels",
                json={
                    key: label[key]
                    for key in (
                        "repository_id",
                        "scope",
                        "paths",
                        "snapshot_hash",
                        "path",
                        "label",
                        "range",
                    )
                },
            ).status_code,
            409,
        )
        self.assertEqual(self.client.get(self.endpoint + "/labels").json()["total"], 1)
        (self.repo / "sample.py").write_text(original)
        self.assertEqual(self.report()["files"][0]["labels"][0]["id"], label["id"])
        self.assertEqual(self.report(scope="staged")["files"][0]["source_attribution"], "unknown")

    def test_invalid_ranges_paths_skips_extra_authorship_fields_and_deleted_only_are_refused(self):
        report = self.report()
        base = dict(
            repository_id=self.repository["id"],
            snapshot_hash=report["snapshot_hash"],
            path="sample.py",
            label="user_labelled_ai",
        )
        for extra in (
            {"path": "../outside.py"},
            {"range": {"start": True, "end": 5}},
            {"label": "recorded_ai"},
            {"model_name": "invented"},
            {"notes": "raw source"},
            {"range": {"start": 5, "end": 4}},
        ):
            self.assertEqual(
                self.client.post("/api/v1/provenance/labels", json={**base, **extra}).status_code,
                422,
            )
        for extra in (
            {"range": {"start": 99, "end": 99}},
            {"path": "missing.py"},
            {"range": {"start": 1, "end": 1001}},
        ):
            self.assertEqual(
                self.client.post("/api/v1/provenance/labels", json={**base, **extra}).status_code,
                400,
            )
        (self.repo / "sample.py").unlink()
        report = self.report()
        self.assertFalse(report["files"][0]["labelable"])
        self.assertEqual(report["files"][0]["source_attribution"], "unknown")

    def test_explicit_untracked_selection_snapshot_binding_and_private_metadata(self):
        (self.repo / "new.py").write_text("value = 9\n")
        report = self.report(scope="untracked", path="new.py")
        self.label(report, path="new.py")
        self.assertEqual(
            self.report(scope="untracked", path="new.py")["files"][0]["source_attribution"],
            "user_labelled_ai",
        )
        self.assertEqual(
            self.client.get(self.endpoint, params={"scope": "untracked"}).status_code, 400
        )
        raw = self.settings.database_file.read_bytes()
        self.assertNotIn(b"value = 9", raw)
        self.assertNotIn(test_reviews.SOURCE.encode(), raw)
        self.assertNotIn(test_reviews.TOKEN.encode(), raw)
        self.assertEqual(git(self.repo, "show", ":sample.py"), b"value = 1\n")

    def test_auth_csrf_capacity_pagination_and_repository_cascade(self):
        report = self.report()
        self.client.headers.clear()
        self.assertEqual(self.client.get(self.endpoint).status_code, 401)
        signed = self.client.post(
            "/api/v1/session",
            headers={"Origin": self.settings.origin},
            json={"token": test_reviews.TOKEN},
        )
        payload = dict(
            repository_id=self.repository["id"],
            snapshot_hash=report["snapshot_hash"],
            path="sample.py",
            label="user_labelled_ai",
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/provenance/labels", headers={"Origin": self.settings.origin}, json=payload
            ).status_code,
            403,
        )
        headers = {"Origin": self.settings.origin, "X-CSRF-Token": signed.json()["csrf_token"]}
        first = self.client.post("/api/v1/provenance/labels", headers=headers, json=payload).json()
        self.client.headers.update(headers)
        with patch("codetrace_backend.provenance.store.CAPACITY", 1):
            self.assertEqual(
                self.client.post(
                    "/api/v1/provenance/labels", json={**payload, "label": "user_labelled_human"}
                ).json()["error"]["code"],
                "PROVENANCE_LIMIT",
            )
        self.assertEqual(
            self.client.get(self.endpoint + "/labels", params={"limit": 1, "offset": 1}).json()[
                "items"
            ],
            [],
        )
        self.assertEqual(
            self.client.get(self.endpoint + "/labels", params={"snapshot_hash": "f" * 64}).json()[
                "total"
            ],
            0,
        )
        self.assertEqual(
            self.client.delete("/api/v1/repositories/" + self.repository["id"]).status_code, 204
        )
        self.assertTrue(self.repo.exists())
        self.assertEqual(
            self.client.delete("/api/v1/provenance/labels/" + first["id"]).status_code, 404
        )

    def test_fixture_events_round_trip_overlap_identity_and_no_real_adapter_ingestion(self):
        report = self.report()
        event = MappingTests().event(before="value = 1\n", after=test_reviews.SOURCE)
        event.workspace_id = UUID(self.repository["id"])
        event.range_old, event.range_new = None, None
        adapter = FixtureAdapter()
        evidence = adapter.normalise_event(
            event,
            scope="unstaged",
            snapshot_hash=report["snapshot_hash"],
            before="value = 1\n",
            after=test_reviews.SOURCE,
        )
        store = ProvenanceStore(self.app.state.review_worker.store.database)
        value = store.record_fixture(evidence)
        self.assertEqual(store.record_fixture(evidence), value)
        changed = evidence.model_copy(deep=True)
        changed.event.agent_name = "Another agent"
        with self.assertRaises(ServiceError):
            store.record_fixture(changed)
        changed.event.event_id = uuid4()
        store.record_fixture(changed)
        file = self.report()["files"][0]
        self.assertEqual(file["source_attribution"], "unknown")
        self.assertEqual(len(file["events"]), 2)
        self.assertTrue(all(item["origin"] == "fixture" for item in file["events"]))
        with self.assertRaises(ServiceError):
            store.record_fixture(evidence.model_copy(update={"origin": "adapter"}))
        self.assertEqual(self.client.post("/api/v1/provenance/events", json={}).status_code, 404)

    def test_schema6_upgrade_preserves_review_keys_context_index_and_backup(self):
        import tempfile
        from contextlib import closing

        from fastapi.testclient import TestClient

        from codetrace_backend.app import create_app
        from codetrace_backend.config import Settings

        with tempfile.TemporaryDirectory() as folder:
            settings = Settings(Path(folder) / "state")
            headers = {"Authorization": "Bearer " + "m" * 43}
            with patch("codetrace_backend.storage.MIGRATIONS", MIGRATIONS[:6]):
                app = create_app(settings, "m" * 43, start_review_worker=False)
                with TestClient(app, base_url=settings.origin, headers=headers) as client:
                    repo = client.post(
                        "/api/v1/repositories", json={"root": str(self.repo), "trusted": True}
                    ).json()
                    payload = {"repository_id": repo["id"]}
                    queued = client.post(
                        "/api/v1/reviews",
                        json=payload,
                        headers={"Idempotency-Key": "stage7a-migration-key"},
                    ).json()
                    client.portal.call(app.state.review_worker.process_one)
                    original = client.get("/api/v1/jobs/" + queued["id"]).json()
                    finding = original["result"]["findings"][0]["id"]
                    client.put(
                        f"/api/v1/jobs/{queued['id']}/findings/{finding}/feedback",
                        json={"rating": "useful"},
                    )
                    client.put(
                        "/api/v1/history/retention",
                        json={"max_age_days": None, "max_terminal_jobs": 25},
                    )
                    indexed = client.post(
                        f"/api/v1/repositories/{repo['id']}/index", json={}
                    ).json()
                    client.portal.call(app.state.review_worker.process_one)
                    generation = client.get(f"/api/v1/repositories/{repo['id']}/index").json()[
                        "result"
                    ]
            database = Database(settings.database_file)
            database.initialise()
            self.assertEqual(database.status()["schema_version"], 7)
            backups = list(database.path.parent.glob("*.v6.*.bak"))
            self.assertEqual(len(backups), 1)
            with closing(sqlite3.connect(backups[0])) as connection:
                self.assertEqual(
                    connection.execute("PRAGMA application_id").fetchone()[0], APPLICATION_ID
                )
                self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 6)
            app = create_app(settings, "m" * 43, start_review_worker=False)
            with TestClient(app, base_url=settings.origin, headers=headers) as client:
                self.assertEqual(client.get("/api/v1/jobs/" + queued["id"]).json(), original)
                replay = client.post(
                    "/api/v1/reviews",
                    json=payload,
                    headers={"Idempotency-Key": "stage7a-migration-key"},
                )
                self.assertEqual(replay.json()["id"], queued["id"])
                self.assertEqual(
                    client.get(f"/api/v1/jobs/{queued['id']}/feedback").json()["items"][0][
                        "rating"
                    ],
                    "useful",
                )
                self.assertEqual(
                    client.get("/api/v1/history/retention").json()["max_terminal_jobs"], 25
                )
                self.assertEqual(
                    client.get(f"/api/v1/repositories/{repo['id']}/index").json()["result"],
                    generation,
                )
                self.assertEqual(
                    client.get("/api/v1/index-jobs/" + indexed["id"]).json()["status"], "completed"
                )
                self.assertEqual(
                    client.get(f"/api/v1/repositories/{repo['id']}/provenance/labels").json()[
                        "total"
                    ],
                    0,
                )


class ProvenanceCliTests(unittest.TestCase):
    from test_cli import CliIntegrationTests

    setUp = CliIntegrationTests.setUp
    cli = CliIntegrationTests.cli
    start_server = CliIntegrationTests.start_server

    def test_cli_snapshot_label_range_stale_and_delete_confirmation(self):
        from repo_fixtures import make_repository

        self.start_server()
        repo = make_repository(self.root / "repo")
        (repo / "sample.py").write_text(test_reviews.SOURCE)
        registered = self.cli("repositories", extra=("register", str(repo), "--trust"))
        identifier = json.loads(registered.stdout)["id"]
        shown = self.cli("provenance", extra=("show", identifier))
        self.assertEqual(shown.returncode, 0, shown.stderr)
        snapshot = json.loads(shown.stdout)["snapshot_hash"]
        args = (
            "label",
            identifier,
            "sample.py",
            "--snapshot-hash",
            snapshot,
            "--label",
            "user_labelled_ai",
            "--line-start",
            "4",
            "--line-end",
            "5",
        )
        labelled = self.cli("provenance", extra=args)
        self.assertEqual(labelled.returncode, 0, labelled.stderr)
        label = json.loads(labelled.stdout)
        self.assertEqual(
            json.loads(self.cli("provenance", extra=("list", identifier)).stdout)["total"], 1
        )
        (repo / "sample.py").write_text("value = 2\n")
        stale = self.cli("provenance", extra=args)
        self.assertEqual(stale.returncode, 1)
        self.assertIn("SNAPSHOT_CHANGED", stale.stderr)
        refused = self.cli("provenance", extra=("delete", label["id"]))
        self.assertEqual(refused.returncode, 1)
        self.assertIn("CONFIRMATION_REQUIRED", refused.stderr)
        removed = self.cli("provenance", extra=("delete", label["id"], "--yes"))
        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.assertEqual(git(repo, "show", ":sample.py"), b"value = 1\n")
