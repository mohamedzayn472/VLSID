# ThermoSeal laptop preflight

[Project overview](../README.md) · [Contest report](../H021/ThermoSeal-433.pdf) · [H021 results](../docs/README.md)

This directory preserves earlier firmware and preflight experiments. See H021 for the current release.

The firmware and analysis teams use these tools to process and verify a measurement record on a PC. The target is the BGK-RA6E2 (R7FA6E2BB3CFM). A paired FSP development build exists. The isolated demo now integrates acquisition, signing and UART. Provisioning and integrated operation on the physical board still require bench qualification. The bundled fixtures are synthetic. [Current build and evidence review](docs/project_review_2026-12-03.md)

For the qualified board build, recovery test results and H-017 bench handoff, see [Role F firmware qualification](docs/role_f_qualification.md).

## Run from the VLSID folder

```powershell
.\thermoseal\check.ps1
.\thermoseal\check.ps1 -OutputDirectory .\thermoseal\evidence\synthetic\first-run
```

Use a new output directory for each saved run. The first command uses temporary files. The second writes sample pairs, one binary frame per fixture, and a manifest containing the compiler, sample origin, results and SHA-256 hashes. There are no Python package dependencies. Use Python 3.8+ and a native GCC or Clang on PATH. The launcher also recognizes the Codex bundled Python on this PC. On other systems run `python3 -B thermoseal/host/preflight.py`.

The preflight builds eight native executables for fixture generation, capture, firmware, gateway service, fault detection, alarm policy, Secure alarm wiring and isolation/UART checks. It checks capture state transitions and failure handling, RFC 4231 HMAC-SHA-256 vectors (`firmware/hmac_sha256.c`), CMSE/NSC gateway pointer and scrubbing checks (`firmware/gateway.c`), Role D's `C1`/`B1` isolation harness (`isolation/isolation_test.c`), nine toy probe windows encoded in C, protocol consistency, rejected records, restart persistence and roll-forward to a new boot. It also checks four identity-analysis cases covering denominators, session leakage, mixed data origins and equal-error-rate interpolation. Additional synthetic 8-unit and CUSUM/fixed-threshold control traces can be generated with `host/run_synthetic_controls.py`, and the frozen protocol and security review live in `PROTOCOL_V1.md` and `SECURITY_REVIEW.md`.

**Known synthetic reference.** With seed 8200, device 1, boot 1 and sequence 1, the first signed frame has SHA-256 `ecf8958bcc905625a316afd60e14a9b2acafb81f7855f23f1b2de566ae93dbea`. The synthetic gain of 400 Ω/mW deliberately makes the slow response observable. Under this fixture, the fitted time constant is 4.0 s. These values test numerical recovery and provide no evidence of identity separation on physical beads.

CUSUM updates only on windows with a valid fit that pass the enrolled identity check. A mismatch raises the identity alarm and preserves the existing CUSUM state. The preflight checks recovery both with clean history and with earlier genuine drift. The saved `evidence/synthetic/reference-v1` run predates identity gating. Generate a fresh run to inspect the current flags.

## Verify an exported record

Using the same Python runtime as the preflight:

```text
python -B thermoseal/host/verifier.py thermoseal/evidence/synthetic/first-run/normal.bin --device 1 --synthetic --database thermoseal/evidence/synthetic/first-run/verifier.sqlite
```

The first invocation accepts the frame. A second invocation against the same database rejects it as stale. Verify sequential frames in acquisition order. For a later board capture use a protected 32-byte key file and a durable per-deployment database. Preserve the database across process restarts. Initial provisioning must establish the starting freshness state if rejection of pre-enrollment captures is required. Loss of this database loses the previous high-water mark. The current offline reader expects exactly one complete frame per input file.

## Wire format version 1

All multi-byte values are unsigned little-endian integers. A window has 40 header bytes, four bytes per sample and a trailing 32-byte HMAC-SHA-256 over the header and all sample pairs. Frame length is 72 + 4 × count bytes. There is no compiler struct padding on the wire.

| Byte offset | Field |
| --- | --- |
| 0–3, 4, 5 | ASCII TSW1, version 1, flags. Bits 0–6 mean probe, poor fit, drift, dropout, identity mismatch, unscored and synthetic. Bit 7 is reserved. The C name TS_UNENROLLED and the decoder label unenrolled mean an enrollment verdict is unavailable, including when signal quality fails. |
| 6–7 | Sample count, 1–128 for transport. The current probe fit needs at least four samples. |
| 8, 12, 16, 20 | Device ID (application-assigned 32-bit ID), persistent boot counter, per-boot sequence and challenge ID. The sample series records the actual per-step drive codes. |
| 24, 28, 32, 36 | Interval in microseconds, baseline resistance in mΩ, positive resistance-drop gain in mΩ/mW, and thermal time constant in ms. Invalid fits use zero features and a quality flag. |
| 40 onward | Two unsigned 16-bit values per step: drive code and ADC sample, each within 0–4095. Following these bytes is the tag. |

Enforce a single calibrated reference for drive/ADC or revise the conversion model for the actual hardware. The model places the NTC below the series resistor. Each response is sampled after electrical settling and before the thermal evolution attributed to that drive interval. The model starts at ambient equilibrium, filters bead power for a grid of candidate time constants and chooses the least-squares fit. For real drive voltages or references that depart from the ideal code transfer, calibrate or update the fit first. A failed fit remains unscored. The secure service raises an alarm on unscored windows or any reported fault. The enrollment reference is fixed in this version.

## Evaluate a held-out identity dataset

Copy `templates/identity.csv` to a new run directory. Populate it with verified records in physical units. Give each record a unique run ID and each acquisition session a globally unique session label. Set split to enroll or test, quality to valid or invalid, and origin to board or synthetic. Convert the three integer wire features to Ω, Ω/mW and seconds by dividing each by 1,000. Keep invalid held-out windows as rows. Select the distance threshold and spread floors on separate development sessions. Keep those sessions out of the final test input.

```text
python -B thermoseal/host/identity.py path/to/features.csv --threshold 4 --spread-floors 20 70 1
```

Those arguments are examples for the toy fixture. The evaluator enrolls each sensor from its labeled data, cross-presents every held-out window to every template and reports actual counts, FAR and FRR by condition at the supplied threshold. An invalid genuine window counts as a rejection. The nominal eight-unit protocol has 56 directed impostor pairs per complete round. Repeated scoring of one window against multiple templates does not create independent physical trials. The evaluator also groups tied scores and interpolates the equal-error rate at the FAR/FRR crossing. It returns null if no crossing exists. Report this descriptive statistic separately from the preselected operating threshold. Calibrated adaptation, fast electrical settling and physical baselines remain later evaluation items.

## Evidence to bring into the report

Use `templates/runs.csv` for acquisition metadata, `templates/claims.csv` for each claim and `templates/components.csv` for lab inventory. Use `templates/implementation_report.md` as working content until the organizers send the template. Keep original board files and instrument captures with the run ID. Keep measured and synthetic manifests in distinct directories. The firmware integration sequence and first lab checks are in `BOARD_HANDOFF.md`.
