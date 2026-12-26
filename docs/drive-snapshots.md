# Optional Google Drive snapshot transport

This standalone operator tool transfers existing WSENC1 encrypted files. It does not encrypt or authenticate their contents. The controller must authenticate the snapshot with its encryption key before restore. A SHA-256 receipt checks transport integrity; keep a trusted copy of the receipt and the encryption key separately. This tool does not back up PostgreSQL or automate recovery.

## Setup

Create a Google Cloud project, enable the Drive API, configure the OAuth consent screen and create a Desktop app OAuth client. Download its JSON to a private operator directory. For an external app in testing, add the operator as a test user. Review Google's publishing and token expiry rules before relying on unattended use.

Install the optional dependencies in a dedicated environment.

    python3 -m venv .drive-venv
    .drive-venv/bin/python -m pip install --require-hashes -r requirements-drive.txt

Use private paths outside the repository for the client JSON and token. The token contains a refresh token and client secret. Restrict access to the operator. The authorization command opens a browser and uses a loopback callback on an ephemeral port, requesting only the drive.file scope and offline access.

    .drive-venv/bin/python -m services.snapshot_storage.drive --client-secrets /private/client.json --token /private/token.json authorize

If reauthorization is needed, move the old token to a protected location first. Revoke the grant in the Google account when retiring the integration. The token file contains the OAuth client details used for refresh. Use a private directory with mode 0700. The tool creates token and receipt files with mode 0600.

## Transfer and verify

Use an already authenticated encrypted snapshot and a unique receipt path.

    .drive-venv/bin/python -m services.snapshot_storage.drive --client-secrets /private/client.json --token /private/token.json upload /backups/example.wsenc --snapshot-id example --receipt /private/example-receipt.json

Upload is resumable during the process and is verified by downloading and hashing the remote bytes. The receipt records the Drive file ID and SHA-256. If verification fails, the tool attempts to delete the newly created file. Interrupted transfers or receipt-write failures can leave an orphan in Drive, which the operator should review.

    .drive-venv/bin/python -m services.snapshot_storage.drive --client-secrets /private/client.json --token /private/token.json download --receipt /private/example-receipt.json --destination /private/recovered.wsenc

Download verifies the hash before publishing the file and refuses to overwrite an existing destination. Keep the receipt independently of Drive. Drive access is limited to files created or explicitly opened with this OAuth app. No real account or remote transfer is exercised by the unit tests.

Run tests after installing the optional dependencies.

    .drive-venv/bin/python -m unittest discover -s tests/unit -p 'test_drive_storage.py'
