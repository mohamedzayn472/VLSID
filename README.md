# ThermoSeal · VLSID 2027 Design Contest

## R22 enclosure and dashboard · 19 December 2026

The team reports the circuit assembled and undergoing a final recheck. Zero PCB soldering and the printed base fit are pending. The [offline dashboard](rev05/cinema/Cinema.html) now shows R22 in exterior, service and exploded views. Download the HTML and open it locally. The nine H017 recordings remain unchanged. They predate this enclosure.

[Print files and fit checks](hardware/R22/README.md) · [Full-size A4 drawings](hardware/R22/R22-dimensioned-sketch.pdf) · [Dashboard setup](rev05/README.md)

![R22 inspection dashboard](rev05/cinema/Exterior.png)

## Previous handoff · 15 December 2026


**15 December 2026 · [Start here to resume on another account](RESUME.md)**

ThermoSeal studies how a thermistor responds to controlled excitation on the Renesas BGK-RA6E2. H017 Stage 3A captured nine thermistor cycles. H018 integration is assigned to the firmware teammate and remains offline. N03 was last reported installed. Preserve the current fixture.

[Dashboard and setup](rev05/README.md) · [Historical tour](rev05/cinema/Tour.mp4) · [Measured results](rev05/stage3a/results.csv) · [Hardware](rev05/stage3a/hardware/Assembly.md) · [Ten-minute script](rev05/stage3a/media/Script.pdf) · [H018 proposal](thermoseal/docs/H018_MIGRATION.md)



## Team tracker · 15 December 2026

| Workstream | Verified or reported | Next step |
|---|---|---|
| H017 measurements | 13,500 paired samples from three probes. The archive passed the original integrity review. | Resolve high excitation, return instability, ambient conditions and recovery. |
| Identification | Low-mean nearest centroid predicted 9/9 held-out cycles of three known probes. | Test independent sessions and remounts. No enrollment or authentication threshold has been established. |
| H018 firmware | The December 12 demo rebuilt byte-identically without the private provider. Rev 2 compiled separately. | Review the teammate's offline port, telemetry contract, storage ownership and rollback before any write. |
| Dashboard and PC | Offline cinema preview with model inspection, recorded traces, CSV and diagnostics. [Host verifier](verification/) and [demo sources](thermoseal/demo/) are separate. | Confirm the design. Verify the first signed on-board capture, duplicate rejection and alarm when authorized. |
| Hardware and filming | Updated carrier drawings, CAD, printable parts and recorded demonstration plan. | Confirm the buffer, dry fit the case and rehearse the [cinema inserts](rev05/FILMING.md). |

Check the [project ledger](thermoseal/docs/PROJECT_STATUS.md) for past gates and the [submission plan](thermoseal/docs/SUBMISSION_COVERAGE.md) for report requirements. The earlier Rev04 and December 12 bench instructions are historical.

### Workstream owners

