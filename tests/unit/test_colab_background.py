import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from providers.colab.desktop import render_bootstrap
from providers.colab.transport import Tunnel


class BackgroundTests(unittest.TestCase):
    def test_restore_prepares_home_without_starting_session(self):
        name = "apsis-app-0123456789abcdef"
        self.assertIn("supervisor.py prepare " + name, render_bootstrap(name, prepare_only=True))
        self.assertIn("supervisor.py start " + name, render_bootstrap(name))

    def test_capture_uses_only_owned_live_control_socket(self):
        session = "apsis-app-0123456789abcdef"
        tunnel = Tunnel(cli=Path("/usr/bin/colab"), ssh=Path("/usr/bin/ssh"),
                        identity=Path("/private/key"), known_hosts=Path("/private/hosts"),
                        session=session, local_port=15901, owns_session=lambda name: name == session)
        with self.assertRaises(RuntimeError):
            tunnel.capture_command("script", session)
        with tempfile.TemporaryDirectory() as mux:
            tunnel._mux = MagicMock(name="mux")
            tunnel._mux.name = mux
            argv = tunnel.capture_command("script", session)
            self.assertIn("ProxyCommand=false", argv)
            self.assertIn(mux + "/ssh", argv)
            self.assertIn(mux + "/ssh", tunnel.argv())
            with self.assertRaises(RuntimeError):
                tunnel.capture_command("script", "other")

    @unittest.skipUnless(importlib.util.find_spec("tornado"), "requires host companion dependencies")
    def test_inspect_only_reconnects_verified_assignments(self):
        from providers.colab.host_broker import Broker
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            broker = Broker(root, root / "cli", root / "identity")
            broker.run = MagicMock(return_value="[owned]")
            broker.resume = MagicMock()
            broker.write(7, {"name": "owned"})
            self.assertEqual(broker.inspect(7), "unhealthy")
            broker.resume.assert_not_called()
            broker.write(7, {"name": "owned", "desktop_verified": True})
            self.assertEqual(broker.inspect(7), "ready")
            broker.resume.assert_called_once_with(7)
            broker.run.return_value = "No active sessions found on server."
            self.assertEqual(broker.inspect(7), "missing")
            broker.resume.assert_called_once_with(7)

    def test_capture_declines_low_disk_before_starting_transfer(self):
        from unittest.mock import patch
        from providers.colab.workspace_transfer import _ssh
        with patch("providers.colab.workspace_transfer.shutil.disk_usage") as usage:
            usage.return_value.free = 1024
            with self.assertRaises(OSError):
                _ssh(None, {"name": "apsis-app-0123456789abcdef"}, "capture")
