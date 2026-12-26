# Architecture

Apsis serves one owner on one trusted computer. The host runs the control panel and manages secrets. The Linux desktop runs in the owner's Colab assignment. The browser never receives Google client secrets, a broker token or an SSH private key.

```mermaid
flowchart LR
  B[Browser] <-->|HTTPS and WSS| A[FastAPI on localhost]
  A --> P[(PostgreSQL socket)]
  P <--> W[Worker]
  W --> C[Companion]
  A <-->|Fixed desktop relay| C
  C <-->|Official CLI and SSH| R[Colab XFCE desktop]
  C <-->|Encrypted home archives| D[Google Drive]
```

## Ownership

| Path | Responsibility |
| --- | --- |
| apps/web | React library, owner login, progress, noVNC and save management |
| services/control | Cookie authentication, OIDC, request validation, operation queue and static assets |
| services/controller | Worker lease, runtime reconciliation, save commitment and removal |
| services/gateway | Single-viewer WebSocket relay bound to a computer generation |
| providers/colab | Companion, named assignments, SSH transport, bootstrap, metering and home transfer |
| services/snapshot_storage | Drive authorization and verified transfers |
| infra | Native startup, macOS shortcut and receipt-based recovery |
| packages/contracts | API description and generated schema |

## Lifecycle

A computer is a persistent record with a hardware preference. A start request allocates a new generation. Its worker first creates a named assignment, installs the base desktop and restores a selected save before opening the viewer. Desktop tickets are single-use and tied to the owner session. Keep one API replica. Closing the tab leaves compute running.

A snapshot captures eligible files, compresses and encrypts them, and checks the uploaded bytes by reading them back. A successful Drive receipt and database record identify the recovery point. Save and stop waits for commitment before releasing the assignment. Temporary sessions require explicit discard. Deleting a saved version first detaches it from future launches, then the worker removes the storage object. Failed deletions stay visible for retry.

The default profile retains the identifier `local` for API compatibility. It provisions Colab like every other profile. The database only listens on a private Unix socket. No container engine, VM or local desktop image participates.

## Engineering roadmap

1. Repeat clean installation on Linux and a second Mac, including certificate renewal and host loss recovery.
2. Exercise large profiles, interrupted transfers, simulated API failures and GPU relaunch with approved compute.
3. Complete dependency and licence review, independent security review and provider clearance before release.
