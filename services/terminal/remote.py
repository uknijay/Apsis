"""Fixed bootstrap executed with isolated Python on the assigned Linux desktop."""

import hashlib
import os
from pathlib import Path
import pwd
import sys
import termios


def main(name, ready):
    root = Path("/tmp/apsis-desktop-" + name)
    account = "apsis-" + hashlib.sha256(name.encode()).hexdigest()[:16]
    user = pwd.getpwnam(account)
    if (
        not user.pw_uid
        or not user.pw_gid
        or root.stat().st_uid != 0
        or root.stat().st_mode & 0o022
        or root.is_symlink()
        or int((root / "identity").read_text()) != user.pw_uid
        or user.pw_dir != "/home/apsis"
    ):
        raise SystemExit("Desktop identity mismatch")
    os.setgroups([])
    os.setgid(user.pw_gid)
    os.setuid(user.pw_uid)
    os.umask(0o077)
    os.chdir(user.pw_dir)
    attrs = termios.tcgetattr(0)
    # OpenSSH has no local tty settings to forward from an MCP pipe.
    attrs[3] = termios.ISIG
    attrs[6][termios.VINTR] = b"\x03"
    attrs[6][termios.VMIN] = 1
    attrs[6][termios.VTIME] = 0
    if hasattr(termios, "tcsetwinsize"):
        termios.tcsetwinsize(0, (30, 120))
    termios.tcsetattr(0, termios.TCSANOW, attrs)
    env = dict(
        HOME=user.pw_dir,
        USER=account,
        LOGNAME=account,
        LANG="C.UTF-8",
        PATH="/usr/local/bin:/usr/bin:/bin:/home/apsis/.local/bin",
        SHELL="/bin/bash",
        TERM="dumb",
        HISTFILE="/dev/null",
        DISPLAY=":91",
        XAUTHORITY=str(root / "run/Xauthority"),
        XDG_RUNTIME_DIR=str(root / "run"),
        UV_LINK_MODE="copy",
        NPM_CONFIG_PREFIX="/home/apsis/.local",
        PYTHONUSERBASE="/home/apsis/.local",
        PIPX_HOME="/home/apsis/.local/share/pipx",
        PIPX_BIN_DIR="/home/apsis/.local/bin",
    )
    print(ready, flush=True)
    os.execve("/bin/bash", ["bash", "--noediting", "-i"], env)


if __name__ == "__main__":
    main(*sys.argv[1:])
