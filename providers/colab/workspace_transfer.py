"""Transfer the private user workspace through the official, named-session SSH CLI."""
from __future__ import annotations

import hashlib
import inspect
import json
import posixpath
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile

from .persistence import MAX_BYTES, MAX_ENTRIES, create_archive, restore_archive


def _allowed(name):
    parts = name.split("/")
    if any(part in ("", ".", "..") or "\\" in part or "\x00" in part for part in parts):
        return False
    root = parts[0]
    if root == ".local" and len(parts) > 1 and parts[1] == "state":
        return False
    if root == ".mozilla" and len(parts) > 1 and parts[1] != "firefox":
        return False
    if root == ".config" and len(parts) > 1 and parts[1] in ("autostart", "systemd"):
        return False
    if root in {".aws", ".azure", ".kube", ".docker", ".netrc", ".git-credentials",
                ".npmrc", ".pypirc", ".apsis-links-v1.json"}:
        return False
    if parts[:2] in ([".config", "gcloud"], [".config", "gh"]):
        return False
    return not any(
        part in {".cache", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
                 "cache2", "startupCache", "shader-cache", "minidumps", "Crash Reports",
                 "parent.lock", ".parentlock", "lock", "Cache", "GPUCache", "Code Cache", ".Xauthority", ".ICEauthority",
                 ".ssh", ".gnupg", "keyrings", ".DS_Store"}
        or (part.endswith(".lock") and part not in {
            "Cargo.lock", "poetry.lock", "uv.lock", "yarn.lock", "Pipfile.lock", "composer.lock",
        })
        or part.endswith((".lck", ".sock", ".sqlite-shm", ".pyc", ".swp"))
        or part.startswith((".#", "~$"))
        for part in parts
    )


def _link_allowed(name, target):
    if not _allowed(name) or not target or "\x00" in target or "\\" in target:
        return False
    if target.startswith("/"):
        if target.startswith(("/usr/bin/", "/usr/local/bin/", "/bin/")):
            return posixpath.normpath(target) == target and "/" not in target.rsplit("/bin/", 1)[-1]
        if not target.startswith("/home/apsis/"):
            return False
        dest = target[len("/home/apsis/"):]
    else:
        dest = posixpath.join(posixpath.dirname(name), target)
    return _allowed(posixpath.normpath(dest))


_LINKS = ".apsis-links-v1.json"


# This source is run on a runtime using its existing session name. It drops
# privileges before touching the user-owned directory.
_REMOTE = "import posixpath\n" + inspect.getsource(_allowed) + inspect.getsource(_link_allowed) + r"""
import hashlib, json, os, pathlib, pwd, shutil, sys, tarfile
action, name = sys.argv[1:]
root = pathlib.Path('/tmp/apsis-desktop-' + name)
uid = int((root / 'identity').read_text())
account = pwd.getpwuid(uid)
assert uid != 0
os.setgroups([])
os.setgid(account.pw_gid)
os.setuid(uid)
home = root / 'home'
os.chdir(home)
os.umask(0o077)

budget = globals().get("capture_limit", 2147483648)
count = 0
def include(info):
    global budget, count
    if info.issym() and not _link_allowed(info.name, info.linkname):
        return None
    if not _allowed(info.name) or not (info.isreg() or info.isdir() or info.issym()):
        return None
    if info.isreg() and os.lstat(info.name).st_nlink != 1:
        return None
    count += 1
    budget -= info.size + 4096
    if budget < 0 or count > 100000:
        raise ValueError("workspace exceeds safe capture budget")
    return info

if action == 'capture':
    with tarfile.open(fileobj=sys.stdout.buffer, mode='w|') as tar:
        for child in sorted(os.listdir()):
            if _allowed(child):
                tar.add(child, arcname=child, filter=include)
elif action == 'restore':
    seen = set()
    digests = {}
    links = {}
    total = 0
    with tarfile.open(fileobj=sys.stdin.buffer, mode='r|*') as tar:
        for member in tar:
            if not _allowed(member.name) or not (member.isreg() or member.isdir() or member.issym()):
                raise ValueError('unsafe archive path')
            total += member.size
            if member.name in seen or len(seen) >= 100000 or total > 2147483648:
                raise ValueError('archive exceeds limits')
            seen.add(member.name)
            if member.issym():
                if not _link_allowed(member.name, member.linkname):
                    raise ValueError("unsafe symlink")
                links[member.name] = member.linkname
                continue
            target = pathlib.Path(member.name)
            # Refuse symlinks in any existing parent or destination.
            for parent in (*target.parents, target):
                if parent.is_symlink():
                    raise ValueError('unsafe existing workspace path')
            target.parent.mkdir(parents=True, exist_ok=True)
            if member.isdir():
                target.mkdir(exist_ok=True)
            else:
                with tar.extractfile(member) as src, target.open('xb') as dst:
                    shutil.copyfileobj(src, dst)
                with target.open('rb') as restored:
                    digests[member.name] = hashlib.file_digest(restored, 'sha256').hexdigest()
                target.chmod(member.mode & 0o777)
    # Materialize links last, after all writes, and never follow them.
    for name, link in links.items():
        dest = pathlib.Path(name)
        if any(p.is_symlink() for p in dest.parents):
            raise ValueError("symlink in restored parent")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.symlink_to(link)
        digests[name] = "link:" + os.readlink(dest)
    print('APSIS_RESTORE_OK ' + json.dumps(digests, sort_keys=True))
else:
    raise ValueError('unsupported action')
"""


