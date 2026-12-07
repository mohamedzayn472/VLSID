# Proposed Fault-Detector Alarm Policy

**7 December handoff.** The host rehearsal supports this proposal. Mohamed’s approval of local clear and the sole Secure LED1 writer remains open. Record the decision before target integration. [Status and dependencies](MASTER_PROGRESS_TRACKER.md)

**Status: PROPOSED — NEEDS APPROVAL — NOT WIRED INTO FIRMWARE.**
**Owner for approval:** the authentication teammate and the project owner.
**Date:** 2026-12-02 · **Scope:** host/synthetic evidence only.

This proposal answers the question the detector deliberately leaves open: *given a
detection result, should the Secure LED1 alarm change state?* The detector reports
facts about the measurement stream. The alarm decision is application/security
policy and belongs here, not in `fault_detection.c`.

Nothing in this proposal changes TSW1 v1, `capture.c`, `gateway.c`,
`hmac_sha256.c`, TrustZone configuration or the wire format. The reference
implementation lives in `firmware/alarm_policy.{c,h}` and
`firmware/fault_monitor.{c,h}` and is compiled and exercised by the host dry run;
it is **not** part of any RA6E2 project image yet.

---

## 1. Recommendation

| Detection source | Severity | Effect on Secure LED1 | Rationale |
|---|---|---|---|
| `RANGE_LOW`, `RANGE_HIGH` | CRITICAL | **Latch on** | A sample outside the configured physical range is a measurement the system must not silently trust. |
| `STUCK` | CRITICAL | **Latch on** | Only evaluated inside an asserted excitation window, where movement is genuinely expected. |
| `TIMEOUT` | CRITICAL | **Latch on** (from `ts_fd_tick()`) | Missing samples during active monitoring means the telemetry stream is stale; a latching alarm makes that visible without fabricating a sample. |
| `RATE` | WARNING | No latch, no clear | A single fast transition can be real (contact, cooling step). Telemetry only. |
| `DRIFT` | WARNING | No latch, no clear | Requires an independent reference; currently disabled (`reference_valid = 0`). Telemetry only. |
| `INTERMITTENT` | WARNING | No latch, no clear | A summary of repeated episodes. It is a trend indicator, not an event. |

**Start with rate, reference drift and intermittent faults as warnings only.**
Promote any of them to latching later only with trace evidence and the owner's
approval.

### Clearing the latch

The latch clears **only** on an explicit, operator-initiated clear request
(`ts_alarm_request_clear`), and only if both hold:

1. the deciding detector result is a **clean sample** — accepted
   (`sample_received == 1` and `timestamp_valid == 1`) and carrying **no**
   critical source **and no warning source**, and
2. at least `clear_after_samples` **consecutive clean accepted samples**
   (default 3) have arrived since the last critical result.

This is deliberate hysteresis. A latch that clears itself the moment a value
returns to range is trivially defeated by an intermittent sensor. The
consecutive-sample requirement also stops a single lucky reading from clearing a
timeout that is still in progress. A warning-bearing sample does **not** count as
a recovery step: it is recorded and increments the warning counters, but it
resets the healthy run to zero and can never clear the latch. A tick can never
satisfy either condition.

### What happens to a warning while latched

A warning **never changes the latch**. While the latch is set, a warning
increments `warnings_while_latched` and the per-category counters, and is
otherwise ignored: the alarm stays on and it does not re-trigger an "alarm
event". It also **does not count as a recovery step** — it resets the healthy
run to zero, so a pending clear has to wait for a fresh run of clean samples.
A warning while the latch is **clear** stays clear (`warning_does_not_alarm`).

This keeps the two decisions separable: the detector result can change without
touching the alarm, and the alarm cannot be dismissed by noise.

---

## 2. Timeout without a new sample

`ts_fd_tick()` is the only path that reports `TIMEOUT`, and it reports it
**once per missing-sample episode**. When it does:

- `result.sample_received == 0`, `result.temperature_mC` is the last accepted
  value (the detector does not fabricate a sample), and
  `result.detection_delay_ms` is the age of that sample.
- The application latches on this result exactly as it would for a critical
  sample: `ts_alarm_observe()` treats a `tick` result as critical and records
  `alarm_from_tick = 1`.

**What the PC can observe in that case — the honest limitation.** Only what the
authenticated channel carries, and TSW1 v1 carries no fault status and will not
be changed. The PC can therefore observe **stalled sequence numbers**: no probe
completes, so `sequence` stops advancing. But it **cannot independently
distinguish a detector timeout from any other cause of missing messages** — an
unplugged sensor, a halted scheduler, a dropped UART frame and a genuine
detector timeout all look the same from outside. Any statement that the PC
detects a timeout is false under TSW1 v1. An application-side out-of-band
diagnostic channel would close the gap, but it is an unresolved decision that
would still not alter the authenticated frame. *[Unresolved — see §6.]*

**Rearming.** The next accepted sample sets `timeout_reported = 0` inside the
detector, so the following gap raises a **fresh** `TIMEOUT` as a new episode and
a **fresh** alarm event. Rearm concerns the *timeout detector* only. It does
**not** clear the alarm latch: the dry run shows the latch still held after
rearm (`timeout_rearmed_latch_held`), and a second missing-sample episode
produces a second timeout (`exactly_two_timeouts`, `alarm_events == 2`).

---

## 3. Interaction with the existing alarm owner

