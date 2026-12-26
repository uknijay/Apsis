# Operator runbook

Run commands in the checkout as the installation owner. Keep logs and credentials private.

```sh
home=${APSIS_HOME:-"$HOME/.local/share/apsis"}
./infra/native status
./infra/native start
```

The Mac launcher runs the same start command and opens the web app. It starts only missing components. API, worker and companion logs are in `$home/native-*.log`. The database listens through an owner-only Unix socket in `$home/pg` on port 55439. On macOS, the launcher registers per-session user jobs. On Linux, run the command in a user session that stays active. Keep the machine awake during use.

To update, save and stop all desktops first. Run `./infra/native stop`, update the checkout and run `./setup` or `./setup --colab` for the optional CLI. After changing owner credentials, restart the native services. Avoid concurrent installations under the same user.

## Computer library

Create computers from **New computer**. Change the accelerator while stopped. **Temporary** keeps the profile and hardware preference but discards files when stopped. The Colab account meter shows total remaining compute units and the combined hourly rate across assignments. Readings refresh approximately once a minute. An unavailable reading does not mean zero.

**Computer settings → Manage saves** lists recovery points. Stop the computer before deleting saves. Export anything you need first. Removing the current recovery point selects the most recent remaining one or starts clean if none remain. Each deletion permanently removes the encrypted Drive file. Failed deletion requests remain visible for retry.

**Archive computer** hides a stopped profile and retains its saves. Under **Archived → Manage or delete**, remove each save separately before confirming profile deletion. The default profile is protected.

## Save scope

Keep projects, Python environments and user-installed tools in `/home/apsis`. Firefox profiles, cookies, project credentials and hidden application settings can be included. Close active databases and Firefox before saving. **Snapshot** keeps the viewer connected. **Save & stop** waits for a verified upload before termination. Closing a browser tab does not save files or stop billing.

The [workspace filter](../providers/colab/workspace_transfer.py) excludes sockets, hard-linked files, caches, lock paths, SSH and GnuPG credentials, keyrings and some startup settings. Supported symbolic links are verified before restoration. System packages, RAM and running processes are excluded. New images may change libraries or interpreters.

Capture permits up to 100,000 entries and 2 GiB including entry overhead. It reserves 256 MiB on the host and limits capture to a third of remaining temporary storage. Keep several GB free. New saves use compression before authenticated encryption.

## Troubleshooting

| Symptom | Action |
|---|---|
| Sign-in fails | Check the localhost certificate fingerprint, exact URL and private owner file. Wait after repeated attempts. |
| Browser disconnects | Close duplicate viewers and reconnect for a fresh ticket. Check the companion and the account assignment list. |
| Save fails | Leave the desktop running. Check free disk space, Drive quota, credentials and worker health before retrying. |
| Session interrupted | Check the latest verified timestamp. Later edits may be lost. |
| State unknown | Check the actual assignment with `"$home/host-env/bin/colab" sessions`. Avoid duplicate launches or blind database edits. |
| Restore fails | Preserve archives and receipts. Verify the original key, free space and provider availability. |
| Lost encryption key | Recover an independent copy. A replacement cannot decrypt old archives. |

## Metadata and recovery

Save and stop desktops. Leave PostgreSQL running for a consistent dump. Use PostgreSQL 16 client tools and an owner-only directory outside the checkout.

```sh
umask 077
dump="$home/private/control-$(date +%Y%m%d-%H%M%S).dump"
pg_dump -h "$home/pg" -p 55439 -U apsis -d postgres -Fc -f "$dump"
pg_restore --list "$dump" >/dev/null
```

Store the dump and `$home/private/.secrets/colab/sessions/snapshots` receipts off-host in encrypted storage. Keep the snapshot key in a separate secure location. Preserve the original account access and authentication configuration. Listing a dump checks its structure only. Rehearse restoration in an isolated installation, revoke restored sessions and confirm actual files before relying on a backup.

If the catalog was lost, inspect the remaining receipts with the recovery tool. It never starts a Colab desktop.

```sh
export APSIS_SECRETS_DIR="$home/private/.secrets"
"$home/host-env/bin/python" -m infra.recover_saves
"$home/host-env/bin/python" -m infra.recover_saves --verify
```

Verification downloads and authenticates archives. To register verified saves only after checking the target database, set `DATABASE_URL` to the migrated Apsis DSN and use `--apply`. Recovery creates a separate archived CPU profile per verified save because the original computer names and groupings are unavailable in legacy receipts. Never restore over the only live copy.

## Display and stream

**Fill window** occupies the browser viewport. Escape returns to the embedded viewer. The separate fullscreen button asks the browser to use the whole display.

Use **Stream** to tune the live session. **Balanced** is the default. **Detail** requests the highest noVNC image quality. **Responsive** reduces encoder work, while **Data saver** uses more compression and lower quality. Actual bandwidth and latency depend on the network and server. Settings persist in this browser when local storage is available.

**Match window** asks the desktop to resize with the viewer. **Fit existing resolution** scales the current image without changing the remote resolution. **Original pixels (1:1)** keeps one remote pixel per CSS pixel and allows scrolling inside the viewer. It does not disable VNC compression. Select **Reset** to restore defaults.
