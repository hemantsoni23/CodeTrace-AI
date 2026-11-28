import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from codetrace.models import Change, Snapshot
from fastapi.testclient import TestClient
from repo_fixtures import git, make_repository

from codetrace_backend.app import create_app
from codetrace_backend.config import Settings

TOKEN = "a" * 43
BASE = "/api/v1/repositories"


class RepositoryApiTests(unittest.TestCase):
    def setUp(self):
        temporary = self.enterContext(tempfile.TemporaryDirectory(prefix="codetrace repos "))
        self.root = Path(temporary)
        self.repository = make_repository(self.root / "repo with spaces")
        self.settings = Settings(self.root / "private state")
        self.client = self.enterContext(
            TestClient(create_app(self.settings, TOKEN), base_url=self.settings.origin)
        )
        self.client.headers["Authorization"] = f"Bearer {TOKEN}"

    def register(self, root=None, **kwargs):
        response = self.client.post(
            BASE, json={"root": str(root or self.repository), "trusted": True, **kwargs}
        )
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_explicit_trust_is_required_and_non_roots_are_rejected(self):
        for trust in (False, 1, "true", None):
            response = self.client.post(BASE, json={"root": str(self.repository), "trusted": trust})
            self.assertEqual(response.status_code, 422)
        for root in ("relative/path", str(self.root / ".." / "outside"), str(self.root)):
            response = self.client.post(BASE, json={"root": root, "trusted": True})
            self.assertEqual(response.status_code, 400, response.text)
        subfolder = self.repository / "subfolder"
        subfolder.mkdir()
        response = self.client.post(BASE, json={"root": str(subfolder), "trusted": True})
        self.assertEqual(response.json()["error"]["code"], "SELECT_REPOSITORY_ROOT")
        self.assertEqual(self.client.get(BASE).json()["total"], 0)

    def test_canonical_registration_metadata_and_duplicate_alias(self):
        registered = self.register(name="Demo")
        self.assertEqual(registered["root"], str(self.repository.resolve()))
        self.assertEqual(registered["name"], "Demo")
        self.assertTrue(registered["is_active"])
        self.assertIsNone(registered["head"])
        self.assertNotIn("git_dir", registered)
        duplicate = self.client.post(
            BASE, json={"root": str(self.repository) + "/.", "trusted": True}
        )
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(duplicate.json()["error"]["code"], "REPOSITORY_ALREADY_REGISTERED")

    def test_root_and_git_symlinks_are_not_registered(self):
        alias = self.root / "alias"
        alias.symlink_to(self.repository, target_is_directory=True)
        self.assertEqual(
            self.client.post(BASE, json={"root": str(alias), "trusted": True}).json()["error"][
                "code"
            ],
            "UNSAFE_ROOT",
        )
        original = self.repository / ".git"
        moved = self.root / "metadata"
        original.rename(moved)
        original.symlink_to(moved, target_is_directory=True)
        self.assertEqual(
            self.client.post(BASE, json={"root": str(self.repository), "trusted": True}).json()[
                "error"
            ]["code"],
            "UNSAFE_ROOT",
        )

    def test_multiple_repositories_selection_pagination_and_restart_persist(self):
        first = self.register()
        second = self.register(make_repository(self.root / "second"))
        self.assertEqual(self.client.get(BASE + "/active").json()["repository"]["id"], first["id"])
        page = self.client.get(BASE, params={"limit": 1, "offset": 1}).json()
        self.assertEqual(page["total"], 2)
        self.assertEqual([row["id"] for row in page["items"]], [second["id"]])
        selected = self.client.put(BASE + "/active", json={"repository_id": second["id"]})
        self.assertTrue(selected.json()["repository"]["is_active"])
        with TestClient(
            create_app(self.settings, TOKEN), base_url=self.settings.origin
        ) as restarted:
            restarted.headers["Authorization"] = f"Bearer {TOKEN}"
            self.assertEqual(
                restarted.get(BASE + "/active").json()["repository"]["id"], second["id"]
            )
            self.assertEqual(restarted.get(BASE).json()["total"], 2)
        self.assertEqual(
            self.client.put(BASE + "/active", json={"repository_id": None}).json(),
            {"repository": None},
        )

    def test_delete_only_removes_registration_and_clears_active_foreign_key(self):
        registered = self.register()
        before = (self.repository / "sample.py").read_bytes()
        index = git(self.repository, "show", ":sample.py")
        response = self.client.delete(BASE + "/" + registered["id"])
        self.assertEqual(response.status_code, 204)
        self.assertEqual((self.repository / "sample.py").read_bytes(), before)
        self.assertEqual(git(self.repository, "show", ":sample.py"), index)
        self.assertTrue((self.repository / ".git").is_dir())
        self.assertEqual(self.client.get(BASE + "/active").json(), {"repository": None})
        self.assertEqual(self.client.get(BASE + "/" + registered["id"]).status_code, 404)
        self.assertEqual(self.client.delete(BASE + "/" + registered["id"]).status_code, 404)

    def test_staged_and_unstaged_diffs_use_index_and_saved_file_and_metadata_omits_source(self):
        identifier = self.register()["id"]
        metadata = self.client.get(f"{BASE}/{identifier}/changes").json()
        self.assertEqual(metadata["files"][0]["additions"], 1)
        self.assertNotIn("before", metadata["files"][0])
        self.assertNotIn("after", metadata["files"][0])
        self.assertNotIn("diff", metadata["files"][0])
        unstaged = self.client.get(
            f"{BASE}/{identifier}/diff",
            params={"scope": "unstaged", "snapshot_hash": metadata["snapshot_hash"]},
        ).json()
        staged = self.client.get(f"{BASE}/{identifier}/diff", params={"scope": "staged"}).json()
        self.assertEqual(unstaged["files"][0]["before"], "value = 1\n")
        self.assertEqual(unstaged["files"][0]["after"], "value = 2\n")
        self.assertEqual(staged["files"][0]["before"], "")
        self.assertEqual(staged["files"][0]["after"], "value = 1\n")
        self.assertEqual(metadata["snapshot_hash"], unstaged["snapshot_hash"])
        self.assertIn(
            "no-store", self.client.get(f"{BASE}/{identifier}/diff").headers["cache-control"]
        )

    def test_untracked_requires_explicit_non_ignored_selection_and_rejects_traversal(self):
        identifier = self.register()["id"]
        (self.repository / "new file.py").write_text("new_value = 3\n")
        (self.repository / ".gitignore").write_text("ignored.py\n")
        (self.repository / "ignored.py").write_text("private = 1\n")
        metadata = self.client.get(f"{BASE}/{identifier}/changes").json()
        self.assertIn("new file.py", metadata["untracked"])
        self.assertNotIn("ignored.py", metadata["untracked"])
        self.assertNotIn("new file.py", [value["path"] for value in metadata["files"]])
        response = self.client.get(
            f"{BASE}/{identifier}/diff", params={"scope": "untracked", "path": "new file.py"}
        )
        self.assertEqual(response.json()["files"][0]["after"], "new_value = 3\n")
        for path in ("../outside.py", "/tmp/outside.py", ".git/config", "ignored.py"):
            response = self.client.get(
                f"{BASE}/{identifier}/diff", params={"scope": "untracked", "path": path}
            )
            self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(
            self.client.get(f"{BASE}/{identifier}/diff", params={"scope": "untracked"}).status_code,
            400,
        )
        self.assertEqual(
            self.client.get(f"{BASE}/{identifier}/diff", params={"path": "sample.py"}).status_code,
            400,
        )

    def test_symlink_content_is_skipped_and_source_never_stored_in_database(self):
        identifier = self.register()["id"]
        outside = self.root / "outside.py"
        outside.write_text("DO_NOT_INCLUDE_EXTERNAL_CONTENT = True\n")
        (self.repository / "sample.py").unlink()
        (self.repository / "sample.py").symlink_to(outside)
        response = self.client.get(f"{BASE}/{identifier}/diff")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["files"][0]["skip_reason"])
        self.assertNotIn("DO_NOT_INCLUDE_EXTERNAL_CONTENT", response.text)
        self.assertNotIn(b"value = 2", self.settings.database_file.read_bytes())

    def test_repository_replacement_and_missing_root_revoke_inspection_without_deleting_metadata(
        self,
    ):
        identifier = self.register()["id"]
        self.repository.rename(self.root / "old repo")
        make_repository(self.repository)
        response = self.client.get(f"{BASE}/{identifier}/changes")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "REPOSITORY_IDENTITY_CHANGED")
        self.assertEqual(self.client.get(BASE).json()["total"], 1)
        self.repository.rename(self.root / "replacement")
        self.assertEqual(
            self.client.get(f"{BASE}/{identifier}").json()["error"]["code"],
            "REPOSITORY_UNAVAILABLE",
        )
        self.assertEqual(self.client.delete(f"{BASE}/{identifier}").status_code, 204)

    def test_stale_fingerprint_returns_conflict(self):
        identifier = self.register()["id"]
        original = self.client.get(f"{BASE}/{identifier}/changes").json()["snapshot_hash"]
        (self.repository / "sample.py").write_text("value = 99\n")
        response = self.client.get(f"{BASE}/{identifier}/diff", params={"snapshot_hash": original})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "SNAPSHOT_CHANGED")

    def test_configurable_limits_exclusions_and_skips_are_visible(self):
        for name in ("extra.py", "custom.py", "data.txt"):
            (self.repository / name).write_text("old = 1\n")
            git(self.repository, "add", name)
            (self.repository / name).write_text("new = 2\n")
        identifier = self.register(exclusions=["custom.py"], limits={"max_files": 1})["id"]
        response = self.client.get(f"{BASE}/{identifier}/changes").json()
        reasons = {value["path"]: value["skip_reason"] for value in response["files"]}
        self.assertIn("Excluded", reasons["custom.py"])
        self.assertIn("Only Python", reasons["data.txt"])
        self.assertTrue(any(reason and "1 Python files" in reason for reason in reasons.values()))
        self.assertTrue(response["limitations"])
        self.assertEqual(response["limits"]["max_files"], 1)

    def test_unusual_filenames_and_deleted_old_coordinates_are_preserved(self):
        for name in ("has\nnewline.py", "naïve.py", "-option.py"):
            (self.repository / name).write_text("value = 1")
            git(self.repository, "add", "--", name)
            (self.repository / name).write_text("value = 2")
        (self.repository / "sample.py").unlink()
        identifier = self.register()["id"]
        response = self.client.get(f"{BASE}/{identifier}/diff")
        self.assertEqual(response.status_code, 200)
        deleted = next(value for value in response.json()["files"] if value["path"] == "sample.py")
        self.assertEqual(deleted["removed_lines"], [1])
        self.assertEqual(deleted["added_lines"], [])
        self.assertEqual(deleted["after"], "")

    def test_invalid_utf8_filename_is_a_visible_skip(self):
        identifier = self.register()["id"]
        snapshot = Snapshot("unstaged", None, [Change("invalid-\udcff.py", "M")], "a" * 64, [])
        with patch("codetrace.repository.Repository.collect", return_value=snapshot):
            response = self.client.get(f"{BASE}/{identifier}/diff")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            any(
                value["skip_reason"] == "Non-UTF-8 filenames are unsupported."
                for value in response.json()["files"]
            )
        )

    def test_validation_and_all_routes_require_authentication(self):
        identifier = self.register()["id"]
        self.assertEqual(self.client.get(BASE, params={"limit": 101}).status_code, 422)
        self.assertEqual(
            self.client.get(f"{BASE}/{identifier}/changes", params={"scope": "both"}).status_code,
            422,
        )
        self.assertEqual(self.client.get(f"{BASE}/{uuid4()}/changes").status_code, 404)
        self.client.headers.pop("Authorization")
        for path in (
            BASE,
            BASE + "/active",
            f"{BASE}/{identifier}",
            f"{BASE}/{identifier}/changes",
            f"{BASE}/{identifier}/diff",
        ):
            self.assertEqual(self.client.get(path).status_code, 401)

    def test_cookie_repository_mutations_require_csrf(self):
        self.client.headers.pop("Authorization")
        origin = {"Origin": self.settings.origin}
        session = self.client.post("/api/v1/session", json={"token": TOKEN}, headers=origin).json()
        body = {"root": str(self.repository), "trusted": True}
        self.assertEqual(self.client.post(BASE, json=body, headers=origin).status_code, 403)
        response = self.client.post(
            BASE, json=body, headers={**origin, "X-CSRF-Token": session["csrf_token"]}
        )
        self.assertEqual(response.status_code, 201)
        identifier = response.json()["id"]
        self.assertEqual(
            self.client.delete(BASE + "/" + identifier, headers=origin).status_code, 403
        )

    def test_replaced_git_metadata_requires_new_registration(self):
        identifier = self.register()["id"]
        (self.repository / ".git").rename(self.root / "old git metadata")
        git(self.repository, "init", "-q")
        response = self.client.get(f"{BASE}/{identifier}/diff")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "REPOSITORY_IDENTITY_CHANGED")

    def test_unregistered_id_does_not_run_git_and_responses_are_size_bounded(self):
        with patch("codetrace_backend.repositories.Repository") as repository:
            response = self.client.get(f"{BASE}/{uuid4()}/diff")
            self.assertEqual(response.status_code, 404)
            repository.assert_not_called()
        identifier = self.register()["id"]
        with patch("codetrace_backend.repositories.MAX_RESPONSE_BYTES", 16):
            response = self.client.get(f"{BASE}/{identifier}/diff")
        self.assertEqual(response.status_code, 413)
        self.assertEqual(response.json()["error"]["code"], "RESPONSE_TOO_LARGE")

    def test_per_repository_byte_limits_are_enforced_and_invalid_limits_rejected(self):
        response = self.client.post(
            BASE, json={"root": str(self.repository), "trusted": True, "limits": {"max_files": 0}}
        )
        self.assertEqual(response.status_code, 422)
        (self.repository / "sample.py").write_text("#" * 1800)
        for limits, reason in (
            ({"max_file_bytes": 1024}, "File exceeds 1 KiB"),
            ({"max_context_bytes": 1024}, "context exceeds 1 KiB"),
        ):
            identifier = self.register(limits=limits)["id"]
            response = self.client.get(f"{BASE}/{identifier}/diff")
            self.assertIn(reason, response.json()["files"][0]["skip_reason"])
            self.assertEqual(response.json()["files"][0]["after"], "")
            self.client.delete(f"{BASE}/{identifier}")
