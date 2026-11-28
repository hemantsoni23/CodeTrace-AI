import json
import stat
import tempfile
import unittest
from pathlib import Path

from codetrace_backend.config import Settings
from codetrace_backend.errors import ServiceError
from codetrace_backend.files import ensure_private_directory, load_or_create_token, read_token
from codetrace_backend.runtime import read_runtime, service_instance


class PrivateStateTests(unittest.TestCase):
    def setUp(self):
        temporary = self.enterContext(tempfile.TemporaryDirectory())
        self.settings = Settings(Path(temporary) / "state")

    def test_token_is_private_stable_and_never_in_discovery_or_repr(self):
        with service_instance(self.settings) as instance:
            self.assertEqual(len(instance.token), 43)
            self.assertNotIn(instance.token, repr(instance))
            self.assertEqual(stat.S_IMODE(self.settings.data_dir.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(self.settings.token_file.stat().st_mode), 0o600)
            instance.publish()
            self.assertNotIn(instance.token, self.settings.runtime_file.read_text())
            self.assertEqual(read_runtime(self.settings)["instance_id"], instance.instance_id)
            original = instance.token
        self.assertFalse(self.settings.runtime_file.exists())
        with service_instance(self.settings) as instance:
            self.assertEqual(instance.token, original)

    def test_duplicate_instance_is_rejected_and_stale_discovery_is_replaced(self):
        with service_instance(self.settings) as instance:
            instance.publish()
            with self.assertRaises(ServiceError) as caught:
                with service_instance(self.settings):
                    pass
            self.assertEqual(caught.exception.code, "SERVICE_ALREADY_RUNNING")
            self.assertTrue(self.settings.runtime_file.exists())
        with service_instance(self.settings) as instance:
            self.settings.runtime_file.write_text('{"old":true}')
            instance.publish()
            self.assertEqual(read_runtime(self.settings)["instance_id"], instance.instance_id)

    def test_loose_permissions_and_symlink_token_are_rejected_without_overwriting_target(self):
        ensure_private_directory(self.settings.data_dir)
        load_or_create_token(self.settings.token_file)
        self.settings.token_file.chmod(0o644)
        with self.assertRaises(ServiceError):
            read_token(self.settings.token_file)
        self.settings.token_file.unlink()
        target = self.settings.data_dir / "target"
        target.write_text("keep this unchanged")
        self.settings.token_file.symlink_to(target)
        with self.assertRaises(ServiceError):
            load_or_create_token(self.settings.token_file)
        self.assertEqual(target.read_text(), "keep this unchanged")

    def test_existing_public_directory_is_not_silently_chmodded(self):
        self.settings.data_dir.mkdir(mode=0o755)
        self.settings.data_dir.chmod(0o755)
        with self.assertRaises(ServiceError):
            ensure_private_directory(self.settings.data_dir)
        self.assertEqual(stat.S_IMODE(self.settings.data_dir.stat().st_mode), 0o755)

    def test_invalid_config_and_runtime_fail_with_safe_errors(self):
        for port in (0, 80, 65536, True):
            with self.assertRaises(ServiceError):
                Settings(self.settings.data_dir, port=port)
        with service_instance(self.settings):
            self.settings.runtime_file.write_text(json.dumps({"token": "private-value"}))
            self.settings.runtime_file.chmod(0o600)
            with self.assertRaises(ServiceError) as caught:
                read_runtime(self.settings)
            self.assertNotIn("private-value", str(caught.exception))
