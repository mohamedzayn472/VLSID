# Challenge-Bound Sensor Authentication with TrustZone-Isolated Real-Time Fault Detection

Working report for the accepted VLSID 2027 implementation. Transfer the sections below into the committee’s template when it arrives. Use the registered author order and actual contributions. Follow the [submission coverage plan](../docs/SUBMISSION_COVERAGE.md) to align each result with its run, video timestamp and report section.

**11 December 2026.** H.2 Gate 6 and H.3 passed on the recovery image. The separate H-017 diagnostic then passed the fixture-disconnected target checkout. [Project checkpoint](../docs/PROJECT_STATUS.md)

## Summary

The current results establish the portable measurement and verification pipeline on host and demonstrate selected TrustZone, recovery and logging paths on the board. Sensor enrollment, separation, physical drift performance and the integrated LED1 demonstration await the instrumented bench.

## Problem and contributions

A message authentication tag verifies the signed bytes and a freshness check rejects stale messages. Neither alone proves that the physical sensor is the expected bead. ThermoSeal investigates whether the measured response to controlled excitation can add physical evidence about identity and thermal faults. The cutaway motor shows the intended application. It is a static model, not a physical motor under test.

## System and implementation

- **Target hardware:** Confirmed `BGK-RA6E2` from QuickConnect Beginner’s Kit V2.0 (`QC-BEKITPOC2Z`), MCU `R7FA6E2BB3CFM#AA0` (64-pin LQFP, 256 KB code flash, 40 KB SRAM, 4 KB data flash). Rohan Kishore P owns hardware and procurement. The team reports ten HaiWang MF52 NTC beads (4.7 kΩ at 25 °C, B=3600 K). Record the actual PCB revision, tested bead/lot IDs and fixture. The two-lot study is not established by the inventory count. See the [team roster](../docs/decision_and_contribution_log.md).
- **Schematic-verified BGK-RA6E2 routing (`QC Beginner Kit_SCH-20240416.pdf`):**
  - Excitation DAC: `P014` (`DA0`, `U1` pin 53) on `PMOD2` pin 10 / `J4` pin 12.
  - Sense ADC: `P000` (`AN000`, `U1` pin 64) on Arduino `J6` pin 1 (`A0`) / `J4` pin 1; `AVCC0`/`VREFH0` tied to `3.3V` (`U2` `ISL80102IRAJZ`, `3.3125 V` nominal) via closed jumpers `E11`/`E16` (`E18` open).
  - Secure alarm GPIO: `LED1` on `P104` (`E8` closed, `R12 = 10 kΩ`, active-HIGH, unshared with Arduino/PMOD).
  - Non-secure UART: `SCI0` (`P411` TXD0 / `P410` RXD0) wired to J-Link OB `U3` (`R7FA4M2AD3CFL`) for USB VCOM over `J8` (also bridged to `PMOD2` pins 2/3 via closed `E46`/`E47`).
  - Clocks: `Y1` (24 MHz XTAL) is **DNF** in BOM; configure FSP clocks with internal **HOCO** (`Y2` 32.768 kHz fitted).
- **Wire protocol & Secure boundary:** Specified in `PROTOCOL_V1.md` (`TSW1`, 40-byte header + `4 * count` samples + 32-byte HMAC-SHA-256) and `SECURITY_REVIEW.md`. `ts_probe()` and `ts_gw_copy_frame()` zeroize working window structs and staged frames on completion and scrub partial buffers on failure so zero unauthenticated bytes leave Secure RAM. `ts_analyze()` gates CUSUM updates on `TS_ID_MISMATCH` so an impostor presentation preserves existing drift state.
- FSP 6.6.0 paired development images exist. The historical development configuration used a 1 KiB Secure main stack; the isolated H.2 `deploy-1536` validation candidate used 1,536 B. Its observed duplicate-path watermark does not size the future integrated acquisition path. Report the exact build/map and measure the relevant paths on the filmed candidate.

The hardware team reported an H-002 manual divider baseline. The [H-017 board-only checkout](../docs/h017-first-fixed-resistor-capture/BOARD_ONLY_RESULT.md) exported 1,500 pairs at 20 ms. The buffered divider measurement and integrated thermal trials remain open.

## Evaluation method

For each test record the board and build ID, sensor and lot, circuit and instrument settings, ambient condition, session split, sample interval, actual numerator/denominator, raw archive reference and evidence type. Keep genuine controls and held-out comparisons separate; use the same traces for paired drift baselines. For the main board demonstration save a healthy signed capture, identical-frame rejection and controlled LED1 response in one continuous take. Save evidence of the board’s actual verified features, not just a synthetic preflight result.

## Evaluation

The thermal identity and drift results below are synthetic or host-only. The [current board checkpoint and evidence index](../docs/PROJECT_STATUS.md) and the [earlier board evidence index](../docs/evidence_index_2026-12-03.csv) catalog separate target runs.

