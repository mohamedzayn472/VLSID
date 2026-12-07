# ThermoSeal Fault Detector ↔ Authentication Interface Proposal

**7 December handoff.** The authentication teammate owns the reproducible source and host procedure. The published review covers measurement HMAC and simulated freshness. Give Mohamed record geometry, durable success semantics, interruption behavior and provisioning assumptions for review. Recovery-token authorization and exact Flash allocation remain open. [Status and dependencies](MASTER_PROGRESS_TRACKER.md)

**Status: PROPOSED — NOT APPROVED — NOT A CONTRACT.**
This document is a proposal for review by the authentication teammate and the
project owner. It is **not** an agreed interface, and no part of it is
implemented against authenticated telemetry. In particular, **TSW1 v1 is
unchanged** and no fault status has been added to the authenticated frame.

The detector can be implemented and tested independently of this decision. Only
the *integration boundary* below is blocked on approval.

## 1. The four statuses must stay distinct

| Status | Owner | Meaning |
|---|---|---|
| **Detection result** | Fault detector (`ts_fd_result`) | What the sensor stream looks like: `fault_flags`, `severity`, `timestamp_valid`, `reference_present`. A statement about the measurement, not about the system. |
| **Alarm decision** | Application / security policy | Whether the detection result should raise an alarm. Deliberately **not** the detector's decision. |
| **Authentication status** | Authentication layer | Whether a window/bead is authentic. Existing `TS_ID_MISMATCH`, `TS_UNENROLLED`, `TS_DRIFT` semantics. Unchanged by this proposal. |
| **Telemetry status** | TSW1 owner | What is carried in the authenticated frame. Unchanged (v1) unless the owner approves a versioned change. |

**A detected fault does not automatically imply an alarm, and an alarm does not
imply an authentication failure.** These are separate decisions.

## 2. Detector entry points (agreed surface, unchanged by policy)

```c
int ts_fd_process(ts_fd_state *state,
                  int32_t temperature_mC,
                  uint32_t timestamp_ms,
                  int excitation_expected,
                  int reference_valid,
                  int32_t reference_mC,
                  ts_fd_result *result);

int ts_fd_tick(ts_fd_state *state,
               uint32_t now_ms,
               ts_fd_result *result);
```

`ts_fd_result` carries `fault_flags`, `severity`, `temperature_mC`,
`rate_mC_per_s`, `reference_error_mC` (only meaningful when
`reference_present`), `detection_delay_ms`, `sample_received`,
`reference_present`, and `timestamp_valid`.

## 3. Decisions requiring teammate + owner approval

Each row states the **proposal** (a recommendation, not a decision) and the
decision that must be recorded before integration.

| # | Question | Proposed default | Owner must decide |
|---|---|---|---|
| 1 | Which fault categories trigger the alarm? | `CRITICAL` only (range, stuck, timeout) *may* alarm; `WARNING` (rate, drift, intermittent) is telemetry-only. | Which categories alarm |
| 2 | All faults, or only selected severity levels? | Selected severity levels (`CRITICAL`), not "any fault". | Severity policy |
| 3 | How is sensor timeout reported when no sample arrives? | `ts_fd_tick()` emits one `TIMEOUT` event per missing-sample episode; the **application/auth layer latches** it. No sample is fabricated. | Latching/persistence policy |
| 4 | How is fault status represented? | A four-state status enum `NONE / DETECTED / ALARM / ACKED` kept separate from `severity`. | Representation |
| 5 | Does fault status belong in authenticated telemetry? | Proposed: **no** in TSW1 v1. Use an application-side status channel. | Wire/protocol decision |
| 6 | Which module owns fault status and alarm state? | Detector owns detection result; **application/auth owns alarm and authentication state**. | Ownership |
| 7 | How does the auth layer consume detector results? | Auth calls `ts_fd_process`/`ts_fd_tick`, reads `ts_fd_result`, applies its own policy. Detector never asserts an alarm. | Consumption contract |

### 3a. Filled-in recommendation, 2026-12-02

[`docs/ALARM_POLICY_PROPOSAL.md`](ALARM_POLICY_PROPOSAL.md) turns rows 1-3 and
6-7 into a concrete, host-tested proposal with an explicit latch/clear rule:

| # | Recommendation now | Status |
|---|---|---|
| 1 | Range, stuck and timeout **latch** Secure LED1. Rate, drift and intermittent are **warnings only**. | proposed |
| 2 | Only `CRITICAL` latches; `WARNING` is recorded but never changes the latch. | proposed |
| 3 | A timeout tick **latches** on the application side. The next valid sample rearms timeout detection, not the latch. Clear needs an explicit request plus `clear_after_samples` clean samples. | proposed |
| 4 | Implementation uses `TS_ALARM_CLEAR`/`TS_ALARM_LATCHED` plus a sticky `cause` and evidence counters in `firmware/alarm_policy.h`, kept separate from `severity`. | proposed |
| 5 | Still **no** fault field in TSW1 v1. | unchanged |
| 6 | Policy module owns the latch; the board layer merges it with the existing `capture.c` alarm writer. | **needs decision** |
| 7 | `firmware/fault_monitor.{c,h}` is the adapter that calls the detector and the policy and returns `latched`. | proposed |

New open item: **`capture.c` already drives LED1** from the TSW1 flags. Two
owners for one pin is not acceptable; `ALARM_POLICY_PROPOSAL.md` §3 proposes
`LED1 = capture_alarm OR detector_latch` and asks the owner to confirm the single
writer. Until then the detector latch stays a separate state.

### 3b. Timeout observability under TSW1 v1

TSW1 v1 carries **no fault status** and is not being changed. The PC can observe
**stalled sequence numbers**, but that is not a timeout detector: any cause of
missing messages looks identical from outside. A detector timeout is therefore
**not independently observable by the PC** today. An out-of-band diagnostic
channel is proposed but unapproved. This is recorded as an unresolved decision,
not as working capability.

## 4. Hard boundaries until approval

- Do **not** change `window.c`, `capture.c`, `gateway.c`, `hmac_sha256.c`,
  TrustZone configuration, hardware drivers, or the TSW1 v1 wire format.
- Do **not** add fault bits to the authenticated frame.
- Do **not** make the detector call `alarm()`; alarm policy belongs to the
  application/security layer.
- Record approval (name, date, decision) in this document or the decision log
  before any integration work begins.
