"""Encrypted private profile archives. Transport only the resulting WSENC1 file.

Callers must supply the managed private profile directory, a trusted backup
location, and a 32-byte key. Restore requires a new destination directory.
"""
from __future__ import annotations

import gzip
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import tarfile
import tempfile
import uuid

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

MAX_BYTES = 2 * 1024**3
MAX_ENTRIES = 100_000
# Include tar headers, alignment and extended filenames in the expansion limit.
MAX_TAR_BYTES = MAX_BYTES + 128 * 1024**2


class _BoundedTar:
    """Limit the raw tar stream on either side of gzip, including metadata."""

    def __init__(self, stream):
        self.stream = stream
        self.remaining = MAX_TAR_BYTES

    def _consume(self, data):
        self.remaining -= len(data)
        if self.remaining < 0:
            raise ValueError("profile tar exceeds limits")

    def write(self, data):
        self._consume(data)
        return self.stream.write(data)

    def read(self, size):
        data = self.stream.read(min(size, self.remaining + 1))
        self._consume(data)
        return data


class _EncryptedWriter:
    """Send gzip output directly to the private encrypted staging file."""

    def __init__(self, out, encryptor):
        self.out = out
        self.encryptor = encryptor

    def write(self, data):
        self.out.write(self.encryptor.update(data))
        return len(data)


def _id(value: str) -> str:
    if str(uuid.UUID(value)) != value:
        raise ValueError("invalid snapshot id")
    return value


def _key(key: bytes) -> None:
    if len(key) != 32:
        raise ValueError("backup key must contain exactly 32 bytes")


def _decrypt(path: Path, key: bytes, output, snapshot_id: str) -> None:
    """Read the same WSENC1 envelope used by the local provider."""
    with path.open("rb") as src:
        header = src.read(18)
        size = os.fstat(src.fileno()).st_size
        if len(header) != 18 or header[:6] != b"WSENC1" or size < 34:
            raise ValueError("invalid snapshot")
        if size > MAX_TAR_BYTES + 8 * 1024**2:
            raise ValueError("encrypted profile exceeds limits")
        src.seek(-16, os.SEEK_END)
        tag = src.read(16)
        src.seek(18)
        decryptor = Cipher(algorithms.AES(key), modes.GCM(header[6:], tag)).decryptor()
        decryptor.authenticate_additional_data(snapshot_id.encode())
        remaining = size - 34
        while remaining:
            chunk = src.read(min(1024 * 1024, remaining))
            if not chunk:
                raise ValueError("truncated snapshot")
            output.write(decryptor.update(chunk))
            remaining -= len(chunk)
        output.write(decryptor.finalize())


def _parts(name: str) -> tuple[str, ...]:
    path = PurePosixPath(name)
    if (not name or "\\" in name or "\x00" in name or path.is_absolute()
            or any(part in ("", ".", "..") for part in name.split("/"))):
        raise ValueError("unsafe archive path")
    return path.parts


def _pack(profile: Path, stream) -> None:
    if profile.is_symlink() or not profile.is_dir():
        raise ValueError("profile must be a directory")
    def fail(error: OSError) -> None:
        raise error

    total = count = 0
    with tarfile.open(fileobj=stream, mode="w|") as archive:
        for root, dirs, files in os.walk(profile, followlinks=False, onerror=fail):
            for name in sorted(dirs + files):
                count += 1
                if count > MAX_ENTRIES:
                    raise ValueError("profile exceeds entry limit")
                path = Path(root) / name
                relative = path.relative_to(profile).as_posix()
                _parts(relative)
                mode = path.lstat().st_mode
                info = tarfile.TarInfo(relative)
                info.mode = stat.S_IMODE(mode) & 0o777
                if stat.S_ISDIR(mode):
                    info.type = tarfile.DIRTYPE
                    archive.addfile(info)
                elif stat.S_ISREG(mode):
                    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
                    with os.fdopen(fd, "rb") as source:
                        actual = os.fstat(source.fileno())
                        if not stat.S_ISREG(actual.st_mode):
                            raise ValueError("profile changed during archive")
                        total += actual.st_size
                        if total > MAX_BYTES:
                            raise ValueError("profile exceeds size limit")
                        info.size = actual.st_size
                        archive.addfile(info, source)
                else:
                    raise ValueError("profile contains links or special files")


def create_archive(profile: Path, destination: Path, key: bytes, snapshot_id: str) -> None:
    """Create and authenticate a new archive, publishing it atomically."""
    _key(key)
    _id(snapshot_id)
    profile, destination = Path(profile), Path(destination)
    if destination.resolve().is_relative_to(profile.resolve()):
        raise ValueError("archive must be outside profile")
    fd, name = tempfile.mkstemp(dir=destination.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "wb") as out:
            nonce = os.urandom(12)
            encryptor = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
            encryptor.authenticate_additional_data(snapshot_id.encode())
            out.write(b"WSENC1" + nonce)
            with gzip.GzipFile(fileobj=_EncryptedWriter(out, encryptor), mode="wb",
                               compresslevel=1, mtime=0) as compressed:
                _pack(profile, _BoundedTar(compressed))
            out.write(encryptor.finalize())
            out.write(encryptor.tag)
            out.flush()
            os.fsync(out.fileno())
        with open(os.devnull, "wb") as sink:
            _decrypt(tmp, key, sink, snapshot_id)
        os.replace(tmp, destination)
    finally:
        tmp.unlink(missing_ok=True)


def restore_archive(source: Path, destination: Path, key: bytes, snapshot_id: str) -> None:
    """Authenticate first, then extract regular files and directories into a new profile."""
    _key(key)
    _id(snapshot_id)
    destination = Path(destination)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    with tempfile.TemporaryFile() as plain:
        _decrypt(Path(source), key, plain, snapshot_id)
        # Only inspect the payload after AES-GCM authentication succeeds.
        # Early WSENC1 snapshots contained an uncompressed tar.
        plain.seek(0)
        compressed = plain.read(2) == b"\x1f\x8b"
        plain.seek(0)
        stage = Path(tempfile.mkdtemp(dir=destination.parent))
        try:
            seen: set[str] = set()
            total = 0
            with (gzip.GzipFile(fileobj=plain, mode="rb") if compressed else plain) as payload:
                stream = _BoundedTar(payload)
                with tarfile.open(fileobj=stream, mode="r|") as archive:
                    for member in archive:
                        parts = _parts(member.name)
                        name = "/".join(parts)
                        if name in seen or not (member.isdir() or member.isreg()):
                            raise ValueError("duplicate or unsafe archive entry")
                        total += member.size
                        if member.size < 0 or total > MAX_BYTES or len(seen) >= MAX_ENTRIES:
                            raise ValueError("profile exceeds restore limits")
                        seen.add(name)
                        target = stage.joinpath(*parts)
                        target.parent.mkdir(parents=True, exist_ok=True)
                        if member.isdir():
                            target.mkdir(exist_ok=True)
                        else:
                            with archive.extractfile(member) as src, target.open("xb") as out:
                                shutil.copyfileobj(src, out)
                            target.chmod(member.mode & 0o777)
                # Consume the footer for CRC validation and enforce the limit
                # even if a tar terminator precedes extra compressed data.
                while stream.read(1024 * 1024):
                    pass
            if destination.exists() or destination.is_symlink():
                raise FileExistsError(destination)
            stage.rename(destination)
        finally:
            if stage.exists():
                shutil.rmtree(stage)
