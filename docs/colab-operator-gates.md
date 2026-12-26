# Colab operator gates

Keep live consumer Colab disabled until Google clarifies the intended personal desktop workflow and the operator approves a bounded paid trial. The native control panel can run independently. Shared access remains disabled.

| Gate | Evidence required | Status |
| --- | --- | --- |
| C0 permitted use | Google clarification for a single owner using a browser desktop over the proposed fixed destination transport | Open. FAQ removes the free tier restriction on remote desktops with a paid plan and positive compute balance. It prohibits unrelated web services, remote proxies and policy circumvention. Additional Terms prohibit unauthorized access and third party access. |
| C1 entitlement and budget | Owner verifies current paid entitlement and positive balance, separately authorizes official CLI access, trial duration and maximum spend | Deployment-specific. Confirm current authorization and balance for each installation. |
| C2 capability | Authorized trial demonstrates isolated desktop input, fixed destination transport, persistence and restore, graceful disconnect and clean stop | Open. Official CLI documents SSH over WebSocket and an SSH ProxyCommand. See the private CPU trial below. Further input and failure testing remains open. |
| G5 release | Record trial evidence, costs and cleanup; review isolation and remaining restrictions | Open pending deployment-specific authorization and acceptance review. |

## Questions for Google

1. May one paid Colab account holder use a browser based Linux desktop for personal development, with no third party access, while maintaining a positive compute balance?
2. Is a local gateway that relays only desktop input and display to a fixed runtime endpoint permitted under the FAQ restriction on remote proxies and unrelated web services?
3. Does the official Colab CLI SSH endpoint support and authorize local forwarding to a loopback desktop port? If not, what supported transport should be used?
4. Are there restrictions on saving and restoring the user's desktop state or on runtime lifecycle automation for this personal workflow?

## Operator acceptance

After C0 and C1 are satisfied, record the approved transport, spending cap, deadline and cleanup owner before starting a trial. Check authentication and fixed destination enforcement, verify visible input and display, snapshot only the explicitly selected workspace folder, and record its manifest. Save state and restore into a fresh runtime, then exercise graceful disconnect, stop the runtime and confirm resource release. Record measured spend and any failed checks. A helper test over files and directories is not evidence of Drive save/restore. Disable the adapter if an approved transport or required recovery capability is unavailable.

## Sources

- [Colab FAQ](https://research.google.com/colaboratory/faq.html)
- [Colab Additional Terms](https://research.google.com/colaboratory/intl/en-GB/tos_v6.html)
- [Google Colab CLI SSH documentation](https://github.com/googlecolab/google-colab-cli/blob/main/docs/06_ssh_access.md)
- [Colab local runtimes](https://research.google.com/colaboratory/local-runtimes.html) explains forwarding to a user controlled runtime.

## Trial record

Complete this record before creating any runtime. Store account-specific evidence privately.

- Google support case reference and approved transport, including permitted destinations and isolation constraints.
- Verified paid entitlement and positive compute balance, approved compute-unit cap, maximum wall-clock duration and operator responsible for stopping the runtime.
- Pinned official CLI version and an explicit, uniquely named disposable CPU session. Avoid commands that implicitly create a runtime while checking connectivity.
- A synthetic workspace with a known file manifest, an independently verified encrypted backup and a recorded recovery key.
- Acceptance evidence for browser display and input, save verification, fresh-runtime restore and final runtime termination. Record any second runtime required for restore separately and include it in the approved total budget.

## Daily spending limit

A daily compute-unit limit requires reliable usage data, persisted across gateway restarts, and a conservative reservation for active runtimes. Before starting a trial under a hard limit, verify that the official interfaces expose enough information to stop before the cap, accounting for metering delay and shutdown time. A hard-cap implementation would need to block new sessions on missing or stale data. The current meter is informational. An owner-approved increase applies explicitly to the current budget period and must be recorded. Never increase the limit automatically.


## Private CPU trial through the web app

An owner-authenticated Chrome session created and renamed a CPU profile, and launched XFCE through the embedded viewer.
Save & stop verified an encrypted Drive upload and stopped the runtime. Starting
the same profile again allocated a different generation, downloaded the backup,
verified the restore and opened a second connected viewer. The second save and
stop succeeded and the test profile was archived. The interval from each start
request to the subsequent stop request was 91 and 101 seconds respectively.
These intervals include browser interaction and are not service guarantees.

A separate isolated CPU trial verified SHA-256 readback of three synthetic files
including an empty file and nested binary data. The browser trial did not type
these files into the desktop. GPU behavior, metered cost, loss of the host,
browser-disconnect cleanup and complete desktop state recovery remain unverified.
These results are technical evidence only. They do not authorize other
deployments or close the release gate.
