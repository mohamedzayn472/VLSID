# Challenge-Bound Sensor Authentication with TrustZone-Isolated Real-Time Fault Detection

Working report for the accepted VLSID 2027 implementation. Transfer the sections below into the committee’s template when it arrives. Use the registered author order and actual contributions.

**Current Stage (2026-11-30):** Host-tested portable C firmware (`window.c`, `capture.c`, `hmac_sha256.c`, `gateway.c`), Python verifier/identity tooling, Role `D` `C1`/`B1` Non-secure isolation harness (`isolation/isolation_test.c`), wire protocol (`PROTOCOL_V1.md`), defensive TrustZone review (`SECURITY_REVIEW.md`), and schematic-verified board pinout (`BOARD_HANDOFF.md`) are complete and passing natively. On hardware, **LED Blinky** passed on `BGK-RA6E2`; paired TrustZone S+NS builds, `SSD` `0x08000000` TRNG key provisioning (with PC-programmed fallback), `6 Dec` identity-gated pilot (`>= 3` sensors × `>= 20` cycles + reseat + socket swap), fridge `Temp 2` (sensor + cable only, bagged with desiccant), NTC part/lot labels, PCB revision, and team member names (`F/H/V/D`) remain **pending/in-progress** (`E3` deferred until after the `10 Dec` minimum demo).

## Summary

**Pending board measurements.** No physical thermistor response, TrustZone target build, or on-board alarm capture exists yet. On the host laptop (`MSYS2 GCC 16.2.0`, `Python 3.12.14`), the complete portable C11 signal-processing, HMAC-SHA-256 (`RFC 4231`), CMSE gateway bounds-checking, and SQLite freshness-verification pipeline passes deterministically (`SYN-PRE-20261130`, `normal.bin` SHA-256 `ecf8958bcc905625a316afd60e14a9b2acafb81f7855f23f1b2de566ae93dbea`).

## System and implementation

- **Target hardware:** Confirmed `BGK-RA6E2` from QuickConnect Beginner’s Kit V2.0 (`QC-BEKITPOC2Z`), MCU `R7FA6E2BB3CFM#AA0` (64-pin LQFP, 256 KB code flash, 40 KB SRAM, 4 KB data flash). Exact PCB revision, NTC thermistor part number/lot labels (`N01–N08`), and role owners (`F/H/V/D`) are **pending**.
- **Schematic-verified BGK-RA6E2 routing (`QC Beginner Kit_SCH-20240416.pdf`):**
  - Excitation DAC: `P014` (`DA0`, `U1` pin 53) on `PMOD2` pin 10 / `J4` pin 12.
  - Sense ADC: `P000` (`AN000`, `U1` pin 64) on Arduino `J6` pin 1 (`A0`) / `J4` pin 1; `AVCC0`/`VREFH0` tied to `3.3V` (`U2` `ISL80102IRAJZ`, `3.3125 V` nominal) via closed jumpers `E11`/`E16` (`E18` open).
  - Secure alarm GPIO: `LED1` on `P104` (`E8` closed, `R12 = 10 kΩ`, active-HIGH, unshared with Arduino/PMOD).
  - Non-secure UART: `SCI0` (`P411` TXD0 / `P410` RXD0) wired to J-Link OB `U3` (`R7FA4M2AD3CFL`) for USB VCOM over `J8` (also bridged to `PMOD2` pins 2/3 via closed `E46`/`E47`).
  - Clocks: `Y1` (24 MHz XTAL) is **DNF** in BOM; configure FSP clocks with internal **HOCO** (`Y2` 32.768 kHz fitted).
- **Wire protocol & Secure boundary:** Specified in `PROTOCOL_V1.md` (`TSW1`, 40-byte header + `4 * count` samples + 32-byte HMAC-SHA-256) and `SECURITY_REVIEW.md`. `ts_probe()` and `ts_gw_copy_frame()` zeroize working window structs and staged frames on completion and scrub partial buffers on failure so zero unauthenticated bytes leave Secure RAM. `ts_analyze()` gates CUSUM updates on `TS_ID_MISMATCH` so an impostor presentation preserves existing drift state.
- **Target FSP build status:** **Pending target S+NS build** (pinned to `e² studio 2026-07` + `FSP 6.6.0` + `arm-none-eabi-gcc 13.2.1.arm-13-7` + bundled SEGGER J-Link; not installed on host verification laptop). Budget `>= 4 KB` Secure stack (`ts_analyze` uses `2,048 B` for sample arrays + `~552 B` `ts_window`).

## Evaluation

