import json
import os
import shutil
import tempfile
import unittest
import uuid
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

from infra.recover_saves import Save, receipt, register, verify
from providers.colab.persistence import create_archive
from services.snapshot_storage.drive import sha256_file


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.sid = str(uuid.uuid4())
        self.key = os.urandom(32)
        (root / "home").mkdir()
        (root / "home" / "example").write_text("Recreate without executing")
        self.archive = root / "sealed"
        create_archive(root / "home", self.archive, self.key, self.sid)
        digest = sha256_file(self.archive)
        self.path = root / (self.sid + ".json")
        self.path.write_text(json.dumps({
            "version": 1, "file_id": "f" * 32, "snapshot_id": self.sid,
            "sha256": digest,
        }))
        self.path.chmod(0o600)
        self.drive = MagicMock()
        self.metadata = {
            "name": self.sid + ".wsenc", "trashed": False, "size": self.archive.stat().st_size,
            "appProperties": {"sha256": digest}, "createdTime": "2026-10-01T13:40:01.000Z",
        }
        self.drive.store.service.files().get().execute.return_value = self.metadata
        self.drive.store.download.side_effect = lambda fid, dst, sha: shutil.copyfile(self.archive, dst)

    def test_verification_and_wrong_key(self):
        result = verify(self.path, self.drive, self.key)
        self.assertEqual(result, Save(self.sid, datetime(2026, 10, 1, 13, 40, 1, tzinfo=timezone.utc)))
        from cryptography.exceptions import InvalidTag
        with self.assertRaises(InvalidTag):
            verify(self.path, self.drive, os.urandom(32))

    def test_untrusted_receipt_rejected(self):
        link = self.path.parent / "alias.json"
        link.symlink_to(self.path)
        with self.assertRaises(ValueError):
            receipt(link)
        self.path.chmod(0o644)
        with self.assertRaises(ValueError):
            receipt(self.path)
        self.path.chmod(0o600)
        with self.assertRaises(ValueError):
            receipt(self.path.rename(self.path.parent / "mismatch.json"))

    def test_trashed_or_modified_file_is_skipped_before_download(self):
        for changes in ({"trashed": True}, {"name": "different"}, {"appProperties": {}}):
            with patch.dict(self.metadata, changes), self.assertRaises(ValueError):
                verify(self.path, self.drive, self.key)
        self.drive.store.download.assert_not_called()

    @unittest.skipUnless(os.getenv("TEST_DATABASE_URL"), "requires PostgreSQL")
    def test_repeat_import_preserves_existing_profile_and_avoids_launch(self):
        import psycopg
        from psycopg.conninfo import make_conninfo
        from services.control import db
        schema = "recovery_" + uuid.uuid4().hex
        dsn = os.environ["TEST_DATABASE_URL"]
        with psycopg.connect(dsn, autocommit=True) as admin:
            admin.execute(f"CREATE SCHEMA {schema}")
            try:
                with patch.object(db, "DSN", make_conninfo(dsn, options=f"-c search_path={schema}")):
                    db.migrate()
                    result = verify(self.path, self.drive, self.key)
                    with db.connect() as conn:
                        self.assertEqual(register(conn, [result]), 1)
                    with db.connect() as conn:
                        self.assertEqual(register(conn, [result]), 0)
                        records = conn.execute("SELECT * FROM workstation").fetchall()
                        self.assertEqual(len(records), 2)
                        row = next(rec for rec in records if rec["id"] == result.profile)
                        self.assertIsNotNone(row["archived_at"])
                        self.assertEqual((row["state"], row["snapshot"]), ("stopped", self.sid))
                        self.assertFalse(conn.execute("SELECT * FROM operations").fetchall())
                        history = conn.execute("SELECT * FROM snapshots").fetchall()
                        self.assertEqual(len(history), 1)
                        self.assertEqual(history[0]["computer_id"], result.profile)
            finally:
                admin.execute(f"DROP SCHEMA {schema} CASCADE")
