import io
import os
import tarfile
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from providers.colab.persistence import create_archive, restore_archive


class PersistenceTests(unittest.TestCase):
    def test_round_trip_and_authentication(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            profile = root / "profile"
            (profile / "Documents").mkdir(parents=True)
            (profile / "Documents" / "example").write_bytes(b"example")
            key, ident = os.urandom(32), str(uuid.uuid4())
            archive = root / "archive.wsenc"
            create_archive(profile, archive, key, ident)
            self.assertTrue(archive.read_bytes().startswith(b"WSENC1"))
            restore_archive(archive, root / "restored", key, ident)
            self.assertEqual((root / "restored/Documents/example").read_bytes(), b"example")
            with self.assertRaises(InvalidTag):
                restore_archive(archive, root / "bad", os.urandom(32), ident)
            self.assertFalse((root / "bad").exists())

    def test_streaming_compression_and_restore_limits(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            profile = root / "profile"
            profile.mkdir()
            data = b"example project line\n" * 50000
            (profile / "notes").write_bytes(data)
            key, ident = os.urandom(32), str(uuid.uuid4())
            archive = root / "archive"
            with patch("providers.colab.persistence.tempfile.TemporaryFile",
                       side_effect=AssertionError("unexpected plaintext staging file")):
                create_archive(profile, archive, key, ident)
            self.assertLess(archive.stat().st_size, len(data) // 10)
            for limit in ("MAX_TAR_BYTES", "MAX_BYTES", "MAX_ENTRIES"):
                with self.subTest(limit=limit), patch("providers.colab.persistence." + limit, 0):
                    with self.assertRaisesRegex(ValueError, "limits"):
                        restore_archive(archive, root / "rejected", key, ident)
                    self.assertFalse((root / "rejected").exists())
            restore_archive(archive, root / "restored", key, ident)
            self.assertEqual((root / "restored/notes").read_bytes(), data)

    def test_legacy_uncompressed_tar(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            plain = io.BytesIO()
            with tarfile.open(fileobj=plain, mode="w") as tar:
                entry = tarfile.TarInfo("notes")
                entry.size = 3
                tar.addfile(entry, io.BytesIO(b"old"))
            key, ident, nonce = os.urandom(32), str(uuid.uuid4()), os.urandom(12)
            enc = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
            enc.authenticate_additional_data(ident.encode())
            data = enc.update(plain.getvalue()) + enc.finalize()
            archive = root / "legacy"
            archive.write_bytes(b"WSENC1" + nonce + data + enc.tag)
            restore_archive(archive, root / "restored", key, ident)
            self.assertEqual((root / "restored/notes").read_bytes(), b"old")

    def test_links_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            (root / "profile").mkdir()
            (root / "profile/link").symlink_to("/etc")
            with self.assertRaises(ValueError):
                create_archive(root / "profile", root / "archive", os.urandom(32), str(uuid.uuid4()))

    def test_authenticated_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryFile() as plain:
            root = Path(root)
            with tarfile.open(fileobj=plain, mode="w") as archive:
                archive.addfile(tarfile.TarInfo("../escape"))
            plain.seek(0)
            key, ident, nonce = os.urandom(32), str(uuid.uuid4()), os.urandom(12)
            enc = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
            enc.authenticate_additional_data(ident.encode())
            data = enc.update(plain.read()) + enc.finalize()
            source = root / "archive"
            source.write_bytes(b"WSENC1" + nonce + data + enc.tag)
            with self.assertRaises(ValueError):
                restore_archive(source, root / "restored", key, ident)
            self.assertFalse((root / "escape").exists())
            self.assertFalse((root / "restored").exists())
