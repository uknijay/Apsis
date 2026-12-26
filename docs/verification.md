# Verification

Run these checks after setup. Use a disposable install with no cloud credentials for routine CI. The browser smoke test creates and removes a temporary profile without allocating compute.

```sh
export APSIS_HOME="${APSIS_HOME:-$HOME/.local/share/apsis}"
export TEST_DATABASE_URL="dbname=postgres user=apsis host=$APSIS_HOME/pg port=55439"
"$APSIS_HOME/host-env/bin/python" -m unittest discover -s tests/unit
"$APSIS_HOME/host-env/bin/python" tests/security/session.py
npm ci --prefix tests/e2e
tests/e2e/node_modules/.bin/playwright install chromium
node tests/e2e/roundtrip.cjs
```

## Historical provider trials

These runs predate the native host migration. They describe individual tests and do not certify other installations.

## Colab home restore across two CPU runtimes

On 2026-12-25 the private operator exercised the host broker at `35ddf66` with two disposable CPU runtimes. The first desktop became available in 84 seconds. As the unprivileged desktop user, the test created a Git working tree, a Python virtual environment with a custom module, an executable with an absolute interpreter path, a relative symlink in `~/.local/bin`, and a shell setting. It executed the linked command, saved a verified encrypted Drive backup and released the runtime.

A separate runtime started with that backup in 87 seconds. Without any project setup or dependency installation on the second runtime, the linked command returned `1701`, Git recognized the working tree, and the shell setting matched. The test released the second runtime and deleted its synthetic Drive archive.

This checks the broker and storage path directly. It does not exercise browser controls, automatic shutdown, system package installation, or process resumption. The stable home path is `/home/apsis`. The timings are individual observations, not service targets.

## Browser-driven Colab acceptance on 2026-12-25

Chrome signed in to the private local web app and created a CPU computer. The embedded desktop connected in 67 seconds. From the XFCE terminal in the viewer, the test initialized a Git repository, created a Python virtual environment, wrote a program that computes 4163 × 2, and added a shell variable to `~/.bashrc`.

After **Save & stop**, a page reload and computer selection showed the verified snapshot. **Start workstation** restored the backup on a different runtime. In a new terminal, `pwd -P` returned `/home/apsis`, Git listed the test file, the saved interpreter ran the program and printed `8326`, and the shell variable returned `restored`. No setup commands ran on the second desktop. Between launches the companion was updated to use a physical home directory so tools resolving symlinks no longer record session-specific paths.

During **Snapshot**, the terminal accepted a command and displayed its result while the UI reported Drive upload and verification. The verified snapshot ID changed. A final **Save & stop** produced another snapshot ID and reached stopped in eight seconds. The test computer was archived. These observations cover a small home directory and do not establish latency for larger backups or uninterrupted input during capture.

## Temporary session and storage checks

On 2026-12-26 a private Chrome trial created a temporary Colab CPU computer. The account meter moved from 0.00 to 0.08 CU per hour. Clicking the XFCE dock browser opened Firefox's first-run terms. The operator did not accept those terms or verify external navigation. Cancelling discard left the session connected. Confirming stopped it without a snapshot. The official CLI subsequently returned zero assignments. The test archived the temporary profile, verified the destructive button was disabled before typing the confirmation, then removed only that test profile.

A synthetic compressed, encrypted save uploaded to Drive and restored byte-for-byte. A mismatched receipt was rejected and the test file was permanently deleted. This tested the Drive adapter separately from the UI. PostgreSQL integration tests exercised queue failure, retry and removal. No pre-existing saves were deleted.

## Native macOS acceptance

A clean native PostgreSQL catalog recovered ten independently verified legacy Drive archives as archived profiles. The browser trial launched a fresh CPU assignment, created a text file through XFCE Terminal and saved and stopped. After reloading the page and starting another assignment, the terminal read the original file without any setup. A second save and stop completed. The official CLI reported zero active assignments. The trial used the owner password. Google sign-in configuration was enabled but a fresh OAuth consent flow was not exercised.

The first launch after catalog loss encountered an old assignment record. Migration now advances the sequence past legacy identifiers. Tests cover this case. The browser smoke test also created and deleted a temporary profile with no paid allocation and checked layout at 390 and 1280 pixels.

A second checkout with a fresh state directory passed `./setup --colab`, session checks and the Chrome smoke test on the same Mac. It used no copied account credentials. The original services were restored and the host dependencies aligned to the installation pins. The final suite passed 54 tests with one platform-specific skip. The CLI balance check, authenticated library test and session checks passed after dependency alignment. The paid round trip above preceded the final dependency alignment. Installation on a second physical machine remains unverified.

## Repeatable clean checkout check

Run `BROWSER_CHANNEL=chrome ./infra/verify-release` from a committed checkout with Chrome installed. For Playwright Chromium, omit the channel and install Chromium first. The script clones the current commit into a private temporary directory. It installs the optional CLI but never signs in or requests a runtime. It checks the API contract, tests session and library behavior, restarts the test installation and removes its state. It requires an unused loopback port, defaulting to 18443. Override it with `APSIS_TEST_PORT`.

The test uses a fresh browser profile, a separate Unix database socket and installation-specific macOS service names. Test mode disables the companion, external sign-in and Drive. Do not use your regular browser profile with multiple localhost installations because cookies are shared across ports.

## Public source preview

The [Ubuntu 24.04 workflow](https://github.com/uknijay/Apsis/actions/runs/51896422964) passed on commit `4a180b9`. It checked installation, PostgreSQL, session security, the MCP server, API schema, responsive browser controls and shutdown without cloud credentials. A separate clean macOS run passed setup with the optional CLI, browser checks and restart. The browser test covers copying both setup options, the manual clipboard fallback and changing the terminal permission.

A prior disposable CPU trial opened two independent desktop shells, checked the non-root identity, interrupted a running command and revoked both terminals. The trial ended with zero active assignments. CI does not validate provider permissions, GPU sessions or Drive recovery.
