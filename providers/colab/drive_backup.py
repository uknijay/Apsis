"""Host-side adapter for verified encrypted snapshot backups to Google Drive.

Only WSENC1 archives are accepted. Configure credentials with
COLAB_DRIVE_CLIENT_SECRETS and COLAB_DRIVE_TOKEN; this module never provisions
or prints credentials.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re

from services.snapshot_storage.drive import DriveSnapshotStore, HEX, FILE_ID, require_encrypted, sha256_file, write_private

_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z")


class DriveBackup:
    """Verified Drive upload/resolve/download operations for encrypted archives."""

    def __init__(self, store: DriveSnapshotStore):
        self.store = store

    @classmethod
    def from_environment(cls, environ=None) -> "DriveBackup":
        env = os.environ if environ is None else environ
        client = env.get("COLAB_DRIVE_CLIENT_SECRETS")
        token = env.get("COLAB_DRIVE_TOKEN")
        if not client or not token:
            raise ValueError("Drive credential path environment variables are required")
        return cls(DriveSnapshotStore.from_oauth(Path(client), Path(token)))

    def upload(self, archive: Path, snapshot_id: str, receipt_path: Path) -> dict:
        archive, receipt_path = Path(archive), Path(receipt_path)
        if not _UUID.fullmatch(snapshot_id):
            raise ValueError("Invalid snapshot ID")
        if receipt_path.exists():
            raise FileExistsError("Receipt already exists")
        require_encrypted(archive)
        digest = sha256_file(archive)
        file_id = self.store.upload(archive, snapshot_id)
        receipt = {"version": 1, "snapshot_id": snapshot_id, "file_id": file_id, "sha256": digest}
        try:
            write_private(receipt_path, json.dumps(receipt, sort_keys=True) + "\n")
        except Exception:
            try:
                self.store.service.files().delete(fileId=file_id).execute()
            except Exception:
                pass
            raise
        return receipt

    @staticmethod
    def resolve(receipt_path: Path) -> dict:
        receipt = json.loads(Path(receipt_path).read_text(encoding="utf-8"))
        if (not isinstance(receipt, dict) or receipt.get("version") != 1
                or not isinstance(receipt.get("snapshot_id"), str)
                or not _UUID.fullmatch(receipt["snapshot_id"])
                or not isinstance(receipt.get("file_id"), str)
                or not FILE_ID.fullmatch(receipt["file_id"])
                or not isinstance(receipt.get("sha256"), str)
                or not HEX.fullmatch(receipt["sha256"])):
            raise ValueError("Invalid Drive backup receipt")
        return receipt

    def download(self, receipt_path: Path, destination: Path, snapshot_id: str | None = None) -> dict:
        receipt = self.resolve(receipt_path)
        if snapshot_id is not None and receipt["snapshot_id"] != snapshot_id:
            raise ValueError("Receipt snapshot ID mismatch")
        self.store.download(receipt["file_id"], Path(destination), receipt["sha256"])
        return receipt

    def remove(self, receipt_path: Path, snapshot_id: str) -> None:
        receipt = self.resolve(receipt_path)
        if receipt["snapshot_id"] != snapshot_id:
            raise ValueError("Receipt snapshot ID mismatch")
        files = self.store.service.files()
        file_id = receipt["file_id"]
        item = files.get(fileId=file_id, fields="name,appProperties").execute()
        if (item.get("name") != snapshot_id + ".wsenc" or
                item.get("appProperties", {}).get("sha256") != receipt["sha256"]):
            raise ValueError("Drive file does not match snapshot")
        files.delete(fileId=file_id).execute()
        receipt_path.unlink()
