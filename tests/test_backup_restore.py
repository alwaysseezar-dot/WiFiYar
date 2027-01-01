"""Exercise a verified backup restore into a separate database directory."""
import json
import os
import shutil
import stat
import tempfile
import unittest
from unittest import mock

from tests.support.env import Env
from wifiyar import audit, backup, db
from wifiyar.config import Config


class BackupRestoreRehearsalTests(unittest.TestCase):
    """Model the source and destination databases as two separate machines."""

    def setUp(self):
        self.source = Env()
        self.temp = tempfile.TemporaryDirectory(prefix="wifiyar-restore-rehearsal-")
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(self.source.close)

    def test_backup_verification_registers_functions_used_by_expression_indexes(self):
        index = self.source.conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='index' AND name='ix_accounts_phone_norm'"
        ).fetchone()
        self.assertIsNotNone(index)
        self.assertIn("wifiyar_norm_phone", index["sql"])

        info = backup.create(self.source.cfg, "phone-index", self.source.conn)
        path = os.path.join(self.source.cfg.BACKUP_DIR, info["filename"])
        self.assertEqual(backup.verify(path), (True, "ok"))

    def destination_config(self):
        """Create a destination config with the source machine's required encryption keys."""
        root = self.temp.name
        return Config(
            env={},
            DB_PATH=os.path.join(root, "destination", "wifiyar.db"),
            BACKUP_DIR=os.path.join(root, "destination", "backups"),
            SECRET_KEY=self.source.cfg.SECRET_KEY,
            MASTER_KEY=self.source.cfg.MASTER_KEY,
            BACKUP_KEEP=20,
        )

    def target_with_existing_data(self, cfg):
        """Create a database with a marker that must be replaced by the source backup."""
        os.makedirs(os.path.dirname(cfg.DB_PATH), exist_ok=True)
        conn = db.connect(cfg.DB_PATH)
        try:
            db.migrate(conn)
            conn.execute(
                "INSERT INTO branches(code,name,created_at) VALUES('destination-only','Destination',?)",
                ("2026-12-26T00:00:00+00:00",),
            )
        finally:
            conn.close()

    def test_restore_on_second_database_preserves_data_keys_and_safety_copy(self):
        audit.log(self.source.conn, "restore.source", "test", 1, {"origin": "source"})
        info = backup.create(self.source.cfg, "manual", self.source.conn)
        source_path = os.path.join(self.source.cfg.BACKUP_DIR, info["filename"])
        self.assertTrue(os.path.isfile(source_path))
        self.assertTrue(backup.verify(source_path)[0])
        manifest_path = source_path + ".json"
        self.assertTrue(os.path.isfile(manifest_path))
        with open(manifest_path, encoding="utf-8") as manifest:
            self.assertEqual(json.load(manifest)["filename"], os.path.basename(source_path))
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(os.stat(manifest_path).st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(os.stat(self.source.cfg.BACKUP_DIR).st_mode), 0o700)

        destination = self.destination_config()
        self.target_with_existing_data(destination)

        result = backup.restore(destination, source_path)
        self.assertEqual(result["restored_from"], info["filename"])
        self.assertTrue(result["safety_backup"])
        safety_path = os.path.join(destination.BACKUP_DIR, result["safety_backup"])
        self.assertTrue(os.path.isfile(safety_path))
        self.assertTrue(backup.verify(safety_path)[0])

        restored = db.connect(destination.DB_PATH)
        try:
            codes = {
                row["code"] for row in restored.execute("SELECT code FROM branches").fetchall()
            }
            self.assertIn("main", codes)
            self.assertNotIn("destination-only", codes)
            self.assertEqual(
                restored.execute("SELECT COUNT(*) FROM staff WHERE username='cashier1'").fetchone()[0],
                1,
            )
            self.assertEqual(
                restored.execute("SELECT COUNT(*) FROM routers").fetchone()[0],
                1,
            )
            self.assertTrue(audit.verify_chain(restored)[0])
        finally:
            restored.close()

        self.assertEqual(destination.MASTER_KEY, self.source.cfg.MASTER_KEY)
        self.assertEqual(destination.SECRET_KEY, self.source.cfg.SECRET_KEY)

    def test_manifest_replace_failure_leaves_no_partial_sidecar_or_temp_file(self):
        real_replace = os.replace

        def fail_only_manifest(source, destination):
            if destination.endswith(".json"):
                raise OSError("simulated atomic manifest replace failure")
            return real_replace(source, destination)

        with mock.patch("wifiyar.backup.os.replace", side_effect=fail_only_manifest):
            with self.assertRaisesRegex(OSError, "manifest replace failure"):
                backup.create(self.source.cfg, "manifest-failure", self.source.conn)

        candidates = [
            os.path.join(self.source.cfg.BACKUP_DIR, name)
            for name in os.listdir(self.source.cfg.BACKUP_DIR)
            if name.endswith("-manifest-failure.db")
        ]
        self.assertEqual(len(candidates), 1)
        self.assertFalse(os.path.exists(candidates[0] + ".json"))
        self.assertFalse(os.path.exists(candidates[0] + ".json.part"))

    def test_corrupted_backup_is_rejected_without_changing_destination(self):
        info = backup.create(self.source.cfg, "manual", self.source.conn)
        source_path = os.path.join(self.source.cfg.BACKUP_DIR, info["filename"])
        corrupted = os.path.join(self.temp.name, "corrupted.db")
        shutil.copy2(source_path, corrupted)
        shutil.copy2(source_path + ".json", corrupted + ".json")
        with open(corrupted, "ab") as stream:
            stream.write(b"tampered")

        destination = self.destination_config()
        self.target_with_existing_data(destination)
        with self.assertRaisesRegex(backup.BackupError, "checksum mismatch"):
            backup.restore(destination, corrupted)

        conn = db.connect(destination.DB_PATH)
        try:
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM branches WHERE code='destination-only'"
                ).fetchone()[0],
                1,
            )
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
