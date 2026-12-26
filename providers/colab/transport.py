"""Fixed loopback RFB forwarding through the pinned Colab CLI SSH bridge.

The caller supplies an ownership check against its durable session registry.
Proxy mode normally creates missing sessions. The pinned CLI command mode
resolves existing sessions only. Recheck this behavior before upgrading.
"""

from __future__ import annotations

import os
import re
import shlex
import signal
import socket
import subprocess
import time
import tempfile
from collections.abc import Callable
from pathlib import Path

SESSION = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}\Z")


class Tunnel:
    """Own one SSH child forwarding only to the desktop on runtime loopback."""

    def __init__(
        self,
        *,
        cli: Path,
        ssh: Path,
        identity: Path,
        known_hosts: Path,
        session: str,
        local_port: int,
        owns_session: Callable[[str], bool],
        cli_config: Path | None = None,
    ) -> None:
        if not SESSION.fullmatch(session):
            raise ValueError("invalid session name")
        if not 1024 <= local_port <= 65535:
            raise ValueError("invalid local port")
        for path in (cli, ssh, identity, known_hosts, *([cli_config] if cli_config else [])):
            if not path.is_absolute() or any(c in str(path) for c in ("%", "\n", "\r", '"', "\\")):
                raise ValueError("absolute paths without SSH expansions required")
        self.cli = cli
        self.ssh = ssh
        self.identity = identity
        self.known_hosts = known_hosts
        self.session = session
        self.local_port = local_port
        self.owns_session = owns_session
        self.cli_config = cli_config
        self.process: subprocess.Popen | None = None
        self._mux = None

    def argv(self) -> list[str]:
        """Build an OpenSSH command with no user SSH configuration."""
        cli_args = [str(self.cli)]
        if self.cli_config:
            cli_args.extend(["--config", str(self.cli_config)])
        bridge = shlex.join([
            *cli_args, "ssh", "--proxy-mode", "-s", self.session,
            "-i", str(self.identity), "--colab-internal-mode", "cmd",
        ])
        control = ["-o", "ControlMaster=no", "-o", "ControlPath=none"]
        if self._mux:
            control = ["-M", "-S", self._mux.name + "/ssh"]
        return [
            str(self.ssh), "-F", "/dev/null", "-N", "-T",
            "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
            "-o", "ExitOnForwardFailure=yes", *control, "-o", "ForwardAgent=no",
            "-o", "StrictHostKeyChecking=accept-new",
            "-o", f'UserKnownHostsFile="{self.known_hosts}"',
            "-o", f"HostKeyAlias={self.session}",
            "-o", f"ProxyCommand={bridge}", "-i", str(self.identity),
            "-L", f"127.0.0.1:{self.local_port}:127.0.0.1:5901", "root@colab-runtime",
        ]

    def start(self, timeout: float = 20) -> None:
        if self.process is not None:
            raise RuntimeError("tunnel already started")
        if not self.owns_session(self.session):
            raise RuntimeError("session ownership not confirmed")
        # A preexisting listener must never be mistaken for this tunnel.
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", self.local_port))
        self._mux = tempfile.TemporaryDirectory(prefix="apsis-", dir="/tmp")
        self.process = subprocess.Popen(
            self.argv(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, start_new_session=True,
        )
        try:
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                if self.process.poll() is not None:
                    raise RuntimeError("SSH tunnel exited")
                try:
                    with socket.create_connection(("127.0.0.1", self.local_port), timeout=1) as sock:
                        sock.settimeout(1)
                        banner = b""
                        while len(banner) < 12:
                            chunk = sock.recv(12 - len(banner))
                            if not chunk:
                                break
                            banner += chunk
                        if banner.startswith(b"RFB ") and self.process.poll() is None:
                            return
                except OSError:
                    pass
                time.sleep(0.2)
            raise RuntimeError("desktop tunnel did not become ready")
        except BaseException:
            self.close()
            raise

    @property
    def control_path(self) -> str:
        if not self._mux or not self.process or self.process.poll() is not None:
            raise RuntimeError("Desktop transport unavailable")
        return self._mux.name + "/ssh"

    def capture_command(self, script: str, name: str) -> list[str]:
        if not self._mux or name != self.session or not self.owns_session(name):
            raise RuntimeError("snapshot channel unavailable")
        return [str(self.ssh), "-F", "/dev/null", "-T", "-S", self._mux.name + "/ssh",
                "-o", "ProxyCommand=false", "-o", "BatchMode=yes", "root@colab-runtime",
                shlex.join(["python3", "-c", script, "capture", name])]

    def close(self) -> None:
        process, self.process = self.process, None
        if process is None:
            return
        if process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGTERM)
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=5)
            except ProcessLookupError:
                process.wait(timeout=5)
        if self._mux:
            self._mux.cleanup()
            self._mux = None
