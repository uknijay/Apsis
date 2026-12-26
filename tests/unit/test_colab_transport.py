"""Offline checks for the fixed Colab desktop tunnel."""

import unittest
from pathlib import Path
from unittest.mock import patch

from providers.colab.transport import Tunnel


def tunnel(**overrides):
    options = dict(
        cli=Path("/opt/colab/bin/colab"),
        ssh=Path("/usr/bin/ssh"),
        identity=Path("/private/desktop-key"),
        known_hosts=Path("/private/known-hosts"),
        session="ws-test-123",
        local_port=15901,
        owns_session=lambda name: name == "ws-test-123",
    )
    options.update(overrides)
    return Tunnel(**options)


class TransportTests(unittest.TestCase):
    def test_command_is_fixed_and_noncreating(self):
        args = tunnel().argv()
        self.assertEqual(args[args.index("-F") + 1], "/dev/null")
        self.assertEqual(args[args.index("-L") + 1], "127.0.0.1:15901:127.0.0.1:5901")
        bridge = next(arg for arg in args if arg.startswith("ProxyCommand="))
        self.assertIn("--proxy-mode -s ws-test-123", bridge)
        self.assertTrue(bridge.endswith("--colab-internal-mode cmd"))
        self.assertNotIn("-D", args)
        self.assertNotIn("-R", args)
        self.assertIn("ExitOnForwardFailure=yes", args)
        self.assertEqual(args[-1], "root@colab-runtime")

    def test_isolated_config_is_passed_to_bridge(self):
        bridge = next(
            arg for arg in tunnel(cli_config=Path("/private/session state.json")).argv()
            if arg.startswith("ProxyCommand=")
        )
        self.assertIn("--config '/private/session state.json' ssh", bridge)

    def test_rejects_unsafe_configuration(self):
        for options in (
            {"session": "x; touch /tmp/x"},
            {"session": "-other"},
            {"local_port": 80},
            {"cli": Path("colab")},
            {"known_hosts": Path("/tmp/%h")},
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                tunnel(**options)

    def test_ownership_required_before_spawning(self):
        with patch("providers.colab.transport.subprocess.Popen") as spawn:
            with self.assertRaisesRegex(RuntimeError, "ownership"):
                tunnel(owns_session=lambda _: False).start()
            spawn.assert_not_called()
