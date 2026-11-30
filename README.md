# ThermoSeal — VLSID 2027 Design Contest (Platform 2)

**Challenge-Bound Sensor Authentication with TrustZone-Isolated Real-Time Fault Detection**  
**Target Kit:** Renesas QuickConnect Beginner’s Kit V2.0 (`BGK-RA6E2` / `QC-BEKITPOC2Z`, MCU `R7FA6E2BB3CFM`)  
**Current Stage:** **Board Blinky Verified — Paired TrustZone Build & Pilot Prep Active**  
**Working Deadline:** `21 Dec 2026, 11:59 PM` (aim to upload `20 Dec`; time zone, early-December START upload rule, and official report template pending confirmation)  
**Last Updated:** `2026-11-30`

---

## Status Snapshot

| Area | Status | Evidence / Notes |
| --- | --- | --- |
| Portable C11 firmware (`window.c`, `capture.c`, `hmac_sha256.c`, `gateway.c`) | **Done (Host-verified)** | Zeroization on exit/error, RFC 4231 HMAC-SHA-256 (`7/7`), CMSE/NSC pointer & capacity checks, identity-gated CUSUM |
| Native host preflight & verifier (`check.ps1`, `verifier.py`, `identity.py`) | **Done (Passing)** | `gcc 16.2.0` (`-std=c11 -O2 -Wall -Wextra -Werror`) + Python `3.12.14`; `normal.bin` SHA-256 `ecf8958bcc905625a316afd60e14a9b2acafb81f7855f23f1b2de566ae93dbea` |
| Synthetic controls (`SYN-PRE-20261130`, `SYN-CTL-V1`) | **Done (Software only)** | 8-unit synthetic pipeline, `+10 Ω/step` CUSUM vs. fixed threshold, `1,000`-window check (`11/1000` uncalibrated toy FA) — no physical claims |
| Schematic & BOM pinout mapping (`BGK-RA6E2`) | **Done** | Verified from `QC Beginner Kit_SCH-20240416.pdf` & `QC Beginner Kit_BOM.csv`; documented in `thermoseal/BOARD_HANDOFF.md` |
| Initial board bring-up (**LED Blinky**) | **Done (Board-verified)** | LED Blinky passed on `BGK-RA6E2` (confirms `F`'s toolchain, USB data cable, J-Link OB, and `HOCO` clock setup) |
| Team roles and board schedule | **H owner name pending** | **F** Mohamed Zayn Ismail · **H** teammate name pending · **V** Shathish K · **D** Aswin Annamalai M. [Contribution log](thermoseal/docs/decision_and_contribution_log.md) · [Execution plan](ThermoSeal_Execution_Plan.md) |
| Target RA6E2 FSP `6.6.0` build and board integration | **Pending target verification (`F`)** | UART framing verified on the host. Generated Secure and Non-secure builds, SCI0 VCOM, Data Flash/TRNG and analog capture still need target evidence. [Role F firmware review](thermoseal/docs/role_f_firmware_review.md) |
| NTC order code/lots, market parts & conditioning order | **Pending (`H`)** | Market trip + online order (`4–5 Dec` ETA) active today; confirm in-hand NTC part code & lots (`N01–N08`) |
| Pilot Gate (`6 Dec`), Minimum Demo (`10 Dec`) & Evaluation (`C1–C3`, `B1–B3`, `E1–E4`) | **Pending Bench** | Pilot: `3` sensors × `20` cycles + reseat + socket swap (`S-A`/`S-B`); Demo: `10 Dec`; `E3` only after `10 Dec` |

---

## Completed So Far

- [x] **Signal processing & wire protocol (`TSW1` v1):** `thermoseal/firmware/window.c` fits `baseline_mohm`, `gain_mohm_per_mw`, and `tau_ms`, gates CUSUM drift updates on `TS_ID_MISMATCH` so impostors do not poison enrolled drift history, and matches the `normal.bin` v1 reference digest (`ecf8958b...`). Full spec in [thermoseal/PROTOCOL_V1.md](thermoseal/PROTOCOL_V1.md).
- [x] **Secure capture & defensive scrubbing:** `thermoseal/firmware/capture.c` scrubs window/health scratch state on all exits and zeroes `secure_frame` on encode/tag failure so zero unauthenticated bytes leave Secure RAM.
- [x] **Portable cryptography & CMSE gateway:** Added pure C11 SHA-256 / HMAC-SHA-256 + constant-time compare ([hmac_sha256.c](thermoseal/firmware/hmac_sha256.c)) and Non-Secure Callable boundary service ([gateway.c](thermoseal/firmware/gateway.c)) with `cmse_check_address_range` support on ARMv8-M Secure builds.
- [x] **Automated host tests & SQLite freshness verifier:** [thermoseal/host/check_firmware.c](thermoseal/host/check_firmware.c), [check_capture.c](thermoseal/host/check_capture.c), [preflight.py](thermoseal/host/preflight.py), [verifier.py](thermoseal/host/verifier.py), and [run_synthetic_controls.py](thermoseal/host/run_synthetic_controls.py).
- [x] **Security review, board handoff & active registers:** Created [thermoseal/SECURITY_REVIEW.md](thermoseal/SECURITY_REVIEW.md) and updated [thermoseal/BOARD_HANDOFF.md](thermoseal/BOARD_HANDOFF.md) plus `thermoseal/templates/{claims.csv,components.csv,runs.csv,implementation_report.md}`.
- [x] **First board check — LED Blinky on `BGK-RA6E2`:** Confirmed working on hardware (`2026-11-30`).
- [x] **4-role execution plan & hardware checklists:** Full checklists (market + online conditional parts), drop-in AFE firmware prep, TRNG/`SSD` key provisioning steps, and `30 Nov – 10 Dec` board schedule added to [ThermoSeal_Execution_Plan.md](ThermoSeal_Execution_Plan.md#revised-4-role-execution-addendum-30-nov--10-dec).

---

## What Needs To Be Done Next (`30 Nov – 10 Dec` — Single-Board Schedule)

There is **one `BGK-RA6E2` board**; only the scheduled board owner holds hardware while the other 3 teammates work in parallel. Full checklists & technical notes are in [ThermoSeal_Execution_Plan.md](ThermoSeal_Execution_Plan.md#revised-4-role-execution-addendum-30-nov--10-dec).

### Immediate Parallel Work (`30 Nov – 2 Dec`)
- [ ] **F (HAS BOARD):** UART VCOM (`P411`/`P410` -> `J8`), paired TrustZone Secure + Non-secure bare-metal FSP `6.6.0` build (`e² studio 2026-07`, `GCC 13.2.1.arm-13-7`, internal `HOCO`, `>= 4 KB` Secure stack, only `window.c`/`capture.c`/`hmac_sha256.c`/`gateway.c` in Secure), `SSD` `0x08000000` J-Link read check (TRNG primary vs. PC-generated fallback), `R_TRNG` + `r_flash_hp` Data Flash `b`, and DAC/ADC physical loopback (`P014` <-> `P000`) with `ts_afe_config` (`oversample_n`, low-bias vs. high-bias differential baseline).
- [ ] **H (NO BOARD):** Run today's market checklist + place online order for conditional parts (`4–5 Dec` ETA: `MCP6002` + bridge trim/protection + low-$\delta$ NTCs / 2nd lot); log in-hand NTC part code/DMM $R_{25}$ in `thermoseal/templates/components.csv`; book lab scope/DMM/fridge; prep `S-A`/`S-B` socket jig & fridge zip-lock/desiccant cable; get faculty mentor review of conditioning topology.
- [x] **V (Phase 1 No-Board Complete — Ready for Board Integration):** Built canonical `TSW1` serial frame receiver (`2-byte LE` length-prefixed & `TSW1HEX:`/`TSW1B64:`), SQLite logger wrapping `thermoseal/host/verifier.py`, unattended `E1`/`E2` attack runner, 3-feature Pilot Gate variance + socket-swap analyzer, GUI/CLI, and automated test suite ([verification/](verification/), `5/5` tests passing).
- [x] **D (Phase 1 No-Board Complete — Ready for 3 Dec AM):**
  - [x] Non-secure `C1` isolation harness (`13` probes incl. `NSC_SEC_LEN_PTR` & RAZ-WI) + `B1` flat-build comparison runbook ([thermoseal/isolation/](thermoseal/isolation/))
  - [x] Chairs clarification email draft ([chairs_clarification_email.md](thermoseal/docs/chairs_clarification_email.md)), video shot list ([video_shot_list.md](thermoseal/docs/video_shot_list.md)), and decision/contribution log ([decision_and_contribution_log.md](thermoseal/docs/decision_and_contribution_log.md))
  - [ ] Confirm the hardware and procurement teammate’s name in `decision_and_contribution_log.md`

### Board Checkpoints (`3 Dec – 10 Dec`)
- [ ] **3 Dec AM (`D + F` on board):** Run `C1` isolation attack test & `B1` no-TrustZone baseline (no thermistor needed); archive fault logs.
- [ ] **3 Dec PM (`H + F` on board):** Bench Check 2 (plain fixed-resistor divider + scope load/settling on `P014`/`P000`) + initial 1-NTC capture.
- [ ] **4–6 Dec (`H + F` on board; `V` scoring):** Pilot Gate (`>= 3` sensors × `>= 20` cycles each, with reseating **and** `S-A`/`S-B` socket swap). **6 Dec Go/No-Go:** freeze NTC + AFE iff between-sensor spread `>` within-sensor spread.
- [ ] **7–9 Dec (`F + V` on board):** Integrate TRNG `K` + Data Flash `b` + `LED1` (`P104`) alarm; run **unattended `E1` (`500×`) & `E2` (`500×`) loops** and initial `B3` drift/dropout traces.
- [ ] **10 Dec (`All 4`):** **Minimum Demo Freeze** — live NTC window → HMAC accepted on PC → replay rejected → injected fault raises Secure `LED1` alarm; film uncut backup take.
- [ ] **After 10 Dec (`E3` side task + full 8-unit/fridge study):** Run cheap `E3` reactive-emulator build (2nd MCU DAC or digipot) only after items above work; run 8-sensor room + fridge (`Temp 2`: sensor + cable only, bagged with desiccant) study `11–15 Dec`.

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
| [ThermoSeal_Execution_Plan.md](ThermoSeal_Execution_Plan.md) | Full schedule + **4-role addendum (30 Nov–10 Dec), market/online lists, AFE prep, key provisioning, E3 plan** |
| [thermoseal/BOARD_HANDOFF.md](thermoseal/BOARD_HANDOFF.md) | FSP `6.6.0` (`e² studio 2026-07` / `GCC 13.2.1.arm-13-7`) setup, schematic-verified pin/jumper/clock table, and bench checks 1–3 |
| [thermoseal/PROTOCOL_V1.md](thermoseal/PROTOCOL_V1.md) | Frozen `TSW1` wire format, scaling, `normal.bin` reference trace, and SQLite freshness contract |
| [thermoseal/SECURITY_REVIEW.md](thermoseal/SECURITY_REVIEW.md) | TrustZone resource permission matrix, CMSE bounds review, and `B1–B3` / `E1–E4` status |
| [thermoseal/README.md](thermoseal/README.md) | Laptop preflight, `verifier.py`, and `identity.py` usage |
| [verification/](verification/) | Role `V` `TSW1` serial receiver, SQLite logger, unattended `E1`/`E2` runner, 3-feature Pilot Gate analyzer, GUI/CLI & `tests/` |
| [thermoseal/isolation/](thermoseal/isolation/) | Role `D` `C1`/`B1` Non-secure isolation attack harness (`isolation_test.{h,c}`, `check_isolation.c`, `ISOLATION_TEST_PLAN.md`) |
| [thermoseal/docs/](thermoseal/docs/) | [Team roster and decisions](thermoseal/docs/decision_and_contribution_log.md), [3 December board-session handoff](thermoseal/docs/board_session_handoff.md), [Role F firmware review](thermoseal/docs/role_f_firmware_review.md), and video shot list |
| [thermoseal/templates/](thermoseal/templates/) | Active registers (`claims.csv`, `components.csv`, `runs.csv`, `identity.csv`, `implementation_report.md`) |
| [VLSID_Report.pdf](VLSID_Report.pdf) | Accepted 2-page VLSID 2027 proposal |
| `QuickConnect Beginner's Kit PCB Design Files/` | Kit Altium schematics, PDFs (`QC Beginner Kit_SCH-20240416.pdf`), and BOM (`QC Beginner Kit_BOM.csv`) |

---

## Progress Log

- **`2026-11-30` (AM):** Completed pre-hardware host C/Python implementation (`capture.c` scrubbing, `hmac_sha256.c`, `gateway.c`, `check_firmware.c`, `run_synthetic_controls.py`), verified all native checks & synthetic evidence (`SYN-PRE-20261130`, `SYN-CTL-V1`), mapped `BGK-RA6E2` pins/jumpers/clocks from schematic & BOM, and pushed baseline to `github.com/mohamedzayn472/VLSID`.
- **`2026-11-30` (Midday):** **LED Blinky verified on `BGK-RA6E2` hardware.** Froze 4-role split (`F/H/V/D`), `30 Nov – 10 Dec` single-board schedule, market + online-order hardware lists (`4–5 Dec` ETA), configurable AFE firmware prep, `SSD` TRNG key provisioning protocol, and `E3` deferral plan in [ThermoSeal_Execution_Plan.md](ThermoSeal_Execution_Plan.md#revised-4-role-execution-addendum-30-nov--10-dec).
- **`2026-11-30` (Role `D` Phase 1):** Completed no-board deliverables — portable `C1`/`B1` isolation harness ([thermoseal/isolation/](thermoseal/isolation/), integrated into `check.ps1`, host-tested `5/5 B1 exposed` + `13/13 C1 blocked` + RAZ-WI), chairs clarification email draft, video shot list, and decision/contribution log ([thermoseal/docs/](thermoseal/docs/)). Ready for `3 Dec AM` board slot with `F`.
- **`2026-11-30` (Audit Fixes):** Fixed `PROTOCOL_V1.md` `normal.bin` header hex trace (`a3 97 98 00`), added `ns_out_len` alignment check in `gateway.c` + misaligned pointer test in `check_firmware.c`, added `TS_ISO_NSC_SEC_LEN_PTR` + RAZ-WI handling in `isolation_test.c`, and synced `implementation_report.md`.
- **`2026-11-30` (Role `V` Phase 1):** Completed no-board `TSW1` verification & Pilot Gate suite under [verification/](verification/) (serial VCOM receiver, SQLite logger wrapping `thermoseal/host/verifier.py`, C-backed `window.c` simulator, unattended `E1`/`E2` attack runner, 3-feature Pilot Gate + socket-swap analyzer, GUI/CLI, and `5/5` tests passing). Ready for `SCI0` board integration.
- **`2026-11-30` (Team handoff):** Recorded the team role assignments and prepared the evidence checklist for the 3 December board session. The paired target build and physical C1/B1 results are pending. [Board-session handoff](thermoseal/docs/board_session_handoff.md)

- **`2026-11-30` (Role F review):** Reviewed the teammate’s ZIP and added the Non-secure TSW1 UART framer. The host preflight checks framing at both length limits. The paired FSP build and board measurements remain pending. [Firmware review](thermoseal/docs/role_f_firmware_review.md)

> **Team Git Hygiene:** Never commit live device keys (`*.key`, `*.pem`), runtime SQLite databases (`*.sqlite`), `.env`, or private organizer emails (`.gitignore` already excludes common patterns). Always pull before starting a bench/firmware session and append a short line to the **Progress Log** when pushing milestones.