`capture.c` already drives LED1: `ts_start()` and every failure path call
`io->alarm(1)`, and `ts_probe()` sets it from the TSW1 flags
(`TS_POOR_FIT | TS_DRIFT | TS_DROPOUT | TS_ID_MISMATCH | TS_UNENROLLED`).
**TSW1 v1 is unchanged.** That means the fault detector's latch and the capture
path's alarm write the *same* pin from two different owners. Until the owner
decides, the proposal is:

- The detector latch is a **separate state**, never written into TSW1 and never
  derived from TSW1 flags.
- The board layer merges the two before touching GPIO:
  `LED1 = capture_alarm OR detector_latch`. A clear request clears **only** the
  detector latch; it must not clear a capture-path alarm, and vice versa.
- Whichever owner is designated must record the merge rule; two independent
  writers to one pin is not acceptable in the integrated image.

---

## 4. The five proposed firmware rules (for `firmware/fault_detection.c` callers)

1. **One monitor, one clock.** A single `ts_fm` (or bare `ts_fd_state`) is owned
   by the Secure scheduler. Both `ts_fd_process()` and `ts_fd_tick()` receive the
   **same monotonic millisecond counter**. Temperatures are **signed
   milli-degrees Celsius**.
2. **Monitoring starts at the first accepted sample**, not at boot. Before any
   sample the detector has no age to measure.
3. **Excitation windows are explicit.** `ts_fm_excitation_begin()` is called when
   a probe's thermal response window opens, `…_end()` when it closes. Stuck-at is
   evaluated *only* while `excitation_expected` is asserted. A steady temperature
   outside a window is **never** a stuck fault.
4. **Planned pauses are declared and enforced.** Between probes the application
   calls `ts_fm_pause()`; ticks during a planned pause are ignored, so a 40 s gap
   between probes does not raise a timeout. A sample that nevertheless arrives
   while paused is **rejected by `ts_fm_on_sample()`**: it never reaches the
   detector, does not restart monitoring, raises no stuck or timeout fault, and
   does not advance recovery. Rejections are counted in
   `paused_samples_rejected`. `ts_fm_resume()` re-anchors history. An
   **unplanned** gap during active sampling is *not* paused: that is the timeout
   case, and it must still fire.
5. **Warnings do not alarm.** Only CRITICAL results latch; warnings are recorded
   and counted per category. A warning never clears a latch and never advances
   recovery.

---

## 5. Settings to calibrate after the first real trace

These defaults are **test settings**. Nothing below is a claim about the NTC,
the AFE or the board.

| Setting | Default | What the first trace must decide |
|---|---|---|
| `expected_sample_interval_ms` | 250 | Actual ADC cadence and jitter; it bounds the timeout lower limit. |
| `sample_timeout_ms` | 2000 | Largest tolerable gap before the stream is treated as missing (also the minimum for the tick period). |
| `min_temp_mC` / `max_temp_mC` | 0 / 100000 | Real NTC operating range plus a margin; must include the coldest and hottest expected bead. |
| `max_rate_mC_per_s` | 5000 | Fastest *physical* transition (drive step, touch, cooling) so genuine events are not warnings. |
| `stuck_delta_mC` | 20 | ADC noise floor and quantization in m°C — below this, "no movement" is indistinguishable from noise. |
| `stuck_timeout_ms` | 15000 | Longest interval inside an excitation window where a real bead could still look flat. |
| `drift_delta_mC` / `drift_duration_ms` | 1000 / 30000 | **Disabled.** Requires an independent reference; keep `reference_valid = 0` until TMP117 or equivalent exists and is characterised. |
| `intermittent_window_ms` / `intermittent_event_limit` | 10000 / 3 | Episode density that means "flapping" for the installed sensor. |
| `clear_after_samples` | 3 | Consecutive clean samples before an operator clear is honoured. |

**Not changing:** the TSW1 thermal-signature CUSUM in `window.c` stays exactly as
it is; it remains the identity-gated feature-health mechanism, separate from this
stream-level detector.

---

## 6. Unresolved decisions (need you or the auth teammate)

1. **Severity policy.** The table in §1 is a recommendation. Confirm that
   CRITICAL latches and WARNING does not.
2. **Latch clearing authority.** Should the clear come from a physical
   button/bench command, an authenticated host command, or a restart? The
   hysteresis rule is proposed; the *authority* is not.
3. **Capturing a timeout without a new sample.** TSW1 v1 has no fault field. Is
   an application-side diagnostic channel acceptable, or must the PC learn about
   timeouts only from stalled sequence numbers?
4. **Who owns LED1.** `capture.c` and the detector both want the pin; confirm the
   merge rule in §3 and the single writer.
5. **Reference drift.** Confirm it stays disabled until an independent reference
   is available and approved.
6. **Planned-pause declaration.** Confirm the scheduler can reliably bracket
   between-probe gaps with `ts_fm_pause()`/`ts_fm_resume()` on the board, or
   whether the timeout should be replaced by a longer `sample_timeout_ms` and no
   pause concept.

---

## 7. What the dry run shows

`.\thermoseal\check.ps1` now compiles and runs the policy plus a Secure-wiring
compile check. The scenario evidence is regenerated by:

```powershell
py -B .\thermoseal\host\run_alarm_policy_dry_run.py --output .\thermoseal\evidence\synthetic_fault_detection\alarm_policy_run
```

See `docs/ALARM_POLICY_DRY_RUN.md` for the scenario table, the tested commit and
the distilled CSV. Everything there is labelled **host/synthetic**.
