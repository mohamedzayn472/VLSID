# ThermoSeal — VLSID 2027 Design Contest (Platform 2)

**Challenge-Bound Sensor Authentication with TrustZone-Isolated Real-Time Fault Detection**  
**Target Kit:** Renesas QuickConnect Beginner’s Kit V2.0 (`BGK-RA6E2` / `QC-BEKITPOC2Z`, MCU `R7FA6E2BB3CFM`)  
**Current Stage:** **Pre-Hardware Host Stage Ready** (target FSP build & lab measurements pending)  
**Working Deadline:** `21 Dec 2026, 11:59 PM` (time zone, early-December START upload rule, and official report template pending confirmation)  
**Last Updated:** `2026-11-30`

---

## Status Snapshot

| Area | Status | Evidence / Notes |
| --- | --- | --- |
| Portable C11 firmware (`window.c`, `capture.c`, `hmac_sha256.c`, `gateway.c`) | **Done (Host-verified)** | Zeroization on exit/error, RFC 4231 HMAC-SHA-256 (`7/7`), CMSE/NSC pointer & capacity checks, identity-gated CUSUM |
| Native host preflight & verifier (`check.ps1`, `verifier.py`, `identity.py`) | **Done (Passing)** | `gcc 16.2.0` (`-std=c11 -O2 -Wall -Wextra -Werror`) + Python `3.12.14`; `normal.bin` SHA-256 `ecf8958bcc905625a316afd60e14a9b2acafb81f7855f23f1b2de566ae93dbea` |
| Synthetic controls (`SYN-PRE-20261130`, `SYN-CTL-V1`) | **Done (Software only)** | 8-unit synthetic pipeline, `+10 Ω/step` CUSUM vs. fixed threshold, `1,000`-window check (`11/1000` uncalibrated toy FA) — no physical claims |
| Schematic & BOM pinout mapping (`BGK-RA6E2`) | **Done** | Verified from `QC Beginner Kit_SCH-20240416.pdf` & `QC Beginner Kit_BOM.csv`; documented in `thermoseal/BOARD_HANDOFF.md` |
| Team roles (`F/H/V/D`), PCB revision, NTC part & lots | **Pending** | Kit confirmed in hand; NTC order code, two lot labels (`N01–N08`), PCB rev, and role owners still open |
| Target RA6E2 FSP `6.1.0` TrustZone build (`e² studio` + `arm-none-eabi-gcc`) | **Pending Toolchain** | Not installed on initial laptop; firmware teammate (`F`) to generate paired Secure + Non-secure projects |
| Bench bring-up & physical evaluation (`C1–C3`, `B1–B3`, `E1–E4`) | **Pending Lab** | No physical board connection, scope trace, or thermistor run recorded yet |
| Final implementation report & uncut on-board POC video | **Pending** | Working outline & registers live in `thermoseal/templates/` |

---

## Completed So Far (Pre-Hardware)

- [x] **Signal processing & wire protocol (`TSW1` v1):** `thermoseal/firmware/window.c` fits `baseline_mohm`, `gain_mohm_per_mw`, and `tau_ms`, gates CUSUM drift updates on `TS_ID_MISMATCH` so impostors do not poison enrolled drift history, and matches the `normal.bin` v1 reference digest (`ecf8958b...`). Full spec in [thermoseal/PROTOCOL_V1.md](thermoseal/PROTOCOL_V1.md).
- [x] **Secure capture & defensive scrubbing:** `thermoseal/firmware/capture.c` scrubs window/health scratch state on all exits and zeroes `secure_frame` on encode/tag failure so zero unauthenticated bytes leave Secure RAM.
- [x] **Portable cryptography & CMSE gateway:** Added pure C11 SHA-256 / HMAC-SHA-256 + constant-time compare ([hmac_sha256.c](thermoseal/firmware/hmac_sha256.c)) and Non-Secure Callable boundary service ([gateway.c](thermoseal/firmware/gateway.c)) with `cmse_check_address_range` support on ARMv8-M Secure builds.
- [x] **Automated host tests & SQLite freshness verifier:** [thermoseal/host/check_firmware.c](thermoseal/host/check_firmware.c), [check_capture.c](thermoseal/host/check_capture.c), [preflight.py](thermoseal/host/preflight.py), [verifier.py](thermoseal/host/verifier.py), and [run_synthetic_controls.py](thermoseal/host/run_synthetic_controls.py).
- [x] **Security review, board handoff & active registers:** Created [thermoseal/SECURITY_REVIEW.md](thermoseal/SECURITY_REVIEW.md) and updated [thermoseal/BOARD_HANDOFF.md](thermoseal/BOARD_HANDOFF.md) plus `thermoseal/templates/{claims.csv,components.csv,runs.csv,implementation_report.md}`.

---

## What Needs To Be Done Next (In Dependency Order)

### 1. Team & Admin Setup (All 4 Members)
- [ ] Assign owners for **F** (firmware/FSP), **H** (analog hardware/lab), **V** (measurement/analysis), and **D** (documentation/submission).
- [ ] Read the markings/bags on the kit & thermistors and fill in `thermoseal/templates/components.csv`: **BGK-RA6E2 PCB revision**, exact **NTC part number**, nominal `R25`/dissipation/time constant, and **two lot labels** (`N01–N08`).
- [ ] Check START portal / email chairs for the `21 Dec 2026 11:59 PM` **time zone**, whether the early-December window requires an upload, and the **official report template**.