All results below are **synthetic / host software verification only** and provide no evidence of physical bead separability or on-chip TrustZone enforcement. Cross-reference `templates/claims.csv` and `templates/runs.csv`.

| Claim | Test conditions | Raw run IDs | Measured result and denominator | Uncertainty or limitation |
| --- | --- | --- | --- | --- |
| Identity under reseating and temperature change (`C2`, `C3`) | **Pending physical**; synthetic 8-unit pipeline check (`room` & `+45 Ω` `temp2_shifted`) | `SYN-CTL-V1` (synthetic only) | Synthetic `room` valid-only: FAR `9/112` (`8.04%`), FRR `2/16` (`12.5%`), EER `0.0804`; full w/ invalid controls: FAR `9/224`, FRR `18/32`, EER `0.50`; `temp2_shifted`: FAR `20/112`, FRR `3/16` | **Synthetic only** (enlarged `345–450 Ω/mW` gains); real NTC part, lot provenance, reseating, and physical temperature data pending |
| Slow drift and dropout detection (`C2`, `B3`, `E1`) | **Pending physical**; synthetic `+10 Ω/step`, `1,000`-window clean run, `dropout`, `fixed_resistor` | `SYN-PRE-20261130`, `SYN-CTL-V1` (synthetic only) | Synthetic `+10 Ω/step` (onset win 11): CUSUM win `14` vs fixed `+50 Ω` win `16` / `+100 Ω` win `20`; `1,000`-win clean FA: `11/1000` (`1.1%`); `dropout` & `fixed_resistor` flagged `poor_fit` | **Synthetic only**; `11/1000` reflects uncalibrated toy spread/allowance; physical stepped-resistor, switched-dropout, and 500-trial `E1`/`E2` series pending |
| Acquisition isolation and authenticated records (`C1`, `B1`, `B2`) | **Pending target FSP build & board**; host C RFC 4231, CMSE pointer bounds, SQLite replay | `SYN-REF-V1`, `SYN-PRE-20261130` (host C + Python only) | `7/7` RFC 4231 HMAC checks pass; `normal.bin` SHA-256 `ecf8958b...` identical in C & Python; Secure/overlap/wraparound pointers & stale/tampered frames rejected without advancing state | Host mock (`mock_ns_check`), not on-chip SAU/IDAU enforcement; target FSP 6.6.0 build (`B1`) and physical `E2`/`E3`/`E4` pending |

## Cost and reproducibility

- **Cost separation:** Development kit `BGK-RA6E2` (`QC-BEKITPOC2Z`) and lab instruments (DMM, 2-channel scope, temperature chamber, decade box) are reusable / borrowed. Per-node add-on cost (1 NTC thermistor + 1 precision series resistor, plus optional 3.3 V buffer only if pilot fails Check 2) will be finalized with receipts in `templates/components.csv` once NTC order code is confirmed.
- **Reproducibility commands (verified on Windows host):**
  - `.\thermoseal\check.ps1 -OutputDirectory .\thermoseal\evidence\synthetic\preflight-20261130`
  - `python -B thermoseal/host/run_synthetic_controls.py --output thermoseal/evidence/synthetic/controls-v1`
  - `python -B thermoseal/host/verifier.py thermoseal/evidence/synthetic/preflight-20261130/normal.bin --device 1 --synthetic --database <tmp.sqlite>`
- **Open deviations / limitations:** `evidence/synthetic/reference-v1/` is preserved intact as the pre-identity-gating baseline (`different_unit.bin` flags `0x55`), while current `firmware/window.c` gates CUSUM on `TS_ID_MISMATCH` (`0x51`). Physical evaluation (`C1–C3`, `B1–B3`, `E1–E4`) remains open pending toolchain setup and lab bench sessions.

## On-board video and release checklist

- [ ] Confirm committee report template, `21 Dec 2026 11:59 PM` time zone, and whether early-December START upload is required.
- [ ] Assign team role owners (`F`, `H`, `V`, `D`) and record BGK-RA6E2 PCB revision, NTC part number, and lot labels.
- [ ] Generate and compile paired Secure + Non-secure FSP `6.6.0` (`e² studio 2026-07` / `arm-none-eabi-gcc 13.2.1.arm-13-7`) projects without board attached.
- [ ] Complete Bench Checks 1–3 (board/UART bring-up, fixed-resistor divider + scope loading, 5-cycle NTC heating/cooling + reseat pilot).
- [ ] Film continuous on-board video (board label, real probe window, PC verifier verdict, controlled fault + `LED1` alarm), verify exports on a second device, scrub any live keys, and archive submission bundle + receipt.
