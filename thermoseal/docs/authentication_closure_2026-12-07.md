# ThermoSeal Authentication Closure & Verification Handoff

**Date:** 2026-12-07  
**Scope:** Authentication and measurement-verification handoff only  
**Status:** Documentation proposal; source publication and target integration remain blocked  
**Owners:** Authentication handoff; F/Mohamed owns target storage and recovery; V owns verifier/enrollment review; H owns physical sensor/fixture work

## Evidence and publication status

- Repository snapshot reviewed: README, execution plan, ThermoSeal README, TSW1 protocol, security review, board handoff, 2026-12-03 review, existing auth interface proposal, decision/contribution log, claims.csv and runs.csv.
- Repository history records authentication source as created then deleted on 2026-12-01. The reported branch `feature/auth-handoff-final` was not found in remote branch inventory.
- Reported tested commit `56c8f9865e9d33c0bfa2bef07a7b8dfb281b5d31` and base `a1e56b6` could not be verified from the uploaded ZIP (no .git history) or remote lookup. Do not claim them as verified/published.
- Project review historically reports PASS for HMAC-SHA256/RFC4231, 11 C tests, C-to-Python handoff, freshness/replay checks and 41 simulated interruption points. These are historical host results; no rerun is claimed in this update.
- No target Flash allocation, programming, provisioning, target build or power-cycle test was performed.

## Existing protocol boundary

TSW1 v1 remains unchanged. Its authenticated payload contains device ID, boot counter, per-boot sequence, challenge ID, sample interval, fit features, flags and raw sample pairs, followed by HMAC-SHA-256.

Keep these verdicts separate:
1. Message authenticity (HMAC).
2. Freshness/replay (receiver or durable state).
3. Enrollment availability.
4. Physical identity match.
5. Fault/alarm state.

An authenticated message is not proof of physical sensor identity. Fault detection and alarm policy are separate. Authentication does not provide a recovery-token authorization API; recovery remains Role F scope.

## Persistent replay journal requirements — proposal only

The host model uses two 256-byte slots. Secure Data Flash is 4 KB; project review notes the fault logger reserves 62 × 64-byte slots. Mohamed approved the principle of a permanent replay journal with reduced fault-log capacity, but **no address allocation is approved**.

Each slot needs a versioned fixed-size record with magic, format version, length, device ID, boot/freshness state, generation, integrity validation, defined reserved bytes/padding and a commit marker written last. Exact byte offsets, encoding, integrity scheme and marker semantics must be reconciled against the recovered tested source before contract freeze.

Expected behavior:
- Read both slots; validate format, integrity and commit marker before selection.
- If one valid, recover it. If both valid, select newest by a defined non-wrapping generation/counter rule.
- Write only inactive slot; preserve old committed slot; verify new body before marker; commit marker last; read back committed state.
- Torn/uncommitted slot is invalid. Recover previous valid slot.
- Both invalid, storage error or counter exhaustion => fail closed; no volatile zero-counter fallback.
- Durable boot advancement must precede any frame emission after restart.
- No counter wrap without reviewed version migration.

**F/Mohamed must approve** physical address/erase-block allocation, alignment, logger capacity after reservation, key storage, write frequency/endurance and target adapter. Do not erase/program Flash or modify the logger as part of this handoff.

## Authentication interface — proposed, not source API

Secure acquisition creates a bounded measurement window. Secure authentication obtains the provisioned per-device key from a Secure-only provider, durably reserves/advances boot state, authenticates the canonical TSW1 payload and releases only a complete signed frame through checked NSC copy. Key material and raw acquisition buffers must not cross into Non-secure memory or diagnostics.

Suggested status classes: OK, argument/frame invalid, key unavailable, storage error/corrupt state, counter exhausted, freshness failure, tag failure, not ready. These are design categories, not verified names from the missing tested source.