| Owner | Branch | Responsibility |
| --- | --- | --- |
| F · Mohamed Zayn Ismail | [role/f-firmware](https://github.com/mohamedzayn472/VLSID/tree/role/f-firmware) | Reproducible build handoff, memory budget and integration order for authentication, detection and UART. [#2](https://github.com/mohamedzayn472/VLSID/issues/2) |
| H · Rohan Kishore P | [role/h-hardware](https://github.com/mohamedzayn472/VLSID/tree/role/h-hardware) | Parts status, sourced socket diagram and blank bench worksheet. Record quantities and measurements on receipt. [#3](https://github.com/mohamedzayn472/VLSID/issues/3) |
| V · Shathish K | [role/v-verification](https://github.com/mohamedzayn472/VLSID/tree/role/v-verification) | Host verification record, enrollment worksheet, pilot rehearsal and fresh/duplicate verdicts. [#4](https://github.com/mohamedzayn472/VLSID/issues/4) |
| D · Aswin Annamalai M | [role/d-evidence](https://github.com/mohamedzayn472/VLSID/tree/role/d-evidence) | Trace claims to evidence, prepare the bench run sheet and record outstanding organizer decisions. [#5](https://github.com/mohamedzayn472/VLSID/issues/5) |

### Bench and submission milestones

Follow the ordered [next actions and release gates](RESUME.md#what-to-do-next). Keep the archive, host tests and physical runs separate. No hardware changes or provisioning are approved at this checkpoint.

### Antigravity verification

Review the exact commit in the owner’s ticket. Reproduce host checks with fresh outputs, compare the hashes, and trace board observations to the matching artifact. Record **PASS**, **FAIL** or **BLOCKED** for each criterion, together with the evidence type, owner and next action. Record the first sensor profile, live UART, integrated alarm and thermal performance under their own physical run IDs. [Review commands and acceptance criteria](thermoseal/docs/project_review_2026-12-03.md) · [Verdict table](https://github.com/mohamedzayn472/VLSID/issues/1)

## Daily 10-Minute Handoff Template

When a change affects team ownership, setup, run commands, evidence, blockers or milestones, update the relevant README section in the same change. Use the **Progress Log** for verified milestones and label evidence as host-only, synthetic or board-measured.

Copy this handoff into the team chat:

```markdown
### Daily Handoff — YYYY-MM-DD (HH:MM)
- **Latest working build:** `<git commit / FSP build ID>`
- **Latest raw run:** `<run_id>` | `<path>` | SHA-256 `<first-12-hex>` | Outcome: `<PASS/FAIL + denominator>`
- **Board owner now → next slot:** `<Owner>` until `<time>` → handoff to `<Next Owner>` at `<time>`
- **Done today (F / H / V / D):** F: ... | H: ... | V: ... | D: ...
- **Top blocker & owner:** `<exact issue + single owner>`
- **Next 24h decision / check:** `<single check before next slot>`
```

---

## Quick Commands & Repository Map

```powershell
# Check the working tree before syncing. Preserve any local edits.
git status --short --branch
python rev05/check_recordings.py

# Run full C + Python preflight suite (GCC 11+ & Python 3.8+ required)
.\thermoseal\check.ps1

# Generate and score synthetic 8-unit & CUSUM controls (new directory each run)
python -B .\thermoseal\host\run_synthetic_controls.py --output .\thermoseal\evidence\synthetic\controls-check
```

| Path | Purpose |
| --- | --- |
| [ThermoSeal_Execution_Plan.md](ThermoSeal_Execution_Plan.md) | Original schedule and technical planning. Use the tracker above for current dates. |
| [thermoseal/BOARD_HANDOFF.md](thermoseal/BOARD_HANDOFF.md) | FSP `6.6.0` (`e² studio 2026-07` / `GCC 13.2.1.arm-13-7`) setup, schematic-verified pin/jumper/clock table, and bench checks 1–3 |
| [thermoseal/PROTOCOL_V1.md](thermoseal/PROTOCOL_V1.md) | Frozen `TSW1` wire format, scaling, `normal.bin` reference trace, and SQLite freshness contract |
| [thermoseal/SECURITY_REVIEW.md](thermoseal/SECURITY_REVIEW.md) | TrustZone resource permission matrix, CMSE bounds review, and `B1–B3` / `E1–E4` status |
| [thermoseal/README.md](thermoseal/README.md) | Laptop preflight, `verifier.py`, and `identity.py` usage |
| [verification/](verification/) | Role `V` `TSW1` serial receiver, SQLite logger, unattended `E1`/`E2` runner, 3-feature Pilot Gate analyzer, GUI/CLI & `tests/` |
| [thermoseal/isolation/](thermoseal/isolation/) | Role `D` `C1`/`B1` Non-secure isolation attack harness (`isolation_test.{h,c}`, `check_isolation.c`, `ISOLATION_TEST_PLAN.md`) |
| [thermoseal/docs/](thermoseal/docs/) | [Team roster and decisions](thermoseal/docs/decision_and_contribution_log.md), [Original board-session handoff](thermoseal/docs/board_session_handoff.md), [Role F firmware review](thermoseal/docs/role_f_firmware_review.md), and video shot list |
| [thermoseal/templates/](thermoseal/templates/) | Active registers (`claims.csv`, `components.csv`, `runs.csv`, `identity.csv`, `implementation_report.md`) |
| [VLSID_Report.pdf](VLSID_Report.pdf) | Accepted 2-page VLSID 2027 proposal |
| `QuickConnect Beginner's Kit PCB Design Files/` | Kit Altium schematics, PDFs (`QC Beginner Kit_SCH-20240416.pdf`), and BOM (`QC Beginner Kit_BOM.csv`) |

---

## Progress Log

- **2026-12-15.** Published the Stage 3A derived measurements, Rev05 cinema preview, carrier, CAD, script and offline H018 handoff. [Resume and verification guide](RESUME.md)

- **2026-12-12.** Verified the managed demo builds, scoped alarm clearing to the active probe, fixed UART retry and capture handling, and added expected-challenge checks to the bench command. [Audit follow-up](thermoseal/docs/NEON_AUDIT_FOLLOWUP.md)
- **2026-12-10.** Completed H.2 Gate 6 and H.3 recovery closeout. Passed one H-017 board-only capture with both images and all 11 checked regions verified afterward. Prepared the corrected two-buffer handoff for the next physical run. [Project checkpoint](thermoseal/docs/PROJECT_STATUS.md)

- **2026-12-08.** Archived 7F event-1 target PASS; isolated Item 6 reproduced the accepted Secure readback using the ordered relink.

- **2026-12-03.** Rechecked the host baseline and both teammate packages, indexed the board archive and matched the latest paired build to its backup. See the [December evidence review](thermoseal/docs/project_review_2026-12-03.md).

- **`2026-12-01` (Team tracker):** Published role assignments, branch links and the Antigravity review checklist. The software handoff is due 6 December. Hardware is expected 7 December. [Team tracker](https://github.com/mohamedzayn472/VLSID/issues/1)

- **`2026-11-30` (AM):** Completed pre-hardware host C/Python implementation (`capture.c` scrubbing, `hmac_sha256.c`, `gateway.c`, `check_firmware.c`, `run_synthetic_controls.py`), verified all native checks & synthetic evidence (`SYN-PRE-20261130`, `SYN-CTL-V1`), mapped `BGK-RA6E2` pins/jumpers/clocks from schematic & BOM, and pushed baseline to `github.com/mohamedzayn472/VLSID`.
- **`2026-11-30` (Midday):** **LED Blinky verified on `BGK-RA6E2` hardware.** Froze 4-role split (`F/H/V/D`), `30 Nov – 10 Dec` single-board schedule, market + online-order hardware lists (`4–5 Dec` ETA), configurable AFE firmware prep, `SSD` TRNG key provisioning protocol, and `E3` deferral plan in [ThermoSeal_Execution_Plan.md](ThermoSeal_Execution_Plan.md#revised-4-role-execution-addendum-30-nov--10-dec).
- **`2026-11-30` (Role `D` Phase 1):** Completed no-board deliverables — portable `C1`/`B1` isolation harness ([thermoseal/isolation/](thermoseal/isolation/), integrated into `check.ps1`, host-tested `5/5 B1 exposed` + `13/13 C1 blocked` + RAZ-WI), chairs clarification email draft, video shot list, and decision/contribution log ([thermoseal/docs/](thermoseal/docs/)). The original board slot was later superseded.
- **`2026-11-30` (Audit Fixes):** Fixed `PROTOCOL_V1.md` `normal.bin` header hex trace (`a3 97 98 00`), added `ns_out_len` alignment check in `gateway.c` + misaligned pointer test in `check_firmware.c`, added `TS_ISO_NSC_SEC_LEN_PTR` + RAZ-WI handling in `isolation_test.c`, and synced `implementation_report.md`.
- **`2026-11-30` (Role `V` Phase 1):** Completed no-board `TSW1` verification & Pilot Gate suite under [verification/](verification/) (serial VCOM receiver, SQLite logger wrapping `thermoseal/host/verifier.py`, C-backed `window.c` simulator, unattended `E1`/`E2` attack runner, 3-feature Pilot Gate + socket-swap analyzer, GUI/CLI, and `5/5` tests passing). Ready for `SCI0` board integration.
- **`2026-11-30` (Team handoff):** Recorded the team role assignments and prepared the evidence checklist for the original board session. The paired target build and physical C1/B1 results are pending. [Board-session handoff](thermoseal/docs/board_session_handoff.md)

- **`2026-11-30` (Role F review):** Reviewed the teammate’s ZIP and added the Non-secure TSW1 UART framer. The host preflight checks framing at both length limits. The paired FSP build and board measurements remain pending. [Firmware review](thermoseal/docs/role_f_firmware_review.md)

- **`2026-12-02` (Fault-detector handoff):** Opened `feature/fault-detector-alarm-handoff` from PR #7 head `a26cff2`. Added a proposed alarm policy, a Secure-application adapter that owns the single `ts_fd_state`, a compile-checked wiring file, and a host dry run with a five-case scenario table. Detector and TSW1 v1 unchanged; policy **not approved** and **not wired**. [Firmware handoff](thermoseal/docs/FAULT_DETECTOR_FIRMWARE_HANDOFF.md) · [Alarm policy proposal](thermoseal/docs/ALARM_POLICY_PROPOSAL.md) · [Host/synthetic dry run](thermoseal/docs/ALARM_POLICY_DRY_RUN.md)

> **Team Git Hygiene:** Never commit live device keys (`*.key`, `*.pem`), runtime SQLite databases (`*.sqlite`), `.env`, or private organizer emails (`.gitignore` already excludes common patterns). Always pull before starting a bench/firmware session and append a short line to the **Progress Log** when pushing milestones.
