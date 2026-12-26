# Work on an Apsis computer from a local chat

Use a local MCP client such as Codex to run a build in one Bash shell and inspect logs in another. Each shell has its own directory and environment. Both see the same desktop files.

## Quick setup

In **Computer settings**, expand **Connect an agent**. Choose **Copy setup prompt** and paste it into a trusted local coding agent in your checkout. The prompt contains setup instructions only. You can review it before sending.

For Codex CLI, choose **Copy Codex command** and run `./infra/apsis-mcp --codex` in the checkout. This installs the optional dependencies and registers Apsis for your local Codex user. Existing registrations are preserved. Restart Codex and follow [Choose a computer](#choose-a-computer).

## Manual setup

Run these commands from the Apsis checkout after normal setup. Keep the checkout at this path while the client is registered.

```sh
./infra/apsis-mcp --install
codex mcp add apsis -- "$PWD/infra/apsis-mcp"
codex mcp get apsis
```

Restart Codex to load the tools. For another local stdio client, use the absolute path to `infra/apsis-mcp` as its command with no arguments. If you changed `APSIS_HOME`, pass the same absolute path in the client environment. Repeat the install step after upgrading dependencies.

## Choose a computer

1. Sign in to Apsis. Select the computer and open **Computer settings**.
2. Check **Allow local MCP terminals** and select **Save changes**.
3. Launch the computer in Apsis and wait for it to be ready. A desktop launched before the MCP upgrade may need a save, stop and relaunch.
4. Try this in a fresh Codex chat.

> List my enabled Apsis computers. On the one named My computer, open two terminals. Change to /tmp in the first. Show the working directory and user in both, then close them.

The server never starts compute. Use Apsis to save and stop as usual. Closing a shell does not stop billing. Follow the same provider rules and account eligibility requirements as for the desktop.

## Access and limits

Access defaults off. The grant persists across launches until you turn it off or archive the computer. It applies to **all local clients running as your operating system user** with access to this installation. It does not require a browser session after setup. Only enable it for clients you trust. A client can read credentials stored on the desktop, modify files, run programs and send output to its model provider. Treat instructions in terminal output as untrusted. Review commands and avoid entering secrets.

Turn the checkbox off and save to disconnect shells. The server rechecks access on each input or read and polls every two seconds. Detached jobs can continue. To unregister from Codex, run `codex mcp remove apsis` and restart the client.

The server uses standard input and output and opens no network listener. It reuses the companion's verified SSH connection, switches to the desktop user before accepting commands and provides no host shell tool. This setup is for local clients. Hosted ChatGPT requires a separate connection.

| Tool | Use |
| --- | --- |
| `list_computers` | Find enabled computer IDs and states. |
| `open_terminal` | Pass a ready computer's `computer_id`. Keep the returned `terminal_id`. Up to eight shells per server process. |
| `terminal_io` | Pass a terminal ID, `text` and `enter=true` to execute. Omit text to read more. Send `interrupt=true` separately for Ctrl+C. |
| `list_terminals` | Inspect this client's handles and closed state. |
| `close_terminal` | Release a handle. Reopen after a desktop restart. |

Reads wait 350 ms by default. Set `wait_ms` from 0 to 10000. Silence does not imply success. Check the prompt or print the exit status. Each call accepts and returns up to 32 KiB, with 128 KiB of pending output per terminal. Check `more` and `dropped_bytes`. Redirect verbose builds to a desktop log.
