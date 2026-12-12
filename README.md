# ThermoSeal · VLSID 2027 Design Contest

ThermoSeal uses the **Renesas BGK-RA6E2** to study whether a thermistor’s response to a controlled heating pulse can identify the bead and reveal faults. The demo firmware drives and samples the NTC, signs each measurement window and controls LED1. The integrated path has passed offline tests. The PC checks the record’s authenticity and freshness. The physical identity claim depends on repeatable measurements from real beads. A TMP117, if used, supplies reference temperature only.

## Team tracker · 12 December 2026

Start with the [current checkpoint and resume guide](thermoseal/docs/PROJECT_STATUS.md). H.2 Gate 6 and H.3 closed on `deploy-1536`. The newer isolated H-017 pair passed its [board-only checkout](thermoseal/docs/h017-first-fixed-resistor-capture/BOARD_ONLY_RESULT.md) and remains installed. The [two-buffer fixed-resistor run](thermoseal/docs/H017_BENCH.md) is next. [Team issue tracker](https://github.com/mohamedzayn472/VLSID/issues/1)

**Demo checkpoint.** Both managed e² studio projects regenerated and clean-built with zero errors and warnings. The offline demo passed simulated capture, signing, UART replay and alarm checks. Keep H-017 installed for the buffered run.

[Demo firmware](thermoseal/demo/) · [Provisioning](thermoseal/demo/PROVISIONING.md) · [Final bench card](thermoseal/demo/BENCH_RUN_CARD.md) · [Rev04 model and print files](thermoseal/exhibit/Rev04/)

**Resume the demo and E2 work:** [bench inventory, filming sequence and host-only implementation handoff](thermoseal/docs/DEMO_AND_E2_RESUME.md). Ten thermistors are team-reported in hand; lot provenance, the first signed capture, and the integrated LED1 demo remain open.

**Prepare both deliverables:** [submission coverage plan](thermoseal/docs/SUBMISSION_COVERAGE.md) maps proposal claims to video evidence, report sections and pending tests.

| Workstream | Completed and verified | Next acceptance check |
| --- | --- | --- |
| Board firmware and recovery (F) | H.2 and H.3 passed. The H-017 diagnostic exported 1,500/1,500 pairs at 20 ms with the fixture disconnected. | Help H verify the pinned build and collect one buffered run. Review #8 storage allocation, reconcile the isolated build with the live workspace, then requalify the integrated signer and alarm. [#2](https://github.com/mohamedzayn472/VLSID/issues/2) |
| Portable firmware and PC verification (V) | Two clean host preflights produced the frozen TSW1 digest; all 13 PC tests passed, including the simulator trials and serial regressions. | Capture a real signed SCI0 window, verify freshness/replay, then perform enrollment and the held-out pilot. [#4](https://github.com/mohamedzayn472/VLSID/issues/4) |
| Measurement authentication | The recovered tested source and host logs are published for review in [PR #15](https://github.com/mohamedzayn472/VLSID/pull/15); [PR #14](https://github.com/mohamedzayn472/VLSID/pull/14) is the docs companion. | Review verifier/enrollment integration and non-overlapping target storage. Source publication is not a target integration result. [#8](https://github.com/mohamedzayn472/VLSID/issues/8) |
| Fault detection and alarm | Portable detector/alarm-clear host rehearsal recorded 665 synthetic observations. | Reconcile the detector revision and prove the combined Secure LED1 policy on the actual fixture. [#9](https://github.com/mohamedzayn472/VLSID/issues/9) |
| Analog fixture and sensor study (H) | Preliminary NTC observations and an earlier manual divider baseline are reported. H-017 has a two-buffer run card and individually measured 4,720 Ω / 4,740 Ω resistors. | Confirm MCP6002 installation and pin mapping, measure reference and both buffered voltages, then return one buffered capture for resistance comparison. [#3](https://github.com/mohamedzayn472/VLSID/issues/3) |
| Evidence and submission (D) | Run and claims registers, comparison plan, report outline and video shot list exist. | Link each result to the correct build/run; confirm upload instructions with the team and prepare the report and video. [#5](https://github.com/mohamedzayn472/VLSID/issues/5) |

### Workstream owners

| Owner | Branch | Responsibility |
| --- | --- | --- |
| F · Mohamed Zayn Ismail | [role/f-firmware](https://github.com/mohamedzayn472/VLSID/tree/role/f-firmware) | Reproducible build handoff, memory budget and integration order for authentication, detection and UART. [#2](https://github.com/mohamedzayn472/VLSID/issues/2) |
| H · Rohan Kishore P | [role/h-hardware](https://github.com/mohamedzayn472/VLSID/tree/role/h-hardware) | Parts status, sourced socket diagram and blank bench worksheet. Record quantities and measurements on receipt. [#3](https://github.com/mohamedzayn472/VLSID/issues/3) |
| V · Shathish K | [role/v-verification](https://github.com/mohamedzayn472/VLSID/tree/role/v-verification) | Host verification record, enrollment worksheet, pilot rehearsal and fresh/duplicate verdicts. [#4](https://github.com/mohamedzayn472/VLSID/issues/4) |
| D · Aswin Annamalai M | [role/d-evidence](https://github.com/mohamedzayn472/VLSID/tree/role/d-evidence) | Trace claims to evidence, prepare the bench run sheet and record outstanding organizer decisions. [#5](https://github.com/mohamedzayn472/VLSID/issues/5) |

### Bench and submission milestones

1. **H-017 buffered control.** H confirms MCP6002 installation and measures the supply, ADC reference and both buffer outputs at DAC codes 1200 and 3200. H and F collect the original UART/CSV/metadata/logs. V compares settled resistance against the DMM reading and D records the evidence. [Bench sheet](thermoseal/docs/h017-first-fixed-resistor-capture/BENCH_SHEET.md)
2. **First signed capture and physical pilot.** Start the first labeled NTC recording unenrolled, verify a fresh signed SCI0 window and reject its duplicate. V builds the first real profile from accepted enrollment windows, then scores held-out windows. Attempt at least 20 cycles per bead on three or more labeled beads, including reseating and both sockets.
3. **Integrated demo.** Capture a live thermal window, verify it on the PC, reject its duplicate, and record the Secure LED1 response to a controlled fault. D saves an uncut take with the run ID. The 10 December internal target is historical. Integrated demo acceptance remains open.
4. **After the minimum demo.** Complete the physical controls, drift comparison and eight-bead, two-lot study at two temperatures as materials and time allow. Record attempted denominators and deferred comparisons. The working upload target is **20 December**, ahead of the team’s recorded **21 December, 11:59 PM** deadline. D is tracking the time zone, early START upload requirement and report template.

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
# Sync latest team changes
git pull --rebase origin main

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
