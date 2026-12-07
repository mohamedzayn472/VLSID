# ThermoSeal Authentication Assignment — Immediate Handoff Addendum

**Date:** 2026-12-07  
**Branch:** `docs/authentication-closure-handoff`  
**Purpose:** Close the documentation and procedure portion of Issue #8 without blocking on recovery of the original tested auth source package or full historical test logs.  
**Boundary:** This addendum does not claim to publish source, rerun tests, approve physical Flash addresses, or prove target behavior.

## 1. TSW1 compatibility boundary

TSW1 v1 stays unchanged. The verifier must preserve the canonical field order and units:

| Feature | Meaning | Unit in verifier/profile |
|---|---|---|
| baseline resistance | Sensor baseline | Ω |
| self-heating gain | Resistance change per applied power | Ω/mW |
| thermal time constant | Exponential response time | s |

If source/wire values are expressed as mΩ, mΩ/mW or ms, conversion to Ω, Ω/mW and s must be explicit and applied exactly once. Do not silently reorder features or change units.

The authenticated frame is evidence of message integrity/authenticity; it is not by itself evidence of freshness, enrollment or physical identity.

## 2. Separate verifier verdicts — synthetic acceptance examples

These are illustrative test vectors, not measured results or a substitute for the canonical verifier run.

| Case | HMAC | Freshness | Enrollment | Profile match | Expected overall result |
|---|---|---|---|---|---|
| A — fresh enrolled sample | VALID | NEW | ENROLLED | MATCH | ACCEPT |
| B — replay of previously accepted frame | VALID | REPLAY | ENROLLED | MATCH | REJECT: freshness |
| C — authenticated message from device with no profile | VALID | NEW | UNENROLLED | N/A | REJECT / HOLD: enrollment required |
| D — fresh enrolled device, sample outside identity threshold | VALID | NEW | ENROLLED | MISMATCH | REJECT / FLAG: identity mismatch |
| E — altered payload with original tag | INVALID | not evaluated | any | not evaluated | REJECT: authentication |
| F — invalid or unavailable persistent state | not emitted | state unavailable | any | not evaluated | FAIL CLOSED |

The verifier should emit distinct fields, not collapse all failures into one generic “bad authentication” result. Suggested output keys: `hmac_verdict`, `freshness_verdict`, `enrollment_verdict`, `identity_verdict`, `fault_verdict`, `overall_verdict`, `reason_code`. These are documentation-level suggested names; reconcile with V/Shathish’s actual verifier API before integration.

## 3. Clean-window CSV and profile procedure

One row represents one attempted measurement window, including rejected attempts. Do not discard bad fits, dropouts or unstable windows; record the reason.

Recommended CSV header:

```csv
run_id,origin,datetime_timezone,operator,device_id,sensor_label,part_number,lot_id,board_revision,firmware_sha256,fixture_id,ambient_degC,reference_instrument,challenge_id,boot_counter,sequence,sample_count,interval_us,probe_duration_s,recovery_s,condition,clean_window,fit_valid,baseline_ohm,gain_ohm_per_mw,tau_s,flags,raw_path,raw_sha256,notes
```

Procedure:
1. Start the first physical build in **UNENROLLED** state; do not preload synthetic or guessed sensor identity values.
2. Record device, sensor, lot, board, firmware, fixture, ambient conditions and reference instrument for every run.
3. Capture raw samples and metadata; hash the raw file and link it to the CSV row.
4. Apply clean-window and fit-valid rules set by V before looking at identity results. Keep rejected rows with exclusion reasons.
5. Use only real, labeled measurements to build a versioned profile. Document profile ID/version, source run IDs, feature order/units, threshold method, sample count and acceptance limits.
6. Freeze profile and threshold version before evaluating held-out data. Keep enrollment/training windows separate from verifier acceptance windows.
7. Report each synthetic verdict category separately, then report physical enrollment only after real capture and owner review.

## 4. Persistent freshness storage — allocation decision table

The replay journal must survive complete power loss and must not fall back to a volatile zero state. Two alternating slots are proposed; exact addresses are intentionally unassigned pending F/Mohamed approval.

