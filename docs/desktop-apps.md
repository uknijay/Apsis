# Using apps on the desktop

Open **Web Browser** from the XFCE dock or run `firefox` from the terminal. If an older profile asks you to choose a browser, select **Mozilla Firefox** under **Settings → Default Applications → Web Browser**. Existing user preferences take precedence over the system browser.

## Install your own tools

The desktop is a regular user account. It has no administrator password. A command that prompts for `sudo` is requesting access to the host system. Cancel it and choose a user-local install when the project provides one.

On new Colab desktops the home directory is `/home/apsis`. The terminal already searches `~/.local/bin`. For Python command-line tools, run `pipx install PACKAGE`, replacing `PACKAGE` with the package name. For project-specific dependencies, run these commands from the cloned repository if it includes a requirements file.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
```

Keep projects, application directories and dependencies under your home directory. Save files inside open applications, then choose **Save & stop** on a computer with Drive backup enabled. A temporary desktop has no recovery point. Colab backups exclude caches, some credential directories and system packages. Native programs can still depend on shared libraries or hardware that are absent from another runtime.

## Browser regression test

After rebuilding the local workstation image, run `tests/e2e/xfce_browser.sh`. It uses a disposable container with networking disabled and checks that XFCE opens a real Firefox window as the desktop user. This test checks local launcher integration. Colab's separate native browser package also needs a live trial.
