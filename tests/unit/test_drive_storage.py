import hashlib
import os
from pathlib import Path
import tempfile
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

from services.snapshot_storage.drive import DriveSnapshotStore, sha256_file, write_private


class FakeDownload:
    def __init__(self, stream, request, **kwargs):
        self.stream = stream
        self.request = request

    def next_chunk(self):
        self.stream.write(self.request)
        return None, True


class DriveTests(unittest.TestCase):
    def setUp(self):
        package = types.ModuleType("googleapiclient")
        package.__path__ = []
        http = types.ModuleType("googleapiclient.http")
        http.MediaFileUpload = MagicMock()
        http.MediaIoBaseDownload = FakeDownload
        package.http = http
        modules = patch.dict(sys.modules, {"googleapiclient": package, "googleapiclient.http": http})
        modules.start()
        self.addCleanup(modules.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / "snapshot.wsenc"
        self.payload = b"WSENC1" + bytes(range(40))
        self.path.write_bytes(self.payload)
        self.service = MagicMock()
        self.store = DriveSnapshotStore(self.service)

    def test_plaintext_rejected_before_upload(self):
        self.path.write_bytes(b"plain")
        with self.assertRaises(ValueError):
            self.store.upload(self.path, "id")
        self.service.files.assert_not_called()

    def test_download_checks_digest_and_does_not_overwrite(self):
        self.service.files.return_value.get_media.return_value = self.payload
        dest = self.root / "restored"
        digest = hashlib.sha256(self.payload).hexdigest()
        with patch("googleapiclient.http.MediaIoBaseDownload", FakeDownload):
            with self.assertRaises(ValueError):
                self.store.download("abc", dest, "0" * 64)
            self.assertFalse(dest.exists())
            self.store.download("abc", dest, digest)
            self.assertEqual(dest.read_bytes(), self.payload)
            with self.assertRaises(FileExistsError):
                self.store.download("abc", dest, digest)

    def test_upload_verifies_remote_bytes(self):
        request = self.service.files.return_value.create.return_value
        request.next_chunk.side_effect = [(None, None), (None, {"id": "abc"})]
        self.service.files.return_value.get_media.return_value = self.payload
        with patch("googleapiclient.http.MediaIoBaseDownload", FakeDownload):
            self.assertEqual(self.store.upload(self.path, "snapshot"), "abc")
        self.assertEqual(self.service.files.return_value.create.call_args.kwargs["body"]["appProperties"]["sha256"], sha256_file(self.path))

    def test_failed_remote_verification_cleans_up_new_file(self):
        self.service.files.return_value.create.return_value.next_chunk.return_value = (None, {"id": "abc"})
        self.service.files.return_value.get_media.return_value = self.payload + b"corruption"
        with patch("googleapiclient.http.MediaIoBaseDownload", FakeDownload):
            with self.assertRaises(ValueError):
                self.store.upload(self.path, "snapshot")
        self.service.files.return_value.delete.assert_called_once_with(fileId="abc")

    def test_verifies_multiple_chunks_without_temporary_copy(self):
        class Chunks(FakeDownload):
            def next_chunk(self):
                self.stream.write(self.request[:5])
                self.request = self.request[5:]
                return None, not self.request

        files = self.service.files.return_value
        files.create.return_value.next_chunk.return_value = (None, {"id": "abc"})
        with patch("googleapiclient.http.MediaIoBaseDownload", Chunks), patch(
            "tempfile.TemporaryDirectory", side_effect=AssertionError("unexpected disk copy")
        ):
            files.get_media.return_value = self.payload
            self.assertEqual(self.store.upload(self.path, "id"), "abc")
            for invalid in (self.payload[:-1], b"X" + self.payload[1:]):
                files.get_media.return_value = invalid
                with self.assertRaises(ValueError):
                    self.store.upload(self.path, "id")

    def test_private_file_exclusive(self):
        path = self.root / "token"
        write_private(path, "secret")
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        with self.assertRaises(FileExistsError):
            write_private(path, "replacement")

    def test_invalid_receipt_rejected(self):
        with self.assertRaises(ValueError):
            self.store.download("../bad", self.root / "out", "0" * 64)


    def test_removal_requires_matching_receipt_and_drive_metadata(self):
        import json
        import uuid
        from providers.colab.drive_backup import DriveBackup

        store = MagicMock()
        backup = DriveBackup(store)
        files = store.service.files.return_value
        sid = str(uuid.uuid4())
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "receipt"
            path.write_text(json.dumps({"version":1, "snapshot_id":sid,
                "file_id":"x"*32, "sha256":"a"*64}))
            with self.assertRaises(ValueError):
                backup.remove(path, str(uuid.uuid4()))
            files.get.assert_not_called()
            metadata = {"name":sid + ".wsenc","appProperties":{"sha256":"b"*64}}
            files.get.return_value.execute.return_value = metadata
            with self.assertRaises(ValueError):
                backup.remove(path, sid)
            files.delete.assert_not_called()
            metadata["appProperties"]["sha256"] = "a"*64
            files.delete.return_value.execute.side_effect = OSError()
            with self.assertRaises(OSError):
                backup.remove(path, sid)
            self.assertTrue(path.exists())
            files.delete.return_value.execute.side_effect = None
            backup.remove(path, sid)
            files.delete.assert_called_with(fileId="x"*32)
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