| Region | Proposed purpose | Allocation / decision |
|---|---|---|
| Freshness slot A | Versioned durable boot/freshness state | Address and erase-block TBD; owner approval required |
| Freshness slot B | Alternate committed copy for atomic update/recovery | Address and erase-block TBD; owner approval required |
| Provisioning/key storage | Device identity and protected key reference/material | Exact region and Secure-only access TBD |
| Persistent fault log | Existing diagnostic records | Preserve existing logger contract; capacity after journal reservation TBD |
| Reserved / future | Alignment, migration or future format space | TBD by target layout review |

Slot requirements: fixed-size versioned record; magic/length/version; device ID; generation and freshness state; integrity validation; defined reserved bytes; commit marker written last. Update inactive slot, verify record body, commit, read back; retain prior valid slot. If both slots invalid, storage fails or counter exhausts, fail closed. Never emit an authenticated frame before durable boot advancement.

**No physical address, erase block, reduced logger capacity, key-storage placement or target implementation is approved by this document.**

## 5. First enrollment acceptance criteria

Enrollment is a later physical milestone. Mark it PASS only when all conditions below are satisfied:

- [ ] Build boots as UNENROLLED and rejects identity acceptance until a reviewed profile is loaded.
- [ ] Real labeled bead/sensor capture is traceable to run IDs, sensor/lot/board/firmware and fixture.
- [ ] CSV schema, feature order, units, clean-window rule and fit-valid rule are approved by V.
- [ ] Raw files and CSV metadata are retained with checksums; exclusions and denominator are reported.
- [ ] Profile is generated from approved clean windows, versioned, and frozen before held-out testing.
- [ ] Freshness, enrollment and profile-match verdicts are demonstrated independently.
- [ ] Matching profile accepts within the approved criteria; mismatched profile rejects/flags under approved criteria.
- [ ] Verifier output, profile hash/version, test data hashes and run ID are attached to the evidence record.

## 6. Full-power-off replay acceptance

This is **NOT TESTED**. Software reset or host simulation is not target acceptance.

1. Record both journal slots and their validity.
2. Boot and verify durable boot/freshness advancement before capture readiness.
3. Submit a fresh authenticated frame and save its exact bytes/hash and verifier result.
4. Confirm journal write, commit marker and readback; preserve the prior committed slot.
5. Remove all board power, then restart.
6. Confirm newest valid journal state recovered without regression.
7. Replay the exact previously accepted frame: tag may still validate, but freshness must reject it.
8. Submit a genuinely newer frame and confirm acceptance.
9. Exercise approved interrupted-write, torn-record, corrupt-version/integrity/marker, storage-failure and exhaustion cases.
10. Both-invalid or storage-failure conditions must fail closed and release no frame.

Target PASS evidence must include board identity, firmware SHA, run ID, UART/frame hashes, slot dump or hashes, verifier output and recorded power-off/restart steps.

## 7. Status and ownership

| Item | Status | Owner / next step |
|---|---|---|
| TSW1 v1 boundary and feature order/units documented | DOCUMENTED | V/Shathish review against canonical verifier |
| Separate synthetic verdict cases | DOCUMENTED / SYNTHETIC ONLY | V to map to actual API/output |
| CSV and profile loading procedure | DOCUMENTED PROPOSAL | V to approve criteria and fields |
| First build starts UNENROLLED | REQUIRED | Mohamed/board integration |
| Two-slot replay journal requirements | DOCUMENTED PROPOSAL | F/Mohamed approve concrete layout |
| Physical Flash addresses and logger reservation | BLOCKED | F/Mohamed decision |
| Original source publication and exact source SHA | OUTSIDE THIS DOCUMENT / OMITTED PER CURRENT REQUEST | Source PR not claimed |
| Historical host tests | REPORTED PASS, NOT RERUN HERE | December 3 review reference only |
| First physical enrollment | NOT TESTED | Labeled bead data, V review |
| Full-power-off replay rejection | NOT TESTED | Approved target test |
| Recovery-token authorization | OUT OF SCOPE | Role F |

## 8. Closure statement

This addendum completes a written authentication-to-verifier and first-enrollment handoff proposal, including synthetic verdict expectations, measurement CSV/profile workflow, replay journal requirements, storage decision table and target acceptance criteria. It does **not** complete the source-publication requirement, obtain owner approval for physical storage allocation, or claim hardware/test results. Issue #8 should remain open until the required source and target evidence/owner decisions are independently satisfied.
