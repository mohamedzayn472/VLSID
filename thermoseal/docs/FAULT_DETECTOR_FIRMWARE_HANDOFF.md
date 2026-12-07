# Firmware Integration Handoff — Fault Detector + Alarm Policy

**7 December handoff.** The portable handoff was recovered in PR #12. Mohamed owns the next decision on sole LED1 ownership. Bench acceptance needs both source demands and the observed LED transition on the same run. [Status and dependencies](MASTER_PROGRESS_TRACKER.md)

**Status:** proposed, host-tested. **Not** flashed, **not** wired into
`capture.c`/`gateway.c`, **not** approved by the authentication owner.
**Revision:** PR #7 head `a26cff2` plus the handoff commit on
`feature/fault-detector-alarm-handoff`.
**Evidence:** host/synthetic only. The board run starts after the remaining parts
arrive on 2026-12-07.

Everything here builds on the detector that passed in PR #7. No detector code
changed; no TSW1 v1 code changed.

---

## 1. Where the Secure application owns state and calls the detector

Four files are added, all proposed:

| File | Role |
|---|---|
| `firmware/fault_detection.{c,h}` | **Unchanged from PR #7.** The detector. |
| `firmware/alarm_policy.{c,h}` | Proposed latch policy. Owns latch + counters, nothing else. |
| `firmware/fault_monitor.{c,h}` | Proposed adapter. Owns the single `ts_fd_state`, calls the detector and the policy. |
| `firmware/secure_app_fault_monitor_wiring.c` | Proposed call sites. Host-tested with a virtual clock and LED. Bind the Secure capture alarm callback to ts_app_capture_alarm and serialize calls in the Secure task. |

### Single owner of `ts_fd_state`

`ts_fm` contains exactly one `ts_fd_state`:

```c
typedef struct {
    ts_fd_state fd;                 /* the only detector state in the image */
    ts_alarm_state alarm;           /* latch + evidence counters */
    ...
    uint8_t excitation_expected;
    uint8_t paused;
} ts_fm;
```

The Secure scheduler holds one `ts_fm` (file-scope `static ts_fm s_monitor;` in
the wiring). There must be no second copy: two states would each see only half
the stream.

### Initialisation — once, at Secure boot

```c
void ts_app_fault_monitor_init(void)
{
    ts_fm_config cfg;
    ts_fd_config_default(&cfg.fd);
    ts_alarm_config_default(&cfg.alarm);
    (void)ts_fm_init(&s_monitor, &cfg);   /* validates both configs */
}
```

`ts_fm_init()` calls `ts_fd_init()` and `ts_alarm_init()`. If either rejects its
configuration it returns 0 and leaves nothing half-initialised. Replace the
defaults with the calibrated values from §5 of the policy proposal.

### Per-sample call

```c
void ts_app_fault_monitor_on_sample(int32_t temp_mC)
{
    ts_fd_result result;
    int latched;
    (void)ts_fm_on_sample(&s_monitor, temp_mC, ts_board_now_ms(),
                          0 /* reference_valid */, 0 /* reference_mC */,
                          &result, &latched);
    update_alarm_output(); /* capture demand OR detector latch */
}
```

- `temp_mC` is **signed milli-degrees Celsius**: 25 °C is `25000`, −5 °C is
  `-5000`. The ADC/AFE conversion is the caller's job; the detector never sees
  raw counts.
- `ts_board_now_ms()` is the **one monotonic millisecond clock** used for both
  calls. Do not derive a second time base from an interrupt counter or the probe
  loop.
- `reference_valid = 0` until an independent reference is available; drift then
  stays disabled.

### Periodic call — even with no sample

```c
void ts_app_fault_monitor_tick(void)
{
    ts_fd_result result;
    int latched;
    (void)ts_fm_tick(&s_monitor, ts_board_now_ms(), &result, &latched);
    update_alarm_output(); /* capture demand OR detector latch */
}
```

`ts_fm_tick()` calls `ts_fd_tick()`. The tick period must be shorter than
`sample_timeout_ms` (default 2000 ms) or a timeout can be reported late. A
suggested period is the sample cadence, 250 ms.

---

## 2. When monitoring starts, excitation, and intentional pauses

**Monitoring starts on the first accepted sample.** `ts_fd_tick()` has no age to
measure before that; the adapter sets `monitoring_started` on the first
`ts_fm_on_sample()` that the detector accepts.

**A steady temperature outside an excitation window can never raise a stuck
fault.** The detector only evaluates stuck-at when `excitation_expected` is
non-zero. That is asserted and released by the application:

```c
ts_app_fault_monitor_excitation_begin();  /* probe thermal window opens */
/* ... samples drive the bead ... */
ts_app_fault_monitor_excitation_end();    /* window closes */
```

`ts_fm_excitation_begin()` also calls `ts_fd_reset()`. That re-anchors the stuck
timer so a window boundary is not mistaken for continuous flatness.

