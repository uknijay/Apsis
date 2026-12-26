"""Optional Google Drive transport for already encrypted WSENC1 snapshots."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile

SCOPE = "https://www.googleapis.com/auth/drive.file"
HEX = re.compile(r"[0-9a-f]{64}\Z")
FILE_ID = re.compile(r"[A-Za-z0-9_-]+\Z")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require_encrypted(path: Path) -> None:
    with path.open("rb") as stream:
        if stream.read(6) != b"WSENC1" or path.stat().st_size < 34:
            raise ValueError("Expected a WSENC1 encrypted snapshot")


def write_private(path: Path, data: str) -> None:
    """Create a new private file without replacing an existing file."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(data)


def authorize(client_secrets_path: Path, token_path: Path) -> None:
    from google_auth_oauthlib.flow import InstalledAppFlow

    if token_path.exists():
        raise FileExistsError("Token already exists; move it before reauthorization")
    flow = InstalledAppFlow.from_client_secrets_file(
        str(client_secrets_path), [SCOPE], autogenerate_code_verifier=True
    )
    credentials = flow.run_local_server(host="127.0.0.1", port=0, access_type="offline", prompt="consent")
    write_private(token_path, credentials.to_json())


class _VerificationSink:
    """Hash the complete remote response without staging another local archive."""

    def __init__(self, size: int):
        self.remaining = size
        self.digest = hashlib.sha256()

    def write(self, chunk: bytes) -> int:
        self.remaining -= len(chunk)
        if self.remaining < 0:
            raise ValueError("Remote snapshot exceeds uploaded size")
        self.digest.update(chunk)
        return len(chunk)


class DriveSnapshotStore:
    def __init__(self, service):
        self.service = service

    @classmethod
    def from_oauth(cls, client_secrets_path: Path, token_path: Path):
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        # The installed-app token contains its client ID and secret.
        client = json.loads(client_secrets_path.read_text(encoding="utf-8"))["installed"]
        token = json.loads(token_path.read_text(encoding="utf-8"))
        if token.get("client_id") != client["client_id"] or set(token.get("scopes", [])) != {SCOPE}:
            raise ValueError("Drive token client or scope mismatch")
        credentials = Credentials.from_authorized_user_file(str(token_path), [SCOPE])
        if not credentials.valid:
            if not credentials.refresh_token:
                raise ValueError("Reauthorize the Drive token")
            credentials.refresh(Request())
            # Refresh tokens may rotate. Replace the private token atomically.
            fd, name = tempfile.mkstemp(dir=token_path.parent)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as stream:
                    stream.write(credentials.to_json())
                os.replace(name, token_path)
            finally:
                if os.path.exists(name):
                    os.unlink(name)
        return cls(build("drive", "v3", credentials=credentials, cache_discovery=False))

    def upload(self, path: Path, snapshot_id: str) -> str:
        from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

        require_encrypted(path)
        digest = sha256_file(path)
        media = MediaFileUpload(str(path), mimetype="application/octet-stream", resumable=True)
        request = self.service.files().create(
            body={"name": f"{snapshot_id}.wsenc", "appProperties": {"sha256": digest}},
            media_body=media, fields="id", supportsAllDrives=False,
        )
        response = None
        while response is None:
            _, response = request.next_chunk()
        file_id = response["id"]
        # Verify the actual downloaded bytes before declaring the upload usable.
        try:
            if not isinstance(file_id, str) or not FILE_ID.fullmatch(file_id):
                raise ValueError("Invalid uploaded file ID")
            sink = _VerificationSink(path.stat().st_size)
            remote = self.service.files().get_media(fileId=file_id)
            reader = MediaIoBaseDownload(sink, remote, chunksize=1024 * 1024)
            done = False
            while not done:
                _, done = reader.next_chunk()
            if sink.remaining or sink.digest.hexdigest() != digest:
                raise ValueError("Downloaded snapshot SHA-256 mismatch")
        except Exception:
            try:
                self.service.files().delete(fileId=file_id).execute()
            except Exception:
                pass  # An unverified orphan may remain in Drive.
            raise
        return file_id

    def download(self, file_id: str, destination: Path, expected_sha256: str) -> None:
        from googleapiclient.http import MediaIoBaseDownload

        if not FILE_ID.fullmatch(file_id) or not HEX.fullmatch(expected_sha256):
            raise ValueError("Invalid Drive file ID or SHA-256")
        if destination.exists():
            raise FileExistsError("Destination already exists")
        fd, name = tempfile.mkstemp(dir=destination.parent)
        temporary = Path(name)
        try:
            with os.fdopen(fd, "wb") as stream:
                request = self.service.files().get_media(fileId=file_id)
                downloader = MediaIoBaseDownload(stream, request, chunksize=1024 * 1024)
                done = False
                while not done:
                    _, done = downloader.next_chunk()
            require_encrypted(temporary)
            if sha256_file(temporary) != expected_sha256:
                raise ValueError("Downloaded snapshot SHA-256 mismatch")
            # Hard link publishes atomically without overwriting an existing destination.
            os.link(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client-secrets", type=Path, required=True)
    parser.add_argument("--token", type=Path, required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("authorize")
    upload = sub.add_parser("upload")
    upload.add_argument("snapshot", type=Path)
    upload.add_argument("--snapshot-id", required=True)
    upload.add_argument("--receipt", type=Path, required=True)
    download = sub.add_parser("download")
    download.add_argument("--receipt", type=Path, required=True)
    download.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "authorize":
            authorize(args.client_secrets, args.token)
            print("Drive authorization saved.")
            return
        store = DriveSnapshotStore.from_oauth(args.client_secrets, args.token)
        if args.command == "upload":
            if args.receipt.exists():
                raise FileExistsError("Receipt already exists")
            with tempfile.TemporaryDirectory() as directory:
                staged = Path(directory) / "snapshot.wsenc"
                shutil.copyfile(args.snapshot, staged)
                digest = sha256_file(staged)
                file_id = store.upload(staged, args.snapshot_id)
                try:
                    write_private(args.receipt, json.dumps({"file_id": file_id, "sha256": digest}) + "\n")
                except Exception:
                    try:
                        store.service.files().delete(fileId=file_id).execute()
                    except Exception:
                        pass  # Operator may need to remove the orphan.
                    raise
            print("Upload verified and receipt saved.")
        else:
            receipt = json.loads(args.receipt.read_text(encoding="utf-8"))
            store.download(receipt["file_id"], args.destination, receipt["sha256"])
            print("Download verified.")
    except Exception as exc:
        # Google exceptions can contain sensitive request details.
        parser.exit(1, f"Drive operation failed ({type(exc).__name__}). Check configuration and permissions.\n")


if __name__ == "__main__":
    main()
