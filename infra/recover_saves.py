"""Recover Colab saves from private receipts after a database loss.

From the checkout, run python -m infra.recover_saves for local inventory.
--verify downloads and authenticates each archive without launching a desktop.
--apply additionally registers verified saves in the migrated DATABASE_URL.
Original profile names and relationships are unavailable in v1 receipts. Each
save gets a separate archived CPU profile. No Drive files are changed.
"""

import argparse
import os
import shutil
import stat
import sys
import tempfile
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from providers.colab.drive_backup import DriveBackup
from providers.colab.persistence import MAX_TAR_BYTES, restore_archive


@dataclass(frozen=True)
class Save:
    snapshot: str
    created: datetime

    @property
    def profile(self):
        return str(uuid.uuid5(uuid.NAMESPACE_URL, "apsis:recovered:" + self.snapshot))


def private_file(path):
    attrs = path.lstat()
    if (not stat.S_ISREG(attrs.st_mode) or attrs.st_uid != os.getuid()
            or attrs.st_mode & 0o077 or attrs.st_size > 16384):
        raise ValueError("Expected a private, owner-only file")


def receipt(path):
    private_file(path)
    data = DriveBackup.resolve(path)
    if data["snapshot_id"] != path.stem:
        raise ValueError("Unexpected receipt filename")
    return data


def verify(path, drive, key):
    data = receipt(path)
    sid = data["snapshot_id"]
    item = drive.store.service.files().get(
        fileId=data["file_id"], fields="name,trashed,size,createdTime,appProperties"
    ).execute()
    size = int(item["size"])
    if (item.get("trashed") is not False or item.get("name") != sid + ".wsenc"
            or item.get("appProperties", {}).get("sha256") != data["sha256"]
            or not 34 <= size <= MAX_TAR_BYTES + 8 * 1024**2):
        raise ValueError("Unexpected Drive metadata")
    created = datetime.fromisoformat(item["createdTime"].replace("Z", "+00:00"))
    if created.tzinfo is None:
        raise ValueError("Missing Drive time zone")
    with tempfile.TemporaryDirectory() as staging:
        base = Path(staging)
        if shutil.disk_usage(base).free < 2 * size + 256 * 1024**2:
            raise OSError("Insufficient space for recovery")
        archive = base / "sealed"
        drive.store.download(data["file_id"], archive, data["sha256"])
        if archive.stat().st_size != size:
            raise ValueError("Unexpected file size")
        restore_archive(archive, base / "unpacked", key, sid)
    if receipt(path) != data:
        raise ValueError("Receipt changed during verification")
    return Save(sid, created.astimezone(timezone.utc))


def register(conn, saves):
    """Caller owns the transaction. Never update, launch or merge profiles."""
    conn.execute("SELECT pg_advisory_xact_lock(772831042)")
    count = 0
    for save in saves:
        if conn.execute(
            "SELECT 1 FROM snapshots WHERE id=%s UNION ALL "
            "SELECT 1 FROM workstation WHERE snapshot=%s OR id=%s",
            (save.snapshot, save.snapshot, save.profile)
        ).fetchone():
            continue
        label = f"Recovered {save.created:%Y-%m-%d %H:%M:%S} UTC · {save.snapshot[:8]}"
        conn.execute(
            """INSERT INTO workstation(id,name,provider,accelerator,state,snapshot,saved_at,archived_at)
               VALUES (%s,%s,'colab','CPU','stopped',%s,%s,now())""",
            (save.profile, label, save.snapshot, save.created)
        )
        conn.execute(
            """INSERT INTO snapshots(id,generation,committed_at,computer_id)
               VALUES (%s,0,%s,%s)""", (save.snapshot, save.created, save.profile)
        )
        count += 1
    return count


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--verify", action="store_true", help="Verify remote saves without database writes")
    modes.add_argument("--apply", action="store_true", help="Register verified saves in DATABASE_URL")
    args = parser.parse_args()
    if args.apply and not os.getenv("DATABASE_URL"):
        parser.error("Set DATABASE_URL to the migrated Apsis database before using --apply")
    secrets = Path(os.getenv("APSIS_SECRETS_DIR", Path.home() / ".local/share/apsis/private/.secrets"))
    directory = Path(os.getenv("APSIS_COLAB_STATE", secrets / "colab/sessions")) / "snapshots"
    if not directory.is_dir() or directory.is_symlink():
        parser.error("Private snapshots directory unavailable")
    paths = sorted(directory.glob("*.json"))
    print(f"Found {len(paths)} private receipts.")
    remote = args.apply or args.verify
    if remote and paths:
        key_file = Path(os.getenv("APSIS_COLAB_SNAPSHOT_KEY_FILE", secrets / "colab/snapshot-key"))
        private_file(key_file)
        key = bytes.fromhex(key_file.read_text().strip())
        if len(key) != 32:
            raise ValueError("Invalid archive key")
        drive = DriveBackup.from_environment({
            "COLAB_DRIVE_CLIENT_SECRETS": os.getenv("COLAB_DRIVE_CLIENT_SECRETS", secrets / "drive/client.json"),
            "COLAB_DRIVE_TOKEN": os.getenv("COLAB_DRIVE_TOKEN", secrets / "drive/token.json"),
        })
    saves = []
    failed = 0
    for index, path in enumerate(paths, 1):
        try:
            if remote:
                saves.append(verify(path, drive, key))
            else:
                receipt(path)
        except Exception as exc:
            # Drive errors and paths may contain personal identifiers.
            print(f"Skipped receipt {index} ({type(exc).__name__}).", file=sys.stderr)
            failed += 1
    print(f"{len(paths) - failed} {'verified archives' if remote else 'valid local receipts'}, {failed} skipped.")
    if args.apply and saves:
        import psycopg
        with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
            added = register(conn, saves)
        print(f"Added {added} archived profiles. Existing profiles unchanged.")
    return 1 if failed else 0


if __name__ == "__main__":
    try:
        sys.exit(run())
    except Exception as exc:
        print(f"Recovery failed ({type(exc).__name__}). Check credentials, disk and database.", file=sys.stderr)
        sys.exit(2)
