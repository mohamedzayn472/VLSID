# Project review · 7 December 2026

The BGK-RA6E2 has board-only evidence, the PC software has repeatable host results, and the alarm implementation has a published synthetic run. The full physical chain still needs one traceable run from excitation through SCI0 to the verifier and LED1. The delivery estimate was today. Receipt, bead identity performance and submission remain open.

## What the repository establishes

Reviewed default branch `main` at [a1e56b689cf81e5c99c88e8785b7740fb573fe47](https://github.com/mohamedzayn472/VLSID/commit/a1e56b689cf81e5c99c88e8785b7740fb573fe47). The tree contains board design references, portable C modules, host and verification programs, synthetic evidence, templates and integration notes. The board evidence index identifies locally held artifacts by checksum. A hash in the index does not make the artifact publicly available.

| Evidence class | Finding | Source |
|---|---|---|
| Host | Two preflights reproduced the frozen digest. Five verifier/pilot tests passed. The authentication package passed eleven C tests and a C-to-Python challenge handoff including RFC 4231 checks. | [December 3 review](project_review_2026-12-03.md), [protocol](../PROTOCOL_V1.md) |
| Synthetic | Pilot counted 60 attempts including one dropout. Generated identity, fixed-resistor and drift controls exercise the analysis. Forty-one simulated interruptions cover the authentication storage model. | [Review](project_review_2026-12-03.md), [run register](../templates/runs.csv) |
| Synthetic | At tested source `785a9dc`, warnings broke the clean streak, ordinary ticks preserved eligibility, and eligible local clear released the detector latch. Capture kept LED1 demand asserted. All five fresh records passed and all five duplicates were rejected. | [Policy run and verdicts](../evidence/synthetic_fault_detection/alarm_policy_run/) |
| Board, indexed | Board bring-up and selected gateway, protection, retention and controlled-reset observations have historical records. Coverage is limited to the recorded configurations. | [Evidence index](evidence_index_2026-12-03.csv), [historical review](project_review_2026-12-03.md) |
| Board, owner-reported local | F reports PASS for F08.10D retention, F08.10E.4 memory expansion, F08.10E.2B controlled reset and F08.10E.7B retained lifecycle. Detailed current acceptance evidence remains local. | Mohamed’s 7 December status recorded here |
| Build and diagnostics, owner-reported local | 7C.3 built with zero errors and warnings. F reports boot self-test, boot classification readiness, CRC/matching checks and persistent log scanning. Integrated recovery authorization and robustness remain open. | Mohamed’s 7 December status recorded here |

## Repository and ownership reconciliation

PRs [6](https://github.com/mohamedzayn472/VLSID/pull/6), [7](https://github.com/mohamedzayn472/VLSID/pull/7), [10](https://github.com/mohamedzayn472/VLSID/pull/10), [11](https://github.com/mohamedzayn472/VLSID/pull/11) and [12](https://github.com/mohamedzayn472/VLSID/pull/12) merged. They cover the README tracker, portable detector checks, December evidence and bench documents, Rohan’s ownership, and alarm recovery respectively. No open PR or active GitHub milestone appeared at the baseline. Issues 1–5, 8 and 9 remained open.

Eleven branch heads were listed. These were main, four historical role branches (F/H/V/D), five codex branches (README tracker, December status, hardware owner, detector preflight and alarm recovery), and the fault-detector handoff branch. The four role heads remain at `abe5330`. The reported authentication branch `feature/auth-handoff-final` was absent. The reported revision `56c8f98` is not established as a published handoff. Merged alarm work is on main.

Mohamed owns integration, Rohan owns the bench, and the authentication teammate coordinates authentication and verification preparation. The historical V ticket names Shathish K and D names Aswin Annamalai M. The current three-person plan distributes evidence duties across the operators. Those historical names establish neither the unnamed teammate’s identity nor a change to registered authorship.

## Decisions, risks and release

F approved the 7C.2 architecture in principle, including retained record v1, 64-byte SRAM metadata, controlled recovery, a permanent replay journal and reduced fault-log capacity. Preserve the existing Flash test pattern, reserved block and synthetic committed record. Exact allocation awaits F approval. The host-tested 148-byte serialized state uses two 256-byte slots. Measurement authentication does not implement recovery authorization. The storage contract must cover durable consumption, provisioning ownership, interruption and reboot before any target allocation.

The first bench build starts unenrolled. Weak heating, poor settling, uncertain lots or high within-bead variance could invalidate an identity claim. A late signed frame, unresolved storage ownership or insufficient stack margin could prevent the integrated demo. Log these limitations even if the team can demonstrate transport and detection separately.

The organizer announced **21 December 2026** as the extended final date. The team’s acceptance record says 11:59 PM. The cutoff zone, early upload applicability and final report/video specifications await entry-specific confirmation. The public call still shows the earlier dates. Aim to upload by 20 December. [Organizer announcement](https://in.linkedin.com/company/vlsidcon) · [Public call](https://vlsid.org/call-for-design-contest/) · [Clarification record](chairs_clarification_email.md)

Follow the [master tracker](MASTER_PROGRESS_TRACKER.md) for owners, dependencies and exit criteria. Next review is **10 December**, or earlier on receipt of a real signed frame. Bring the receipt log, electrical baseline, auth source reference, fresh/duplicate verdicts and first unresolved integration dependency.
