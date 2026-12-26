"""Linux-only desktop supervisor. Invoked by desktop.py's generated script."""
import os
import hashlib
import pwd
import re
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

action, ident = sys.argv[1:]
if not re.fullmatch(r"[a-z0-9][a-z0-9-]{7,63}", ident):
    raise SystemExit("invalid session")
root = Path("/tmp") / ("apsis-desktop-" + ident)
if root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o022:
    raise SystemExit("unsafe session directory")
control = str(root / "control.sock")
account = "apsis-" + hashlib.sha256(ident.encode()).hexdigest()[:16]
identity = root / "identity"


def remove_account():
    if not identity.exists():
        return
    uid = int(identity.read_text())
    try:
        entry = pwd.getpwnam(account)
    except KeyError:
        identity.unlink()
        return
    if entry.pw_uid != uid or uid == 0:
        raise RuntimeError("desktop account identity changed")
    subprocess.run(["userdel", account], check=True)
    identity.unlink()



def request():
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(10)
        s.connect(control)
        s.sendall(b"stop")
        if s.recv(32) != b"stopped":
            raise RuntimeError("desktop cleanup failed")


if action == "stop":
    request()
    remove_account()
    raise SystemExit(0)
if action in ("prepare", "start"):
    stable_home = Path("/home/apsis")
    if os.geteuid() != 0:
        raise SystemExit("stable desktop home requires root")
    if stable_home.exists() or stable_home.is_symlink():
        raise SystemExit("stable desktop home path already exists")
    # Never reuse an existing account, even if its name happens to match.
    subprocess.run(["useradd", "--system", "--no-create-home", "--shell",
                    "/usr/sbin/nologin", "--home-dir", "/home/apsis", account], check=True)
    entry = pwd.getpwnam(account)
    identity.write_text(str(entry.pw_uid))
    home = root / "home"
    # Python venv, shell prompts and native build tools resolve physical paths.
    # Only the transfer endpoint may contain a disposable session identifier.
    stable_home.mkdir(mode=0o700)
    os.chown(stable_home, entry.pw_uid, entry.pw_gid)
    os.symlink(stable_home, home)
    if action == "prepare":
        raise SystemExit(0)
if action in ("start", "launch"):
    entry = pwd.getpwnam(account)
    if entry.pw_uid == 0 or int(identity.read_text()) != entry.pw_uid:
        raise SystemExit("unsafe desktop account")
    # Keep supervisor detached from the invoking notebook shell.
    with (root / "desktop.log").open("ab") as log:
        p = subprocess.Popen([sys.executable, __file__, "serve", ident],
                             stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                             start_new_session=True)
    for _ in range(300):
        if p.poll() is not None:
            remove_account()
            raise SystemExit("desktop failed; inspect " + str(root / "desktop.log"))
        if (root / "ready").exists():
            raise SystemExit(0)
        time.sleep(0.1)
    p.terminate()
    p.wait(timeout=15)
    remove_account()
    raise SystemExit("desktop startup timed out")
if action != "serve":
    raise SystemExit("unknown action")

entry = pwd.getpwnam(account)
if not identity.exists() or int(identity.read_text()) != entry.pw_uid or entry.pw_uid == 0:
    raise SystemExit("unsafe desktop account")
children = []


def spawn(args, env):
    p = subprocess.Popen(args, env=env, cwd=env["HOME"], start_new_session=True,
                         user=entry.pw_uid, group=entry.pw_gid, extra_groups=[])
    children.append(p)
    return p


def cleanup():
    for p in reversed(children):
        try:
            os.killpg(p.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    for p in reversed(children):
        try:
            p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            p.wait()
    children.clear()
    for name in ("ready", "control.sock"):
        (root / name).unlink(missing_ok=True)


def interrupted(*_):
    raise SystemExit(1)


signal.signal(signal.SIGTERM, interrupted)
signal.signal(signal.SIGINT, interrupted)
try:
    with socket.socket(socket.AF_UNIX) as listener:
        listener.bind(control)
        listener.listen(1)
        env = dict(PATH="/usr/local/bin:/usr/bin:/bin", LANG="C.UTF-8",
                   USER=account, LOGNAME=account, DISPLAY=":91",
                   XAUTHORITY=str(root / "run" / "Xauthority"),
                   XDG_RUNTIME_DIR=str(root / "run"))
        for directory in (root / "run",):
            directory.mkdir(mode=0o700)
            os.chown(directory, entry.pw_uid, entry.pw_gid)
        env["HOME"] = "/home/apsis"
        env["SHELL"] = "/bin/bash"
        # Keep tools inside the persistent home. Cache hard links would be
        # omitted by the archive policy when their targets are outside it.
        env["UV_LINK_MODE"] = "copy"
        env["NPM_CONFIG_PREFIX"] = "/home/apsis/.local"
        env["PYTHONUSERBASE"] = "/home/apsis/.local"
        env["PIPX_HOME"] = "/home/apsis/.local/share/pipx"
        env["PIPX_BIN_DIR"] = "/home/apsis/.local/bin"
        env["XDG_CONFIG_HOME"] = "/home/apsis/.config"
        env["XDG_CACHE_HOME"] = "/home/apsis/.cache"
        env["XDG_DATA_HOME"] = "/home/apsis/.local/share"
        subprocess.run(["xauth", "-f", env["XAUTHORITY"], "add", ":91", ".",
                        os.urandom(16).hex()], check=True, env=env,
                       user=entry.pw_uid, group=entry.pw_gid, extra_groups=[])
        server = spawn(["Xtigervnc", ":91", "-rfbport", "5901", "-localhost",
                        "yes", "-SecurityTypes", "None", "-geometry", "1280x800",
                        "-depth", "24", "-nolisten", "tcp", "-auth", env["XAUTHORITY"]], env)
        for _ in range(200):
            if server.poll() is not None:
                raise RuntimeError("VNC failed")
            if subprocess.run(["xdpyinfo"], env=env, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, user=entry.pw_uid,
                              group=entry.pw_gid, extra_groups=[]).returncode == 0:
                break
            time.sleep(0.1)
        else:
            raise RuntimeError("X display did not start")
        if not Path(env["XDG_CONFIG_HOME"], "mimeapps.list").exists() and Path("/usr/local/share/applications/apsis-firefox.desktop").is_file():
            for mime in ("text/html", "x-scheme-handler/http", "x-scheme-handler/https"):
                subprocess.run(["xdg-mime", "default", "apsis-firefox.desktop", mime],
                               env=env, user=entry.pw_uid, group=entry.pw_gid, extra_groups=[], check=True)
        env["PATH"] += ":/home/apsis/.local/bin"
        session = spawn(["dbus-run-session", "--", "startxfce4"], env)
        time.sleep(1)
        if session.poll() is not None:
            raise RuntimeError("XFCE failed")
        (root / "ready").touch()
        listener.settimeout(1)
        while server.poll() is None and session.poll() is None:
            try:
                conn, _ = listener.accept()
            except socket.timeout:
                continue
            with conn:
                conn.settimeout(2)
                if conn.recv(16) == b"stop":
                    cleanup()
                    conn.sendall(b"stopped")
                    break
finally:
    cleanup()
