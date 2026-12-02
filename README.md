# ThermoSeal — VLSID 2027 Design Contest (Platform 2)

**Challenge-Bound Sensor Authentication with TrustZone-Isolated Real-Time Fault Detection**  
**Target Kit:** Renesas QuickConnect Beginner’s Kit V2.0 (`BGK-RA6E2` / `QC-BEKITPOC2Z`, MCU `R7FA6E2BB3CFM`)  
**Current Stage:** **Pre-hardware handoff in progress**  
**Working Deadline:** `21 Dec 2026, 11:59 PM` (aim to upload `20 Dec`; time zone, early-December START upload rule, and official report template pending confirmation)  
**Last Updated:** `2026-12-01`

---

## Team progress tracker

**Pre-hardware handoff due Sunday, 6 December 2026.** Hardware is expected **Monday, 7 December 2026**. The former 3 December bench session and 6 December physical pilot decision are superseded. The [team tracker and Antigravity checklist](https://github.com/mohamedzayn472/VLSID/issues/1) links all four assignments.

### Done

- [x] **F · Firmware:** Portable C firmware, TSW1 framing, and gateway checks passed on the host. The kit pinout is mapped. [Firmware review](thermoseal/docs/role_f_firmware_review.md)
- [x] **V · Verification:** The Phase 1 host receiver, SQLite verifier and synthetic pilot analyzer are in place. The previous verification run recorded 5/5 tests passing. [Verification suite](verification/) · [Existing run evidence](thermoseal/templates/runs.csv)
- [x] **D · Evidence:** The host isolation harness, comparison runbook, claims register and video shot list are in place. [Isolation runbook](thermoseal/isolation/ISOLATION_TEST_PLAN.md) · [Claims register](thermoseal/templates/claims.csv) · [Video shot list](thermoseal/docs/video_shot_list.md)

### Open for Sunday’s handoff

| Role and owner | Working branch | Acceptance evidence |
| --- | --- | --- |
| **F** · Mohamed Zayn Ismail | [`role/f-firmware`](https://github.com/mohamedzayn472/VLSID/tree/role/f-firmware) | Attach the flat `role_f_blinky` compile log, then separate Secure and Non-secure FSP logs, ELF build IDs and linker maps. Record the exact blocker for each missing build. [#2](https://github.com/mohamedzayn472/VLSID/issues/2) |
| **H** · Name pending | [`role/h-hardware`](https://github.com/mohamedzayn472/VLSID/tree/role/h-hardware) | Update the component register with sources, quantities and NTC part/lot status. Attach the annotated divider and socket diagram and a blank bench worksheet. [#3](https://github.com/mohamedzayn472/VLSID/issues/3) |
| **V** · Shathish K | [`role/v-verification`](https://github.com/mohamedzayn472/VLSID/tree/role/v-verification) | Rerun host preflight twice in fresh directories, confirm the reference digest and freshness verdicts, and report the pytest and synthetic pilot results. [#4](https://github.com/mohamedzayn472/VLSID/issues/4) |
| **D** · Aswin Annamalai M | [`role/d-evidence`](https://github.com/mohamedzayn472/VLSID/tree/role/d-evidence) | Reconcile dated handoff documents with the new schedule, trace a claim to its run ID and checksum, and prepare Monday’s blank evidence handoff. [#5](https://github.com/mohamedzayn472/VLSID/issues/5) |

Each owner links their PR or evidence handoff in their ticket and gives the exact commit for review. Use the issue links for live status. Update this README when an owner, blocker, milestone or verified result changes. D also records the chairs’ guidance when it arrives and updates the roster once H confirms their name. The [contribution log](thermoseal/docs/decision_and_contribution_log.md) tracks the roster.

### Antigravity review

1. Open the linked role ticket and PR or evidence commit. Check the changed paths and acceptance criteria against a clean checkout of the submitted commit.
2. Reproduce applicable checks. Record tool versions, commands, exit statuses and evidence links. Use fresh output directories or databases for independent runs.
3. Record **PASS**, **FAIL** or **BLOCKED** for each criterion and give the owner and next action for each gap. Label evidence **host**, **synthetic**, **target build only** or **pending hardware**. Details and the verdict table are in [issue #1](https://github.com/mohamedzayn472/VLSID/issues/1).

### After hardware arrives

- [ ] **F + D:** Confirm receipt, board revision and lab access. Verify the paired firmware on the kit and record the TrustZone isolation comparison.
- [ ] **F + H:** Run the DAC/ADC loopback, fixed-resistor check and first NTC capture. Verify UART VCOM, provisioning and the Secure alarm when the build is ready.
- [ ] **H + F + V:** Run the physical pilot with at least 3 NTCs and 20 attempted cycles per sensor, including reseating and both sockets. Record within-sensor and between-sensor spread before the go/no-go decision.
- [ ] **F + V + D:** Log the `E1`/`E2` physical controls and `B3` drift/dropout evidence. The 10 December minimum demo is a target, subject to successful bring-up. Schedule `E3` and the two-temperature study after the minimum demo.

The TSW1 tag authenticates the record. The NTC thermal response is the sensor identity signal under study. TMP117 is an optional temperature reference. ThermoSeal hardware results are pending.

---

## Completed So Far

- [x] **Signal processing & wire protocol (`TSW1` v1):** `thermoseal/firmware/window.c` fits `baseline_mohm`, `gain_mohm_per_mw`, and `tau_ms`, gates CUSUM drift updates on `TS_ID_MISMATCH` so impostors do not poison enrolled drift history, and matches the `normal.bin` v1 reference digest (`ecf8958b...`). Full spec in [thermoseal/PROTOCOL_V1.md](thermoseal/PROTOCOL_V1.md).
- [x] **Secure capture & defensive scrubbing:** `thermoseal/firmware/capture.c` scrubs window/health scratch state on all exits and zeroes `secure_frame` on encode/tag failure so zero unauthenticated bytes leave Secure RAM.
- [x] **Portable cryptography & CMSE gateway:** Added pure C11 SHA-256 / HMAC-SHA-256 + constant-time compare ([hmac_sha256.c](thermoseal/firmware/hmac_sha256.c)) and Non-Secure Callable boundary service ([gateway.c](thermoseal/firmware/gateway.c)) with `cmse_check_address_range` support on ARMv8-M Secure builds.
- [x] **Automated host tests & SQLite freshness verifier:** [thermoseal/host/check_firmware.c](thermoseal/host/check_firmware.c), [check_capture.c](thermoseal/host/check_capture.c), [preflight.py](thermoseal/host/preflight.py), [verifier.py](thermoseal/host/verifier.py), and [run_synthetic_controls.py](thermoseal/host/run_synthetic_controls.py).
- [x] **Security review, board handoff & active registers:** Created [thermoseal/SECURITY_REVIEW.md](thermoseal/SECURITY_REVIEW.md) and updated [thermoseal/BOARD_HANDOFF.md](thermoseal/BOARD_HANDOFF.md) plus `thermoseal/templates/{claims.csv,components.csv,runs.csv,implementation_report.md}`.
- [x] **Initial LED Blinky:** The team recorded this standalone check on `2026-11-30`. ThermoSeal bench verification is pending.
- [x] **4-role execution plan & hardware checklists:** Full checklists (market + online conditional parts), drop-in AFE firmware prep, TRNG/`SSD` key provisioning steps, and the original board schedule added to [ThermoSeal_Execution_Plan.md](ThermoSeal_Execution_Plan.md#revised-4-role-execution-addendum-30-nov--10-dec).

---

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