### 2. Target Firmware Build (Owner `F` — Code Dumping & Implementation)
Follow [thermoseal/BOARD_HANDOFF.md](thermoseal/BOARD_HANDOFF.md):
- [ ] Install `setup_fsp_v6_1_0_e2s_v2025-07.exe` (`e² studio` + FSP `6.1.0`), `arm-none-eabi-gcc` (`13.3.1.arm-13-24` / Arm GNU `13.2`), and SEGGER J-Link (`JFlashLite.exe`).
- [ ] Build the vendor BGK Blinky example first, confirming `board.bgk_ra6e2` / `R7FA6E2BB3CFM` and internal **HOCO** clocking (`Y1` 24 MHz crystal is **DNF** in the board BOM).
- [ ] Generate paired bare-metal TrustZone **Secure** + **Non-secure** projects:
  - Put **only** `window.c`, `capture.c`, `hmac_sha256.c`, and `gateway.c` in Secure (`-lm` if needed, `>= 4 KB` Secure stack inside the 40 KB SRAM). Keep `thermoseal/host/` out of both images.
  - Wire the 5 `ts_platform` callbacks (`reserve_boot` in 4 KB Data Flash, TRNG challenge, `DAC12`/`ADC12`/`GPT` acquire, Secure HMAC key tag, Secure GPIO alarm on `LED1`/`P104`).
  - Expose NSC veneers (`ts_gw_run_probe`, `ts_gw_copy_frame`) and route Non-secure `SCI0` UART (`P411`/`P410` -> J-Link OB `U3` VCOM).
- [ ] Build both projects (board disconnected) and save build logs, `.elf`, and `.map` files before flashing.

### 3. First Lab Bench Bring-Up (Owners `H` + `F`)
Gather a data-capable Micro-USB B cable (`J8`), matched precision divider resistor, breadboard/socket/short leads, DMM, 2-channel scope, and ambient thermometer:
- [ ] **Bench Check 1 (Board & UART):** Photograph PCB revision, verify jumpers (`E8` `LED1`, `E11`/`E16` `AVCC0`/`VREFH0`, `E46`/`E47` `PMOD2` UART bridge), flash Blinky/hello-world, and confirm UART VCOM + `LED1`.
- [ ] **Bench Check 2 (Fixed-resistor divider & DAC load):** Measure `3.3V`/`AVCC0`/`VREFH0` (`U2` nominal `3.3125 V`), verify DAC load limits (`>= 5 kΩ`, `<= 50 pF` including scope probe), and capture `P014/DA0` (`PMOD2` pin 10) + `P000/AN000` (`J6` pin 1) settling waveforms.
- [ ] **Bench Check 3 (NTC thermal pilot):** Run >= 5 heating/cooling cycles + reseating on one NTC, log ambient temperature and recovery time, and verify thermal excursion exceeds `3σ` baseline noise before enrolling `N01–N08`.

### 4. Evaluation, Video & Submission (Owners `V` + `D`)
- [ ] Collect held-out 8-sensor enrollment + two-temperature runs (`C2`, `C3`), `500`-trial `E1` (fixed resistor) & `E2` (recorded replay) controls, `E3` reactive-emulator timing sweep, stepped-series-resistor drift & switched-dropout (`B3`), and TrustZone isolation checks (`C1`, `B1`).
- [ ] Record every physical run in `thermoseal/templates/runs.csv` with SHA-256 hashes, regenerate tables via `host/identity.py`, update `claims.csv`, film the continuous on-board POC video, scrub keys, and submit before `21 Dec 2026`.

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
| [thermoseal/BOARD_HANDOFF.md](thermoseal/BOARD_HANDOFF.md) | FSP `6.1.0` setup, schematic-verified pin/jumper/clock table, missing toolchain list, and bench checks 1–3 |
| [thermoseal/PROTOCOL_V1.md](thermoseal/PROTOCOL_V1.md) | Frozen `TSW1` wire format, scaling, `normal.bin` reference trace, and SQLite freshness contract |
| [thermoseal/SECURITY_REVIEW.md](thermoseal/SECURITY_REVIEW.md) | TrustZone resource permission matrix, CMSE bounds review, and `B1–B3` / `E1–E4` status |
| [thermoseal/README.md](thermoseal/README.md) | Laptop preflight, `verifier.py`, and `identity.py` usage |
| [thermoseal/templates/](thermoseal/templates/) | Active registers (`claims.csv`, `components.csv`, `runs.csv`, `identity.csv`, `implementation_report.md`) |
| [ThermoSeal_Execution_Plan.md](ThermoSeal_Execution_Plan.md) | Full milestone schedule, experimental protocol, and video shot list |
| [VLSID_Report.pdf](VLSID_Report.pdf) | Accepted 2-page VLSID 2027 proposal |
| `QuickConnect Beginner's Kit PCB Design Files/` | Kit Altium schematics, PDFs (`QC Beginner Kit_SCH-20240416.pdf`), and BOM (`QC Beginner Kit_BOM.csv`) |

---

## Progress Log

- **`2026-11-30`:** Completed pre-hardware host C/Python implementation (`capture.c` scrubbing, `hmac_sha256.c`, `gateway.c`, `check_firmware.c`, `run_synthetic_controls.py`), verified all native checks & synthetic evidence (`SYN-PRE-20261130`, `SYN-CTL-V1`), mapped `BGK-RA6E2` pins/jumpers/clocks from schematic & BOM, updated active registers, and pushed baseline to `github.com/mohamedzayn472/VLSID`.

> **Team Git Hygiene:** Never commit live device keys (`*.key`, `*.pem`), runtime SQLite databases (`*.sqlite`), `.env`, or private organizer emails (`.gitignore` already excludes common patterns). Always pull before starting a bench/firmware session and append a short line to the **Progress Log** when pushing milestones.