**Board recovery results.** H.2 Gate 6 and all H.3 phases passed. The final event 4 action counter stayed at one through replay and direct duplicate denial. The largest measured path used 852/1,536 B with the seal intact. [Qualification record](../docs/role_f_qualification.md).

| Claim | Test conditions | Raw run IDs | Measured result and denominator | Uncertainty or limitation |
| --- | --- | --- | --- | --- |
| Identity under reseating and temperature change (`C2`, `C3`) | **Pending physical**; synthetic 8-unit pipeline check (`room` & `+45 Ω` `temp2_shifted`) | `SYN-CTL-V1` (synthetic only) | Synthetic `room` valid-only: FAR `9/112` (`8.04%`), FRR `2/16` (`12.5%`), EER `0.0804`; full w/ invalid controls: FAR `9/224`, FRR `18/32`, EER `0.50`; `temp2_shifted`: FAR `20/112`, FRR `3/16` | **Synthetic only** (enlarged `345–450 Ω/mW` gains); real NTC part, lot provenance, reseating, and physical temperature data pending |
| Slow drift and dropout detection (`C2`, `B3`, `E1`) | **Pending physical**; synthetic `+10 Ω/step`, `1,000`-window clean run, `dropout`, `fixed_resistor` | `SYN-PRE-20261130`, `SYN-CTL-V1` (synthetic only) | Synthetic `+10 Ω/step` (onset win 11): CUSUM win `14` vs fixed `+50 Ω` win `16` / `+100 Ω` win `20`; `1,000`-win clean FA: `11/1000` (`1.1%`); `dropout` & `fixed_resistor` flagged `poor_fit` | **Synthetic only**; `11/1000` reflects uncalibrated toy spread/allowance; physical stepped-resistor, switched-dropout, and planned physical `E1` and `E2` trial series pending |
| Acquisition isolation and authenticated records (`C1`, `B1`, `B2`) | **Integrated acquisition and matched comparison pending**; host C RFC 4231, CMSE pointer bounds, SQLite replay | `SYN-REF-V1`, `SYN-PRE-20261130`, `F-10H2-G4-20261209` | `7/7` RFC 4231 HMAC checks pass; `normal.bin` SHA-256 `ecf8958b...` identical in C & Python; Secure/overlap/wraparound pointers & stale/tampered frames rejected without advancing state | Host mock covers gateway bounds. Gate 4 covers one selected on-board isolation check. Full peripheral conformance, matched B1 and live authenticated acquisition remain pending. |
| Integrated live capture, PC duplicate rejection and LED1 dropout | Physical one-bead acceptance sequence | Pending actual run | Not established by host results | Check real origin, flags, same verifier state, healthy LED1 baseline and fault response in a single take |
| Offline E2 | Matched windows versus saved response under a different drive pattern | Pending; runner planned | Not implemented or run | Does not exercise the analog input or close physical E2; track separately from packet replay |
| Physical E2 and E3 | Recorded-response fixture and independently measured reactive delay | Pending | No physical acceptance or timing result | Proposal counts are goals. Mark deferred if unrun; E4 optional |

## Limitations and conclusion

Summarize the implemented board results separately from the host pipeline. Keep missing or inconclusive physical identity, drift, timing, integrated acquisition and release checks explicit. Update this section only when the corresponding evidence is logged. Do not describe prototype recovery as production behavior or use the animation as validation.

## Cost and reproducibility

- **Cost separation:** Development kit `BGK-RA6E2` (`QC-BEKITPOC2Z`) and lab instruments (DMM, 2-channel scope, temperature chamber, decade box) are reusable / borrowed. Per-node add-on cost (1 NTC thermistor + 1 precision series resistor, plus optional 3.3 V buffer only if pilot fails Check 2) will be finalized with receipts in `templates/components.csv` once tested part and lot provenance and actual purchases are recorded.
- Run host checks in fresh directories using the [review commands](../docs/project_review_2026-12-03.md).
- **Open deviations / limitations:** `evidence/synthetic/reference-v1/` is preserved intact as the pre-identity-gating baseline (`different_unit.bin` flags `0x55`), while current `firmware/window.c` gates CUSUM on `TS_ID_MISMATCH` (`0x51`). Physical evaluation (`C1–C3`, `B1–B3`, `E1–E4`) remains open for full product integration, matched comparisons and sensor measurements.

## On-board video and release checklist

- [ ] Confirm committee report template, `21 Dec 2026 11:59 PM` time zone, and whether early-December START upload is required.
- [ ] Record the BGK-RA6E2 PCB revision, NTC part number, and lot labels.
- [x] Identify the paired Secure and Non-secure development ELF/map artifacts.
- [ ] Archive clean integration build logs and demonstrate a reproducible product build.
- [ ] Complete Bench Checks 1–3 (board/UART bring-up, fixed-resistor divider + scope loading, initial NTC trace, then ≥3 sensors × ≥20 attempts with reseating and both sockets).
- [ ] Film continuous on-board video (board label, real probe window, PC verifier verdict, controlled fault + `LED1` alarm), verify exports on a second device, scrub any live keys, and archive submission bundle + receipt.