def _name(record):
    name = record.get("name", "")
    if not isinstance(name, str) or not re.fullmatch(r"apsis-app-[a-f0-9]{16}", name):
        raise ValueError("invalid owned session record")
    return name


def capture_capacity():
    """Conservative upper bound including per-entry overhead, in bytes."""
    available = shutil.disk_usage(tempfile.gettempdir()).free - 256 * 1024**2
    return 0 if available < 4 * 1024**2 else min(MAX_BYTES, available // 3)


def _ssh(broker, record, action, *, stdin=None, stdout=None):
    name = _name(record)
    channel = record.get("channel")
    script = _REMOTE
    if action == "capture":
        # At most two large copies coexist (tree plus incoming tar or encrypted
        # output). Reserve a third share for allocation and metadata overhead.
        limit = capture_capacity()
        if not limit:
            raise OSError("insufficient disk space for workspace capture")
        script = f"capture_limit = {limit}\n" + script
    return subprocess.run(
        channel.capture_command(script, name) if channel and action == "capture" else
        [str(broker.cli), "ssh", "-s", name, "-i", str(broker.identity), "--",
         "python3", "-c", script, action, name],
        stdin=stdin if stdin is not None else subprocess.DEVNULL,
        stdout=stdout if stdout is not None else subprocess.PIPE,
        stderr=subprocess.PIPE, timeout=300, check=True,
    )


def _extract(source, root):
    seen, total = set(), 0
    links = {}
    with tarfile.open(fileobj=source, mode="r:") as tar:
        for member in tar:
            parts = member.name.split("/")
            if (not _allowed(member.name) or
                member.name in seen or not (member.isdir() or member.isreg() or member.issym())):
                raise ValueError("unsafe workspace archive entry")
            total += member.size
            if total > MAX_BYTES or len(seen) >= MAX_ENTRIES:
                raise ValueError("workspace archive exceeds limits")
            seen.add(member.name)
            if member.issym():
                if not _link_allowed(member.name, member.linkname):
                    raise ValueError("unsafe workspace link")
                links[member.name] = member.linkname
                continue
            dest = root.joinpath(*parts)
            dest.parent.mkdir(parents=True, exist_ok=True)
            if member.isdir():
                dest.mkdir(exist_ok=True)
            else:
                with tar.extractfile(member) as source, dest.open("xb") as target:
                    shutil.copyfileobj(source, target)
                dest.chmod(member.mode & 0o777)

    if links:
        (root / _LINKS).write_text(json.dumps(links, sort_keys=True))


def capture(broker, record, destination, key, snapshot_id):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory) / "workspace"
        root.mkdir(mode=0o700)
        with tempfile.TemporaryFile() as transfer:
            _ssh(broker, record, "capture", stdout=transfer)
            if transfer.tell() > MAX_BYTES + 64 * 1024**2:
                raise ValueError("workspace archive exceeds limits")
            transfer.seek(0)
            _extract(transfer, root)
        create_archive(root, Path(destination), key, snapshot_id)


def restore(broker, record, archive, key, snapshot_id):
    with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryFile() as transfer:
        stage = Path(directory) / "workspace"
        restore_archive(Path(archive), stage, key, snapshot_id)
        manifest = stage / _LINKS
        links = json.loads(manifest.read_text()) if manifest.exists() else {}
        if not isinstance(links, dict) or len(links) > MAX_ENTRIES:
            raise ValueError("invalid link manifest")
        with tarfile.open(fileobj=transfer, mode="w") as tar:
            for child in sorted(stage.rglob("*")):
                if child == manifest:
                    continue
                name = child.relative_to(stage).as_posix()
                if not _allowed(name):
                    raise ValueError("out-of-scope workspace content")
                tar.add(child, arcname=name, recursive=False)
            for name, target in links.items():
                if not isinstance(target, str) or not _link_allowed(name, target):
                    raise ValueError("invalid link target")
                member = tarfile.TarInfo(name)
                member.type = tarfile.SYMTYPE
                member.linkname = target
                tar.addfile(member)
        expected = {name: "link:" + target for name, target in links.items()}
        for file in stage.rglob("*"):
            if file != manifest and file.is_file():
                with file.open("rb") as contents:
                    expected[file.relative_to(stage).as_posix()] = hashlib.file_digest(
                        contents, "sha256"
                    ).hexdigest()
        transfer.seek(0)
        result = _ssh(broker, record, "restore", stdin=transfer)
        prefix = b"APSIS_RESTORE_OK "
        confirmations = [line[len(prefix):] for line in result.stdout.splitlines()
                         if line.startswith(prefix)]
        if len(confirmations) != 1:
            raise RuntimeError("Colab restore verification failed")
        try:
            confirmed = json.loads(confirmations[0])
        except (ValueError, RecursionError) as error:
            raise RuntimeError("Colab restore verification failed") from error
        if confirmed != expected:
            raise RuntimeError("Colab restore verification failed")
