# Fault Detection Runbook

**7 December handoff.** Use the published alarm rehearsal for software evidence. Rohan records physical drift and dropout conditions after the electrical baseline. Mohamed owns output policy and integration. Preserve recovery observations and all failed attempts. [Status and dependencies](MASTER_PROGRESS_TRACKER.md)

## 0. Evidence status in this environment

This revision was prepared on a Windows host that had:

- **Yes:** `arm-none-eabi-gcc 13.2.1` (Cortex-M33 cross-compiler), Python 3.14
  with matplotlib/numpy, Node.js.
- **No host C compiler** was installed by default (no gcc/clang/cc/MSVC/MinGW on
  PATH), and no instruction-set simulator.

To run the native checks the host must find a C compiler. On this laptop that is
provided out of band: `zig` 0.17.1 (bundled clang 22.1) is installed and exposed
as `gcc` through a small launcher. That shim is **not part of the repository** and
is not delivered; it only fills the `shutil.which("gcc")` slot. With it on PATH:

```powershell
.\thermoseal\check.ps1
```

passes end to end, including the fault-detector unit tests, the proposed alarm
policy dry run and the Secure-wiring compile check. Without a host compiler,
`check.ps1` still runs the Python identity tests and then stops at the C11
compiler probe. Use `host/run_supported_checks.py` for the no-compiler subset.

## 1. Run the complete host preflight

From the `VLSID-main` repository root in PowerShell:

```powershell
.\thermoseal\check.ps1
```

This retains the existing ThermoSeal checks and additionally compiles/runs:

- `host/tests/test_fault_detection.c` — the detector unit tests from PR #7.
- `host/tests/test_alarm_policy.c` — the proposed alarm policy dry run.
- `host/tests/check_fault_monitor_build.c` — the proposed Secure wiring, compiled
  and executed against stubs.

Expected tail of the log:

```
PASS: ThermoSeal portable fault-detection unit tests
RESULT: PASS (0 failure(s), 664 rows)
PASS: proposed alarm policy dry run (host/synthetic)
PASS: native C build, portable fault detector, proposed alarm policy + Secure wiring, ...
```

## 2. Run only the fault-detection unit tests

```sh
gcc -std=c11 -O2 -Wall -Wextra -Werror \
  -I thermoseal/firmware \
  thermoseal/firmware/fault_detection.c \
  thermoseal/host/tests/test_fault_detection.c \
  -o test_fault_detection
./test_fault_detection
```

Expected: `PASS: ThermoSeal portable fault-detection unit tests`.

## 2a. Run only the proposed alarm policy dry run

```sh
gcc -std=c11 -O2 -Wall -Wextra -Werror -I thermoseal/firmware \
  thermoseal/firmware/fault_detection.c \
  thermoseal/firmware/alarm_policy.c \
  thermoseal/firmware/fault_monitor.c \
  thermoseal/host/tests/test_alarm_policy.c -o alarm-policy-check
./alarm-policy-check            # one-line PASS/FAIL summary on stdout
./alarm-policy-check --csv      # pure CSV on stdout; summary goes to stderr
```

Expected: `RESULT: PASS (0 failure(s), 664 rows)` and
`PASS: proposed alarm policy dry run (host/synthetic)`.

With `--csv`, stdout is exactly one header plus one row per observation, so the
file parses with `csv.DictReader` and contains no PASS/FAIL text. The summary is
written to stderr and appears in `build_log.txt`.

## 2b. Regenerate the scenario evidence directory

```powershell
py -B .\thermoseal\host\run_alarm_policy_dry_run.py `
     --output .\thermoseal\evidence\synthetic_fault_detection\alarm_policy_run --force
