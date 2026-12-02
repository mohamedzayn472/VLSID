# Host Dry Run — Proposed Alarm Policy

**Evidence label: host/synthetic.** Synthetic temperatures and a synthetic
monotonic millisecond clock. No ADC, no AFE, no thermistor, no board.

This run proves the *policy logic* and that the proposed call sites compile. It
does not prove analog accuracy, target timing, TrustZone placement, or anything
about the physical bead.

---

## 1. How to reproduce

```powershell
# from the repository root
.\thermoseal\check.ps1

# regenerate the scenario evidence directory
py -B .\thermoseal\host\run_alarm_policy_dry_run.py `
     --output .\thermoseal\evidence\synthetic_fault_detection\alarm_policy_run
```

`check.ps1` runs the existing preflight plus:

| Added check | Source | What it proves |
|---|---|---|
| Alarm policy dry run | `host/tests/test_alarm_policy.c` | The five required behaviours below. |
| Secure wiring compile + run | `host/tests/check_fault_monitor_build.c` | The proposed call sites are valid, warning-free C11. |
| Cortex-M33 / CMSE build | `arm-none-eabi-gcc -mcmse` (manual, see §5) | The same sources build for the target ABI. |
| Fresh/duplicate TSW1 verdicts | `host/run_alarm_policy_dry_run.py` | PC freshness decision is recorded separately from detector state. |

---

## 2. Scenario table

Cadence 250 ms. All temperatures in milli-degrees Celsius. `latched` is the
proposed Secure LED1 state.

| # | Case | What the log must show | Where |
|---|---|---|---|
| 1 | Healthy stream and intentional idle | No alarm during normal samples, the declared 40 s between-probe pause, or a steady pre-excitation resume. | `healthy_stream_and_intentional_idle` |
| 2 | Missing samples and recovery | Exactly one timeout at 2000 ms age; latch set and held through the episode; next sample rearms timeout but keeps latch; a second episode gives a second timeout and a second alarm event. | `missing_samples_and_recovery` |
| 3 | Steady temperature | No stuck while idle (no excitation); stuck at the 15 s excitation threshold; latch held after excitation release. | `steady_temperature` |
| 4 | Range fault and warning | Range-high latches; a rate warning while latched leaves the latch and alarm-event count intact; operator clear after a clean run; a warning while clear does not alarm. | `range_fault_and_warning` |
| 5 | Fresh and duplicate TSW1 fixtures | `normal` and `jitter` accepted once, rejected on replay; `different_unit` accepted with `identity_mismatch`; `recovery` accepted with `drift`. Verdicts are in a separate CSV. | `tsw1_fixture_verdicts.csv` |

The full per-observation table is `alarm_policy_samples.csv` (593 rows, one per
sample or tick). The distilled table below is what an integrator should read.

---

## 3. Distilled evidence

### 3.1 Key detector/alarm events (`alarm_policy_key_events.csv`)

```
scenario,timestamp_ms,event,observed_flags_hex,severity,temperature_mC,rate_mC_per_s,reference_present,sample_received,timestamp_valid,alarm_latched,expected,verdict
healthy_stream_and_intentional_idle,12250,idle_tick,0x00,0,0,0,0,0,1,0,planned_pause_bounds,PASS
healthy_stream_and_intentional_idle,52000,idle_tick,0x00,0,0,0,0,0,1,0,planned_pause_bounds,PASS
healthy_stream_and_intentional_idle,60500,summary,0x00,0,26000,160,0,1,1,0,alarm_clear,PASS
missing_samples_and_recovery,2000,timeout_first,0x00,0,0,0,0,0,1,1,timeout_at_2000ms,PASS
missing_samples_and_recovery,8000,latch_held,0x00,0,0,0,0,0,1,1,alarm_latched_through_episode,PASS
missing_samples_and_recovery,8250,rearmed,0x00,0,25000,0,0,1,1,1,timeout_rearmed_latch_held,PASS
missing_samples_and_recovery,11000,steady_latched,0x00,0,25000,0,0,1,1,1,no_stuck_latch_still_held,PASS
missing_samples_and_recovery,11000,operator_clear,0x00,0,25000,0,0,1,1,0,alarm_cleared,PASS
missing_samples_and_recovery,13000,timeout_second,0x10,2,25000,0,0,0,1,1,critical_latch,PASS
missing_samples_and_recovery,14000,two_timeouts,0x00,0,0,0,0,0,1,1,exactly_two_timeouts,PASS
steady_temperature,45250,stuck_threshold,0x08,2,30000,0,0,1,1,1,stuck_critical_latch,PASS
steady_temperature,54000,released,0x00,0,30000,0,0,1,1,1,no_stuck_latch_held,PASS
steady_temperature,54000,operator_clear,0x00,0,30000,0,0,1,1,0,alarm_cleared,PASS
range_fault_and_warning,250,range_high,0x06,2,130000,420000,0,1,1,1,critical_latch,PASS
range_fault_and_warning,275,recovery_ramp_high,0x02,2,129900,-4000,0,1,1,1,range_high_persists,PASS
range_fault_and_warning,25275,recovery_ramp_in_range,0x00,0,29900,-4000,0,1,1,1,in_range_no_new_critical,PASS
range_fault_and_warning,25525,recovery_ramp_in_range,0x00,0,28900,-4000,0,1,1,1,in_range_no_new_critical,PASS
range_fault_and_warning,26750,rate_warning_while_latched,0x04,1,35000,19157,0,1,1,1,warning_leaves_latch_intact,PASS
range_fault_and_warning,28000,operator_clear,0x00,0,25000,0,0,1,1,0,alarm_cleared,PASS
range_fault_and_warning,28250,rate_warning_while_clear,0x04,1,40000,60000,0,1,1,0,warning_does_not_alarm,PASS
```

Reading notes:

- `timeout_first` carries `0x00` because that row was emitted after the detector
  had already consumed the timeout; the actual `0x10` timeout row is at the same
  timestamp in `alarm_policy_samples.csv`. The latch was still set at 2000 ms.
- `rate_mC_per_s` is negative on the recovery ramp, i.e. −4 °C/s, below the
  default 5 °C/s limit, so recovery produces no rate warning.
- The `0x04` rows show a warning both while latched (latch stays 1) and while
  clear (latch stays 0).

### 3.2 TSW1 freshness verdicts (`tsw1_fixture_verdicts.csv`)

```
fixture,sha256,first_attempt,verifier_flags,verifier_sequence,second_attempt,second_error
normal,ecf8958bcc905625a316afd60e14a9b2acafb81f7855f23f1b2de566ae93dbea,ACCEPT,probe|synthetic,1,REJECT,stale boot or sequence
jitter,038c947f6508c81ecb1fe37065d33dfb2d1cce1ba9bd61977b2e12f3835b5cad,ACCEPT,probe|synthetic,2,REJECT,stale boot or sequence
different_unit,b6bccffdd0ffca7590e38b72a0f576aea3dbe75e46f6d17819f6e04bb9a9e1c5,ACCEPT,probe|identity_mismatch|synthetic,6,REJECT,stale boot or sequence
recovery,e3f2bf0a6bb48163a67070a4d530a982c374dfdd3ebfae4ad88120349a0d70db,ACCEPT,probe|drift|synthetic,9,REJECT,stale boot or sequence
```

The authentication verdict (`ACCEPT`/`REJECT`, freshness) is recorded **in its
own file** and is not derived from the detector result. A detector fault does not
change a verifier verdict, and a verifier rejection does not set the alarm latch
in this dry run.

### 3.3 Summary (`alarm_policy_summary.json`)

`alarm_policy_result: PASS`, `tsw1_verifier_result: PASS`,
`alarm_policy_rows: 593`, `alarm_policy_key_events: 21`.

---

## 4. What this does not prove

- The temperatures and clock are synthetic; the AFE/ADC conversion to milli-
  degrees Celsius is not implemented here.
- The policy is proposed and unapproved; nothing writes GPIO in this test.
- TSW1 v1 is unchanged and carries no fault status, so a PC cannot observe a
  timeout without an out-of-band channel (an open decision).
- The capture path already drives LED1; the merge rule is proposed, not built.
- No board, no flash, no target timing.

---

## 5. Cortex-M33 / CMSE build of the proposed modules

```sh
ARM=D:/Renesas/toolchains/gcc_arm/arm-gnu-toolchain-13.2.Rel1-mingw-w64-i686-arm-none-eabi/bin/arm-none-eabi-gcc.exe
"$ARM" -mcpu=cortex-m33 -mthumb -mfloat-abi=soft -std=c11 -O2 -Wall -Wextra \
       -Werror -mcmse -I thermoseal/firmware \
       -c thermoseal/firmware/fault_detection.c   -o fd.o
"$ARM" -mcpu=cortex-m33 -mthumb -mfloat-abi=soft -std=c11 -O2 -Wall -Wextra \
       -Werror -mcmse -I thermoseal/firmware \
       -c thermoseal/firmware/alarm_policy.c     -o ap.o
"$ARM" -mcpu=cortex-m33 -mthumb -mfloat-abi=soft -std=c11 -O2 -Wall -Wextra \
       -Werror -mcmse -I thermoseal/firmware \
       -c thermoseal/firmware/fault_monitor.c    -o fm.o
```

Observed sizes (object files, no linking into the board image):

| Object | text | data | bss |
|---|---:|---:|---:|
| `fault_detection.o` | 1372 | 0 | 0 |
| `alarm_policy.o` | 464 | 0 | 0 |
| `fault_monitor.o` | 688 | 0 | 0 |

All three compile clean with `-Werror` and link-free state (`data 0`, `bss 0`),
consistent with PR #7's detector.