**Intentional pauses between probes are declared, not inferred.**

```c
ts_app_fault_monitor_pause();   /* last sample of this probe is in */
 /* known gap: no samples expected */
ts_app_fault_monitor_resume();  /* first sample of the next probe */
```

While paused, `ts_fm_tick()` returns without consulting the detector, so a 40 s
gap between probes produces **no timeout**. Resume clears temporal history.

**A sample that arrives while paused is rejected, not processed.** The pause
contract is enforced inside `ts_fm_on_sample()`, not merely documented. Such a
sample never reaches `ts_fd_process()`, does not set `monitoring_started`, raises
no stuck or timeout fault, and does not advance alarm recovery. Each rejection is
counted in `paused_samples_rejected`. That is tested in
`planned_pause_sample_arrival`: two deliberate deliveries during a declared pause
are rejected and counted, and the first sample after resume is processed normally
with timeout detection re-armed.

The distinction matters and is the reason this is application state, not
detector state: a **planned** gap must be silent, while an **unplanned** gap
(the sensor or AFE stops delivering mid-run) must still raise `TIMEOUT`. The
scheduler therefore pauses only around gaps it controls. If the scheduler cannot
reliably bracket a gap, do not pause — accept the timeout, or raise
`sample_timeout_ms` beyond the longest planned gap (see §6 of the policy
proposal).

---

## 3. Settings to calibrate after the first real trace

Defaults are test settings; see `docs/ALARM_POLICY_PROPOSAL.md` §5 for the full
table and what each trace must decide. Summary:

| Setting | Default (test) | Calibrate from |
|---|---|---|
| sample cadence (`expected_sample_interval_ms`) | 250 ms | measured ADC cadence + jitter |
| timeout (`sample_timeout_ms`) | 2000 ms | tolerable gap, tick period |
| valid range (`min_temp_mC` / `max_temp_mC`) | 0 / 100000 m°C | real bead operating envelope |
| rate limit (`max_rate_mC_per_s`) | 5000 | fastest physical transition |
| stuck threshold (`stuck_delta_mC`) | 20 m°C | noise floor / quantization |
| stuck window (`stuck_timeout_ms`) | 15000 ms | longest plausible flat stretch in a window |
| alarm clear hysteresis (`clear_after_samples`) | 3 | observed stability after recovery |

**Reference-based drift stays disabled** (`reference_valid = 0`) until an
independent temperature reference exists and is approved. **The existing TSW1
thermal-signature CUSUM in `window.c` stays in place** and unchanged.

---

## 4. Alarm behaviour (proposed — see the policy document)

- CRITICAL results latch Secure LED1: range, stuck, timeout.
- WARNING results (rate, drift, intermittent) never latch and never clear.
- Only a **clean** accepted sample advances recovery: a warning-bearing sample
  is recorded but resets the healthy run, and a clear request is denied while
  the most recent result is not clean.
- Clear requires an explicit request **and** `clear_after_samples` consecutive
  clean accepted samples.
- A timeout reported by a tick latches even though no sample exists; the next
  valid sample rearms timeout detection but **not** the latch.

The policy document carries the recommendation table, the timeout/PC-observability
question and the six unresolved decisions that need the auth teammate.

---

## 5. Build and test status

| Check | Method | Result |
|---|---|---|
| Existing preflight at PR #7 | `.\thermoseal\check.ps1` | PASS (all prior checks + fault-detector unit tests) |
| Proposed policy + wiring added to preflight | `.\thermoseal\check.ps1` | PASS |
| Policy dry run, 11 scenarios | `host/tests/test_alarm_policy.c` | PASS, 664 observations, 0 failures |
| Secure wiring compiles, host | `-Wall -Wextra -Werror` | PASS |
| Secure wiring compiles, Cortex-M33 CMSE | `arm-none-eabi-gcc -mcpu=cortex-m33 -mcmse` | PASS |
| New modules cross-compile, Cortex-M33 | same | PASS (`data 0`, `bss 0` per object) |
| Strict CSV validation of all three evidence CSVs | `csv.DictReader` in the runner | PASS |

Not done: no board, no flash, no ADC, no thermistor, no target timing.

---

## 6. Applying to the integration branch

The four proposed files are additive. Nothing in PR #7's detector or in TSW1 v1
is edited.

```sh
git checkout -b feature/fault-detector-alarm-handoff <pr7-head>
# add firmware/alarm_policy.{c,h}, firmware/fault_monitor.{c,h},
#     firmware/secure_app_fault_monitor_wiring.c,
#     host/tests/test_alarm_policy.c, host/tests/check_fault_monitor_build.c,
#     host/run_alarm_policy_dry_run.py
# modify host/preflight.py (two added blocks + PASS line)
.\thermoseal\check.ps1
```

The Secure project must then add `alarm_policy.c`, `fault_monitor.c` and (once
reviewed) `secure_app_fault_monitor_wiring.c` — **not** the host test files.
