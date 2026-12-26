# Owner provisioning checklist

Start with [the native installation](quickstart.md). Apsis has three independent grants. The owner can use password sign-in without Google login. Colab requires the official CLI grant. Persistent cloud desktops also require a Drive grant.

Use the checkout's root as your working directory. Keep installation secrets and source code separate. The commands below assume a new installation. **Never replace an existing identity or encryption key to solve a startup error.**

```sh
umask 077
home=${APSIS_HOME:-"$HOME/.local/share/apsis"}
s="$home/private/.secrets"
py="$home/host-env/bin/python"
mkdir -p "$s/drive" "$s/colab"
```

## Sign in to Apsis with Google

1. Use an owner-controlled Google Cloud project. Configure consent and add the owner as a test user if required.
2. Create an OAuth client of type **Web application**. Register `https://localhost:8443/api/v1/auth/google/callback` as the exact authorized redirect URI.
3. Use a private editor to create the files below. Put one raw value in each file, without quotes. Restrict access to the owner.
4. Restart the services after configuration. Visit [the auth configuration](https://localhost:8443/api/v1/auth/config) and check that `google_enabled` is true. Sign in as the allowed owner and separately verify denial for an unapproved identity.

| File under `$s` | Value |
|---|---|
| `google-oidc-client-id` | Web client ID |
| `google-oidc-client-secret` | Web client secret |
| `google-oidc-owner-sub` | Stable Google `sub` from the owner's verified OpenID Connect identity |

Use a trusted, verified identity source for the subject. An email address is insufficient. Keep password sign-in available until the owner identity is verified.

## Google Drive backups

1. Enable the Drive API in your project and create a separate OAuth client of type **Desktop app**. Download its JSON configuration to `$s/drive/client.json`. The desktop grant uses a dynamically assigned loopback port.
2. Run the following once. Complete consent in the browser for the intended account. Apsis requests the app-scoped `drive.file` permission. Authorization creates a private refreshable token.
3. Generate a unique 32-byte encryption key and store a second copy in an independent secure location before saving work.

```sh
chmod 600 "$s/drive/client.json"
"$py" -m services.snapshot_storage.drive --client-secrets "$s/drive/client.json" \
  --token "$s/drive/token.json" authorize
"$py" -c 'import secrets, sys; open(sys.argv[1], "x").write(secrets.token_hex(32)+"\n")' "$s/colab/snapshot-key"
```

Drive alone cannot recover your work. Back up the receipt directory and metadata as described in [Operations](operations.md). Retain the original key separately.

## Experimental Colab launch companion

Complete the [operator gates](colab-operator-gates.md) for your own account, transport and intended use. Confirm paid entitlement, a positive balance, explicit trial authorization, budget and shutdown responsibility. The usage display is informational. Apsis does not enforce a hard daily spending cap. Shared deployments remain disabled.

Install OpenSSH client tools. On Linux, use a logged-in desktop session with an unlocked keyring. After stopping all running desktops, install the pinned CLI and check the account. The CLI uses its own OAuth credentials. With the pinned CLI, the first authenticated command can open a browser for consent. This command reads account usage without requesting a runtime.

```sh
./infra/native stop
./setup --colab
"$home/host-env/bin/colab" usage
```

Check the displayed balance. Create a dedicated noninteractive Ed25519 key and a random broker token only for a new deployment.

```sh
test -e "$s/colab/identity" || ssh-keygen -q -t ed25519 -N '' -f "$s/colab/identity"
"$py" -c 'import secrets,sys; open(sys.argv[1], "x").write(secrets.token_hex(32)+"\n")' "$s/colab/broker-token"
./infra/native stop
./infra/native start
./infra/native status
```

The launcher enables the companion only when it finds the CLI, private identity and token. The companion listens on 127.0.0.1 port 15904. Keep it private. The dashboard uses a separate authenticated API at [localhost:8443](https://localhost:8443/).

For a permitted trial, start with a disposable CPU profile. Test input, a synthetic save, shutdown, fresh-runtime restore and a final shutdown. Verify zero unexpected assignments with the official CLI. Do this before trusting the service with important data. Missing backup credentials can leave only temporary operation available.

## Before wider release

Review the project licence, branding, dependency notices, provider permissions, private deployment boundaries, incident handling, backup retention and recovery procedures. Never publish the installation state, authentication files or database.
