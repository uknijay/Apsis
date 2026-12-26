# Open Apsis

Double-click **Apsis** on your Mac desktop. On Linux, run `./infra/native start` in the checkout and open [localhost:8443](https://localhost:8443/). Opening the control panel does not allocate compute.

1. Sign in with the owner password or **Continue with Google** if enabled.
2. Choose a computer or create one with **New computer**. Check its hardware and storage settings.
3. Choose **Start workstation**. Apsis requests Colab hardware, prepares the desktop, restores the latest verified save if available and connects the viewer.
4. Save documents inside your applications. Choose **Save & stop** and wait for **Stopped** and a new verified timestamp. For a temporary desktop, **Stop without saving** discards all changes.

Closing the browser leaves the remote assignment running. Keep your host awake until shutdown completes.

## Install on a new machine

If you downloaded the ZIP, extract it and open a terminal in the extracted folder. Skip the first two commands in the installation block.

Apsis runs the control panel natively. The Linux desktop runs on the owner's Colab account. A fresh install opens the control panel with live compute disabled. Read [Provisioning](provisioning.md) before enabling a provider or storing important work.

Use a regular account on macOS or Linux with Git, uv, Node.js 22 with npm and PostgreSQL 16 server tools. The installer uses Python 3.12 through uv. On Linux, install the PostgreSQL server binaries even if another database runs on your machine. Set `APSIS_PG_BIN` to the directory containing `initdb`, `postgres` and `pg_ctl` if detection fails. Reserve localhost port 8443. Store the checkout on a local disk outside cloud sync.

```sh
git clone https://github.com/uknijay/Apsis.git
cd Apsis
./setup
./infra/native status
```

The installer builds the web app, writes a random owner password once, creates a private PostgreSQL cluster and generates a localhost certificate. By default, all writable installation state lives under `~/.local/share/apsis`. To use an alternate location, export an absolute `APSIS_HOME` before setup and use the same setting for every command. Run one installation per user at a time.

On macOS, install the optional signed launcher from the checkout.

```sh
./infra/install-launcher-mac
```

This creates `~/Applications/Apsis.app` and a Desktop shortcut. The app references this checkout. Moving the source requires reinstalling the launcher. The installer refuses to overwrite existing files.

## First sign-in

Verify the self-signed localhost certificate before entering credentials. Compare the SHA-256 fingerprint displayed by your browser with your installation's public certificate.

```sh
home=${APSIS_HOME:-"$HOME/.local/share/apsis"}
openssl x509 -in "$home/private/localhost.crt" -noout -fingerprint -sha256
curl --cacert "$home/private/localhost.crt" https://localhost:8443/api/v1/auth/config
```

Use a browser exception scoped to this localhost certificate if supported, following your device policy. The launcher does not install a trusted root. Open `$home/private/.secrets/owner` locally and save the password in your password manager. Keep it out of screenshots and shared logs.

Next, follow the [Google and Colab setup guide](provisioning.md). For service controls, backups and troubleshooting, see [Operations](operations.md).
