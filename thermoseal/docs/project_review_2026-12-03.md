# ThermoSeal evidence review · 3 December 2026

The team reviewed the project plan, firmware, host verification, target workspace, build maps, archived board captures, linker diagnostics, backup manifests and both teammate handoffs. The GitHub baseline for the host checks was [`93d03cb`](https://github.com/mohamedzayn472/VLSID/commit/93d03cbd9221daad0770410e6c275d768762716e). The local target workspace has its own build identities. Hardware observations below come from the team’s saved sessions.

## Reproduced on the laptop

| What ran | Observed result |
| --- | --- |
| Standard preflight, two fresh output directories | Both exited 0 with MSYS2 GCC 16.2.0 and Python 3.12.14. Each produced nine synthetic windows. Both 456-byte `normal.bin` files matched SHA-256 `ecf8958bcc905625a316afd60e14a9b2acafb81f7855f23f1b2de566ae93dbea`. The checks cover C/Python wire agreement, HMAC, framing, gateway bounds and freshness across restarts. |
| Role V suite | The standard-library runner executed all five tests and passed. A fresh public fixture passed once and its duplicate was rejected. The suite checked the board-mode fixture-key guard, framing, file receiver, synthetic controls and pilot analysis. Missing socket coverage returned insufficient data. The complete synthetic pilot passed with 60 attempted windows, including one dropout. |
| Authentication handoff | Eleven C test executables and the C-to-Python handoff passed. The fixture validator exercised valid, missing, wrong-hash and unreadable inputs. The simulated Flash test covered 41 interruption points for a 148-byte serialized record in 256-byte slots. The target still needs a compatible storage allocation, provisioning and a real signed frame. |
| Fault-detection handoff | The portable detector compiled with warnings treated as errors and passed its unit tests. [PR #7](https://github.com/mohamedzayn472/VLSID/pull/7) carries this base detector. Its alarm-policy follow-up has separate acceptance criteria below. |
| Frozen synthetic controls | The existing run register links the eight-unit identity and drift fixtures. They exercise analysis and reporting with modeled thermal responses. Physical error rates, alarm thresholds and repeatability require measured windows. [Run register](../templates/runs.csv) |

Both generated manifests matched the [frozen preflight manifest](../evidence/synthetic/preflight-20261130/manifest.json) byte for byte (SHA-256 `b158d50d4165f8658435c5e364590057145f4a78ebad6344af953b10c28a9b1f`). This links the November run `SYN-PRE-20261130` to the December rerun. From the repository root in PowerShell, use a fresh directory and compare both fixture hashes to the digest above.

```powershell
$review = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
.\thermoseal\check.ps1 -OutputDirectory "$review/run1"
.\thermoseal\check.ps1 -OutputDirectory "$review/run2"
Get-FileHash "$review/run1/normal.bin","$review/run2/normal.bin" -Algorithm SHA256
python -B -m unittest discover -s verification/tests -v
```

The two packaged host checks each use `check-host.ps1` at the root of the extracted handoff. The authentication check also accepts `-Python` with the interpreter path. The [artifact index](evidence_index_2026-12-03.csv) identifies both packages by filename, size and SHA-256.

## What the board archive establishes

| Checkpoint | Evidence reviewed | Scope |
| --- | --- | --- |
| Flat and paired builds | Each of `role_f_blinky`, `thermoseal_s` and `thermoseal_ns` has an ELF and linker map. The current Secure and Non-secure ELF/map hashes match all four entries in the December 3 boot-classifier backup manifest. | FSP 6.6.0 and Arm GCC 13.2.1 development baseline. F still owes a reproducible source/configuration handoff and clean build logs. |
| Gateway and selected memory protections | The F04 capture shows 154 calls in the repeated-call checkpoint. The F07 and F08 archives cover the monitor, recovery and selected Secure SRAM/Data Flash observations. | Board-only evidence toward C1. The product capture gateway, analog peripheral attribution and matched flat-versus-TrustZone comparison still need review. A Blinky ELF alone cannot establish B1. |
| Flash retention and fault record | F08 captures include write/readback, a power-loss retention check, persistent record inspection and a later integrity check. | Evidence for the archived test region and firmware. Credential provisioning and the authentication freshness journal require separate acceptance. |
| Fixed partition and reset handling | The Secure map contains fixed partition assertions. Saved linker diagnostics report the expected Flash and SRAM overflow errors. The F08 2C and 2D board captures record the partition checkpoint and controlled software-reset classification. | Linker diagnostics are build evidence. The reset capture covers the recorded case. Characterize additional boot conditions individually. |

The [artifact index](evidence_index_2026-12-03.csv) contains 54 archived screenshot fingerprints, six ELF/map fingerprints, two linker diagnostics and two teammate package fingerprints. Paths are relative to the **team’s local VLSID folder**. The index lets a reviewer check an original with `Get-FileHash -Algorithm SHA256`. A filename alone is insufficient to approve a claim. F and D should attach reviewed extracts and run metadata to the relevant ticket for reviewers who lack the archive.

### Decisions needed before integration

- **F · Secure memory.** The inspected configuration sets `BSP_CFG_STACK_MAIN_BYTES` to `0x400` (1 KiB). The current map places the callable SRAM boundary at `0x20001000` with Secure SRAM starting at `0x20000000`. The capture plan budgets at least 4 KiB for the Secure main stack alone. Reconcile stack, data and fault-monitor storage, then show a link map and measured stack margin under representative capture load.
- **F + authentication teammate · Data Flash.** The 3 December fault-log snapshot reserved 62 × 64-byte slots; the 9 December recovery build uses 58 slots in the 4 KiB Data Flash. The host freshness design uses two 256-byte slots. Agree on an erase-block map for the log, key and persistent state before enabling writes together. Record the provisioning method, restart behavior and layout revision.
- **Fault-detection teammate + F · Secure LED1.** The current [alarm branch](https://github.com/mohamedzayn472/VLSID/tree/3e3a611a77a07c6a2cb35272454dd6fbf3d55f40) and the teammate’s later status report describe different revisions. The reported 698-row result awaits a matching commit and repeatable log. Submit one revision containing the wiring example and build check. Under the proposed policy one Secure output combines the capture alarm and detector latch. Test warning resets the clean streak, an idle tick preserves eligibility, and explicit local clear after three clean samples leaves an active capture alarm asserted. F confirms the policy before integration.
- **Authentication teammate + V · First enrollment.** Open a source PR, link the tested handoff, and document the mapping from clean enrollment windows to `ts_enrollment` (baseline Ω, gain Ω/mW, time constant s). Rehearse an authenticated fresh record with `TS_UNENROLLED` and reject its duplicate. The first real bench build starts unenrolled. Use labeled clean captures for enrollment and separate later windows for evaluation. Message authenticity, physical identity and alarm state each need their own recorded verdict.

## From delivery to a defensible result

| Gate | Owners | Evidence required to advance |
| --- | --- | --- |
| Sunday 6 December · readiness | F, H, V, D | Link each tested commit, build or plan from its [role ticket](https://github.com/mohamedzayn472/VLSID/issues/1). Record blockers and owners. Keep pending measurements blank. |
| Parts receipt and first capture | H + F | Confirm board revision, actual NTC part/lot, quantity, socket IDs, instrument and fixture revision. Record loopback and fixed-resistor readings, settling/noise, then the first labeled NTC trace and SCI0 record. Start a new run for each materially changed setup. |
| Pilot and enrollment | H + F + V | At least three labeled sensors × 20 attempted cycles, reseating and both sockets. Preserve attempts, exclusions, raw traces and ambient conditions. Compare within-sensor variation against between-sensor spread. Document proceed, revise fixture, or stop, with the data behind it. |
| Minimum demo · target 10 December | F + V + D with H on fixture | Save a live window, accepted PC verdict, duplicate rejection, observed Secure alarm and uncut recording. Record sensor enrollment state and both alarm sources. |
| Evaluation and release | All roles, D coordinating | C1/B1 need a matched board comparison. C2/C3 need held-out identification, lot provenance and repeatability. B2 separates message checks from physical identity. B3 needs identical measured traces for threshold/CUSUM comparison. Keep E1/E2 physical counts separate from offline results (plan targets 500 attempts each). E3 follows the demo, E4 is optional. Record limitations, cost, video, report, submission receipt and organizer guidance. [Claim matrix](../templates/claims.csv) · [Execution plan](../../ThermoSeal_Execution_Plan.md) |

## Antigravity sign-off

1. Record the role, exact commit or build hash, claim ID and evidence class: host, synthetic, target build, archived board observation or sensor bench.
2. Run the role’s checks. Save the command, version, exit status and output location. For hardware, record board revision, setup, operator, time zone and attempted denominator.
3. Match a raw file to its digest. Check the observed result against the acceptance criterion. If the artifact or setup is unavailable, mark the criterion **BLOCKED** and name the owner of the missing evidence.
4. Put the result in [the live verdict table](https://github.com/mohamedzayn472/VLSID/issues/1). Use **FAIL** for a reproduced mismatch. Mark **PASS** only for the specific claim the evidence supports.
