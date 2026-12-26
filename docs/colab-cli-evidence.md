# Colab CLI feasibility evidence

## Historical inventory

The active Git revisions are pinned in [requirements-cli.txt](../requirements-cli.txt). See [verification](verification.md) for later tests.

Read-only inspection of public upstream documentation and the published wheel. No credentials were read, no login was attempted, and no runtime was allocated. The local PATH has no `colab`; `uv` is available. This does not establish entitlement or live compatibility.

## Pin and sources

- PyPI `google-colab-cli==0.8.1`, wheel SHA-256 `ea7cb8a6a2ec33ac02394dc7be8acd11ca1f31444e1fa529813e8298a1d0b29e`. Python >=3.12. Verify the hash when obtaining the artifact. Transitive dependencies need a separate lock before deployment.
- [Official repository](https://github.com/googlecolab/google-colab-cli)
- [Published package](https://pypi.org/project/google-colab-cli/0.8.1/)
- [Session management design](https://github.com/googlecolab/google-colab-cli/blob/main/docs/01_session_management.md)
- [File management design](https://github.com/googlecolab/google-colab-cli/blob/main/docs/03_file_management.md)
- [Colab FAQ](https://research.google.com/colaboratory/faq.html) and [Additional Terms](https://research.google.com/colaboratory/intl/en-GB/tos_v6.html)

The source wheel was inspected in memory. The linked repository's main branch may change. The wheel is the version-specific evidence.

## Lifecycle findings

`new -s NAME` allocates a runtime. `sessions` lists active sessions, `status -s NAME` reports metadata, and `exec -s NAME -f FILE` runs local Python in the remote kernel. `upload` and `download` transfer files. `stop -s NAME` shuts down the kernel, unassigns the endpoint and removes its local session entry. Stopping destroys runtime state. There is no documented VM pause, resume or filesystem snapshot primitive. A user-data archive is a separate application operation and does not prove full rootfs restoration.

The SSH command can auto-create a runtime if the named session is missing, and bare SSH can also allocate when no session exists. Never use SSH as a health check. `run` allocates and normally tears down its runtime, with `--keep` changing that behavior. Avoid `stop --all` and implicit default session selection. Session metadata includes runtime tokens. Protect it as a secret, restrict filesystem permissions and never log its contents or URLs. OAuth uses the native keyring by default. Isolate the CLI state and account from unrelated user sessions.

## Feasibility

A CLI command exit alone cannot prove desktop input, approved transport, persistence, isolation or billing. Remote desktop use remains disabled until the provider confirms the intended use and transport, and the owner authorizes a bounded test. Shared access remains disabled.

## Bounded test protocol

1. Obtain provider clarification for personal desktop use, transport, isolation and the relevant account. Obtain explicit owner approval for the specific test, hardware, maximum spend or compute units, maximum duration and cleanup authority. Verify entitlement and current rates before allocating. If no approved hard bound can be enforced, do not allocate.
2. Install the pinned artifact into an isolated environment after approval. Check its version and help locally. Have the owner complete official CLI authentication separately. Protect state and redact all token-bearing output. Inventory existing sessions without modifying them.
3. Choose a unique test session name and record ownership. Allocate at most one approved runtime. Record its endpoint identity without tokens. On allocation timeout, reconcile the backend before any retry to avoid duplicate allocations. Abort on unexpected ownership, quota or hardware.
4. Run a small harmless marker through explicitly named `exec`. Test only approved transport and synthetic data. Measure actual usage and elapsed time. Do not use SSH as a probe, enable sharing, or launch a desktop until transport approval is established.
5. In a finally/cleanup path, stop only the positively identified test session with `stop -s NAME`. Confirm backend assignment absence via `sessions`, verify the local session is gone, and check usage again. A command timeout or nonzero exit is not proof of release. Reconcile by recorded endpoint and escalate unresolved release to the owner. Never stop unrelated sessions.
6. Report measured usage, cleanup evidence, residual uncertainty and any failed checks. A successful marker does not certify full workstation restoration. No live test has been performed by this inventory.