```

Writes the key-event CSV, the TSW1 fresh/duplicate verdict CSV, the summary JSON
and the build log. All three CSVs are validated with `csv.DictReader` before the
script exits; a validation failure fails the run. See
`docs/ALARM_POLICY_DRY_RUN.md`.

## 2c. Run the logic-model checks (no C compiler needed)

```powershell
py -B .\thermoseal\host\analysis\logic_model_regression.py --output .\thermoseal\evidence\synthetic_fault_detection\logic_model_local
py -B .\thermoseal\host\analysis\logic_model_scenarios.py --labeled .\thermoseal\evidence\synthetic_fault_detection\host_run_20261201\labeled_scenarios.csv --recorded-metrics .\thermoseal\evidence\synthetic_fault_detection\host_run_20261201\scenario_metrics.csv --output .\thermoseal\evidence\synthetic_fault_detection\logic_model_local
```

Both exit non-zero on failure. These validate algorithmic intent only.

## 2d. Cross-compile for Cortex-M33 (including the new proposed modules)

```sh
ARM=D:/Renesas/toolchains/gcc_arm/arm-gnu-toolchain-13.2.Rel1-mingw-w64-i686-arm-none-eabi/bin/arm-none-eabi-gcc.exe
for f in fault_detection alarm_policy fault_monitor; do
  "$ARM" -mcpu=cortex-m33 -mthumb -mfloat-abi=soft -std=c11 -O2 \
         -Wall -Wextra -Werror -mcmse -I thermoseal/firmware \
         -c thermoseal/firmware/$f.c -o $f.o
done
```

Expected: exit 0 for all three, `data 0`, `bss 0`, no `malloc`/`free` symbols.

## 3. Generate simulation CSVs and plots

```powershell
py -m pip install matplotlib
py -B .\thermoseal\host\analysis\evaluate_results.py --output .\thermoseal\evidence\synthetic_fault_detection\host_run_local
```

Requires a host C compiler (it builds `host/fault_eval_driver.c`). All output is
labelled `synthetic`.

## 3a. The virtual sensor simulator (no C compiler needed)

`host/simulation/virtual_sensor.py` is a deterministic temperature-sensor
simulator (fixed seeds, no wall clock).

```powershell
py -B .\thermoseal\host\simulation\virtual_sensor.py --output .\labeled.csv
```

`host/simulation/engine_logic_model.py` is a separate Python transcription of the
C engine rules; it is evidence aid only, never C-execution evidence.

## 3b. Module architecture (one paragraph)

`firmware/fault_detection.c` is a fixed-state, allocation-free C11 monitor.
`firmware/alarm_policy.c` (proposed) owns the latch and clear hysteresis.
`firmware/fault_monitor.c` (proposed) owns the single `ts_fd_state`, calls the
detector and the policy, and returns `latched`. None of them touch `window.c`,
`capture.c`, `gateway.c`, `hmac_sha256.c`, TrustZone or the TSW1 frame.

## 4. Integrate on RA6E2 after hardware access

1. Add `firmware/fault_detection.c`, `firmware/alarm_policy.c` and
   `firmware/fault_monitor.c` to the Secure project build (not the host tests).
2. Include `firmware/fault_monitor.h`.
3. Set calibrated values from the actual thermistor/AFE sampling behaviour.
4. Call `ts_fm_on_sample()` for each converted sample (signed milli-degrees
   Celsius) and `ts_fm_tick()` from the periodic scheduler.
5. Bracket excitation windows and planned pauses as in
   `docs/FAULT_DETECTOR_FIRMWARE_HANDOFF.md`.
6. Merge the detector latch with the existing `capture.c` alarm writer — one
   decision still open.
7. Review `docs/AUTH_TEAM_INTERFACE_HANDOFF.md` before changing any
   authentication policy or wire protocol.

## 5. Hardware validation still required

- Confirm temperature conversion units and sensor operating limits.
- Measure actual sample cadence and jitter.
- Calibrate rate and stuck thresholds using normal thermal response.
- Confirm independent reference availability before enabling drift detection.
- Measure worst-case execution time and memory use with the RA6E2 toolchain.
- Validate alarm latching and recovery policy with the authentication owner.
- Preserve a separate hardware evidence folder and label results `board` only
  after actual board captures exist.
