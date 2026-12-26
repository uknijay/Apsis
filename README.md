<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="apps/web/public/brand/logo-light.svg">
    <img src="apps/web/public/brand/logo.svg" width="230" alt="Apsis">
  </picture>
</p>
<p align="center"><strong>A self-hosted control panel for Linux desktops on Google Colab.</strong><br>Work in your browser, save your home folder to Google Drive and connect local AI agents over MCP.</p>
<p align="center"><a href="https://github.com/uknijay/Apsis/archive/refs/heads/main.zip">Download ZIP</a> · <a href="docs/quickstart.md">Install</a> · <a href="docs/terminal-mcp.md">Connect an agent</a> · <a href="docs/provisioning.md">Connect Google</a> · <a href="docs/operations.md">Manage saves</a> · <a href="docs/architecture/README.md">Architecture</a></p>

![Apsis computer library with a CPU workstation ready to launch](docs/images/library.png)

Pick a computer, choose the hardware and start working in your browser. When you're finished, **Save & stop** writes an encrypted copy of your home folder to Google Drive and releases the Colab runtime. Next time, Apsis restores the files into a fresh desktop.

**Open-source preview · MIT.** One installation serves one owner. The control panel runs on your computer. XFCE and your applications run remotely. No local virtual machine or container engine is required.

> **Before you install**
> The control panel works without cloud credentials. Live desktops require your own eligible paid Colab account, positive compute balance and a permitted workflow. Provider clearance for this desktop transport remains unresolved. Review the [operator gates](docs/colab-operator-gates.md) before enabling it. Apsis provides no shared compute service.

## A session in Apsis

| Sign in | Follow startup |
| --- | --- |
| ![Owner sign-in](docs/images/sign-in.png) | ![Live launch progress](docs/images/launch.png) |
| Use an owner password or configure Google sign-in. | See allocation, setup, restore and connection progress as they happen. |

- **Keep separate projects.** Each computer remembers its hardware preference and has its own save history. Choose Temporary for a disposable session.
- **Work in the browser.** Open Firefox, manage files in Thunar, use the terminal, share text with the clipboard or expand the viewer to fit the window.
- **Track compute.** See the remaining account balance and combined hourly consumption. This meter does not enforce a spending cap.
- **Control retention.** Archive a computer to hide it. Deleting a backup or an archived computer requires a separate typed confirmation.

Account readings and private archive names are hidden in these screenshots.

## Run the control panel

Start with Git, [uv](https://docs.astral.sh/uv/), Node.js 22 with npm and PostgreSQL 16 server tools. Use a regular user account and a local checkout on macOS or Linux. Clean setup passed on macOS and [Ubuntu 24.04 CI](https://github.com/uknijay/Apsis/actions/runs/51896422964). The live CPU trial used a macOS host.

```sh
git clone https://github.com/uknijay/Apsis.git
cd Apsis
./setup
./infra/native status
```

Open [localhost:8443](https://localhost:8443/). Follow the [first-run guide](docs/quickstart.md) to verify your installation certificate and locate your owner password. On macOS, run `./infra/install-launcher-mac` once for a Desktop shortcut.

**Setup alone does not start a cloud computer.** Review the [operator gates](docs/colab-operator-gates.md) before using a paid account. The [provisioning checklist](docs/provisioning.md) covers the optional CLI installation, separate Google credentials, backup key and owner configuration.

## What survives a restart?

| Saved in a persistent profile | Outside the backup |
| --- | --- |
| Projects, eligible dotfiles, XFCE preferences and user-installed tools under `/home/apsis` | System packages, running processes, unsaved application state and files elsewhere |
| Compatible virtual environments and safe links | Selected credentials, caches, hard links and unsafe paths |

See [installing applications](docs/desktop-apps.md) for user-level tools. Save your documents first. **Closing the browser leaves the runtime running.** Wait for the stopped state and check the verified save time before shutting down your host.

Keep an independent backup of the encryption key, receipts and database. Drive files alone cannot reconstruct your computer library. See the [recovery runbook](docs/operations.md).

## Local MCP terminals

<img align="right" src="docs/images/mcp.png" alt="Connect an agent with a setup prompt or a Codex command" width="190">

Run a build in one shell while your agent inspects logs in another. Access starts off for each computer.

1. Open **Computer settings → Connect an agent**.
2. Choose **Copy setup prompt** and paste it into your local coding agent in the Apsis folder. For Codex CLI, run the command below from that folder instead.
3. Restart your client. Check **Allow local MCP terminals**, save changes and launch the computer.

```sh
./infra/apsis-mcp --codex
```

Try asking *“List my Apsis computers and ask which one to use. Open two terminals there, show the user and working directory in each, then close both.”*

Local clients can run commands as your desktop user. Turn access off and save to disconnect. [Permissions, manual setup and removal](docs/terminal-mcp.md).

<br clear="right">

## Development

[Verification](docs/verification.md) · [API contract](packages/contracts/v1.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [Third-party notices](THIRD_PARTY_NOTICES)

The [MIT license](LICENSE) covers Apsis source. [Third-party components](docs/dependencies.md) retain their own licenses. GPU restore and broad platform compatibility remain unverified.
