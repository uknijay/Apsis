# Trust boundaries

Run Apsis as a dedicated, trusted OS user. All native processes share that user's filesystem permissions. A malicious process under this account can read owner secrets, access PostgreSQL or impersonate the companion. Keep the private directory outside shared and synced folders. Never publish launch files, logs, tokens, SSH identities, snapshots or browser profiles.

The gateway validates the expected host and origins. It issues Secure, HttpOnly cookies and requires a one-use ticket for the fixed desktop relay. The companion listens on loopback and uses a bearer token. Leave clipboard sharing off unless needed. The runtime user is unprivileged. Treat restored code and browser data as sensitive and potentially executable.

Save archives use AES-GCM with a per-installation key and the snapshot identifier as authenticated data. The Drive receipt contains the object identifier and checksum. Recovery needs the key, receipts and access to the Drive files. File eligibility rules are in [workspace_transfer.py](../providers/colab/workspace_transfer.py). Some caches, credentials, hard links and unsafe paths are skipped. This filter cannot detect every secret inside a project.

## If compromise is suspected

Stop exposure, revoke Google grants and check the account for running assignments. Keep a protected copy of the recovery key. Replacing it can make earlier saves unreadable. Revoke owner sessions, rotate the owner password and broker credentials, then rebuild on a trusted account. Review recovered content before launching. Report privately as described in [SECURITY.md](../SECURITY.md).
