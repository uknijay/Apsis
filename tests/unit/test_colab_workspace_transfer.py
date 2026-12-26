import hashlib
import io
import json
import os
import subprocess
import sys
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import uuid

from providers.colab.workspace_transfer import _REMOTE, _extract, capture, restore


class WorkspaceTransferTests(unittest.TestCase):
    def stream(self, path, data=b"hello"):
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w") as out:
            info = tarfile.TarInfo(path)
            info.size = len(data)
            out.addfile(info, io.BytesIO(data))
        stream.seek(0)
        return stream

    def test_archive_rejects_traversal_and_unscoped_files(self):
        for name in ("Documents/../../escape", "/Documents/file", ".ssh/key", ".local/state/file", ".config/autostart/app",
                     ".mozilla/firefox/profile/parent.lock", "src/.cache/file"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as path:
                with self.assertRaises(ValueError):
                    _extract(self.stream(name), Path(path))

    def test_transfer_file_released_before_encryption(self):
        with tempfile.TemporaryDirectory() as folder:
            def capture_tar(*args, stdout):
                self.transfer = stdout
                stdout.write(self.stream("demo").getvalue())

            def encrypt(*args):
                self.assertTrue(self.transfer.closed)

            with patch("providers.colab.workspace_transfer._ssh", side_effect=capture_tar), \
                    patch("providers.colab.workspace_transfer.create_archive", side_effect=encrypt) as seal:
                capture(None, {}, Path(folder) / "archive", b"k" * 32, str(uuid.uuid4()))
                seal.assert_called_once()

    def test_encrypted_capture_and_restore_roundtrip(self):
        record = {"name": "apsis-app-0123456789abcdef"}
        snapshot = str(uuid.uuid4())
        key = b"k" * 32
        contents = self.stream("Documents/file", b"test content").getvalue()

        def ssh(broker, record, action, *, stdin=None, stdout=None):
            if action == "capture":
                stdout.write(contents)
            else:
                with tarfile.open(fileobj=stdin) as archive:
                    self.assertEqual(archive.extractfile("Documents/file").read(), b"test content")
                digest = hashlib.sha256(b"test content").hexdigest()
                manifest = json.dumps({"Documents/file": digest}).encode()
                return type("Result", (), {"stdout": b"APSIS_RESTORE_OK " + manifest + b"\n"})()

        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "snapshot.wsenc"
            with patch("providers.colab.workspace_transfer._ssh", side_effect=ssh):
                capture(None, record, archive, key, snapshot)
                self.assertTrue(archive.read_bytes().startswith(b"WSENC1"))
                restore(None, record, archive, key, snapshot)

            for confirmation in (b"APSIS_RESTORE_OK\n", b"APSIS_RESTORE_OK {\n",
                                 b"APSIS_RESTORE_OK {}\n",
                                 b'APSIS_RESTORE_OK {"Documents/file":"wrong"}\n'):
                with self.subTest(confirmation=confirmation), patch(
                    "providers.colab.workspace_transfer._ssh"
                ) as fake_ssh:
                    fake_ssh.return_value.stdout = confirmation
                    with self.assertRaisesRegex(RuntimeError, "restore verification failed"):
                        restore(None, record, archive, key, snapshot)


    def test_remote_profile_roundtrip_and_conflicts(self):
        # Exercise the runtime script in isolated directories without changing UID.
        script = _REMOTE[:_REMOTE.index("root = pathlib.Path")] + _REMOTE[_REMOTE.index("os.umask"):]
        files = (
            "project/.git/config", "project/.env", "project/poetry.lock", ".gitignore",
            ".config/xfce4/settings", ".local/bin/tool", ".local/lib/module.py",
            ".local/share/data", ".mozilla/firefox/profile/places.sqlite",
        )
        excluded = (
            ".ssh/key", ".local/state/session", ".mozilla/firefox/profile/parent.lock",
            ".mozilla/firefox/profile/cache2/data", "project/.cache/data",
        )
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder) / "home"
            target = Path(folder) / "target"
            target.mkdir()
            for name in files + excluded:
                path = home / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(name)
            (home / ".local/bin/tool").chmod(0o755)
            (home / "link").symlink_to(home / ".ssh/key")
            os.link(home / ".ssh/key", home / "hardlink")
            os.mkfifo(home / "pipe")

            def ssh(broker, record, action, *, stdin=None, stdout=None):
                return subprocess.run(
                    [sys.executable, "-c", script, action, "test"],
                    cwd=home if action == "capture" else target, stdin=stdin,
                    stdout=stdout or subprocess.PIPE, stderr=subprocess.PIPE, check=True,
                )

            archive = Path(folder) / "profile.wsenc"
            args = (None, {}, archive, b"k" * 32, str(uuid.uuid4()))
            with patch("providers.colab.workspace_transfer._ssh", side_effect=ssh):
                capture(*args)
                restore(*args)
                for name in files:
                    self.assertEqual((target / name).read_text(), name)
                self.assertTrue(os.access(target / ".local/bin/tool", os.X_OK))
                for name in excluded + ("link", "hardlink", "pipe"):
                    self.assertFalse((target / name).exists())
                with self.assertRaises(subprocess.CalledProcessError):
                    restore(*args)

    def test_link_policy(self):
        from providers.colab.workspace_transfer import _link_allowed
        for target in ("../../../etc/shadow", "/etc/passwd", "/home/apsis/.ssh/id_rsa",
                       "/usr/bin/../../etc/shadow", "../../.aws/credentials"):
            self.assertFalse(_link_allowed(".local/bin/tool", target), target)
        for target in ("../../project/start", "/home/apsis/project/start", "/usr/bin/python3"):
            self.assertTrue(_link_allowed(".local/bin/tool", target), target)