PC verifier should report HMAC, freshness, enrollment, physical identity, fault/alarm and data-origin verdicts separately. The concrete API must be reconciled with the recovered source and V's canonical verifier.

## First enrollment procedure

First physical build starts **UNENROLLED**. No synthetic profile or guessed physical feature values.

One CSV row per attempted measurement window; retain invalid/dropout/poor-fit attempts and reasons. Suggested fields:
`run_id, origin, datetime_timezone, operator, device_id, sensor_label, part_number, lot_id, board_revision, firmware_sha256, fixture_id, ambient_degC, reference_instrument, challenge_id, boot_counter, sequence, sample_count, interval_us, probe_duration_s, recovery_s, condition, clean_window, fit_valid, baseline_ohm, gain_ohm_per_mw, tau_s, flags, raw_path, raw_sha256, notes`

TSW1 v1 feature order and units:
1. baseline resistance: Ω (wire mΩ / 1000);
2. self-heating gain: Ω/mW (wire mΩ/mW / 1000);
3. thermal time constant: s (wire ms / 1000).

V selects clean enrollment windows using predeclared criteria, generates and validates a versioned profile from real measurements, freezes profile/thresholds, then evaluates separate held-out windows. Preserve raw data, checksums, sensor/lot/board/firmware labels and actual trial denominators.

## Full power-cycle replay test card — prepared, NOT TESTED

Requires F/Mohamed-approved firmware, storage layout and target execution plan.

1. Record both journal slots and validity state.
2. Boot; verify durable boot counter advancement before capture readiness.
3. Accept one fresh authenticated frame and record verifier tuple.
4. Verify new journal record, commit marker and readback; preserve old slot.
5. Remove all board power (not software reset).
6. Restart; confirm newest committed state recovered.
7. Resubmit exact prior accepted frame: HMAC may remain valid, freshness must reject as replay; state must not regress.
8. Submit a genuinely newer frame: accept.
9. Exercise approved interruption points, torn body, invalid version/integrity/marker, storage error and exhaustion.
10. Both-invalid/storage failure/exhaustion must fail closed and release no frame.

PASS only with target evidence tied to firmware SHA, board, raw UART frame hashes, slot dumps/hashes, verifier output and run ID. Host simulation or software reset does not satisfy target acceptance.

## Status ledger

| Work | Status | Basis / next acceptance |
|---|---|---|
| Existing HMAC, RFC4231, 11 C tests, C/Python handoff, 41 interruption simulation | PASS (historical host report) | December 3 review; fresh rerun not claimed |
| Exact auth source SHA / branch | BLOCKED / UNVERIFIED | Recover package/history and verify commit |
| Focused source PR | BLOCKED | Exact tested source and full test logs absent from current snapshot |
| TSW1 v1 compatibility | PASS (documented baseline) | Keep frame format unchanged |
| Replay journal requirements | Documentation prepared | Exact record layout/source reconciliation and F approval required |
| Physical Flash addresses | BLOCKED | Mohamed final allocation approval |
| Auth interface | Proposed | Reconcile concrete API against recovered source and V verifier |
| First physical enrollment | NOT TESTED | Real labeled measurements and V review required |
| Full power-off replay rejection | NOT TESTED | Approved target run required |
| Recovery-token authorization | OUT OF SCOPE / NOT IMPLEMENTED | Role F owns recovery |

## Dependencies / next actions

- **Authentication source owner:** recover exact tested source, branch/commit metadata, build instructions and complete test logs; submit focused source PR with checksums.
- **F / Mohamed:** approve Flash layout; own target key/storage adapter, durable boot advancement, integration and target power-cycle execution.
- **V / Shathish:** verify source/verifier compatibility; approve enrollment schema, profile procedure, held-out split and verdict reporting.
- **H / Rohan:** provide real labeled sensor/fixture data; this handoff does not repeat component or ADC validation.

Do not close Issue #8 until the exact tested source PR and required owner decisions/evidence are linked.
