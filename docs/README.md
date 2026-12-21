# ThermoSeal experimental results

[21 December · Soldered zero PCB tests and outstanding checks](zero-pcb.md)

[Project overview](../README.md) · [Design report](../H021/ThermoSeal-433.pdf) · [Bench readings](../H021/evidence.csv) · [Software test output](offline-checks.txt)

The hardware results below come from the team's 20 December 2026 bench handoff, sections 23–27. The CSV contains selected readings. Session totals come from the team's summary of the Ubuntu log. The public repository excludes raw private logs, keys and flash images.

## Hardware sessions

![Counts of accepted records and observed reporting intervals](../H021/results.png)

| Session | Normal | Warning | Alarm | Sensor fault | Accepted |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 · Disconnected probe | 0 | 0 | 0 | 233 | 233 |
| 2 · N03 warming and recovery | 64 | 2 | 0 | 0 | 66 |
| 3 · Parallel resistor pair | 0 | 0 | 18 | 0 | 18 |
| 4 · N03 restored | 35 | 0 | 0 | 0 | 35 |
| **All sessions** | **99** | **2** | **18** | **233** | **352** |

The receiver accepted 119 complete measurements and 233 authenticated faults. The high fault count reflects a deliberate open-circuit test. It cannot estimate a field failure rate.

### How a warning cleared

The firmware compares the magnitude of the probe-to-air difference with a 3 °C warning threshold and an 8 °C alarm threshold. The following are selected frames from session 2. Sequence numbers 44–47 are omitted.

| Sequence | Resistance | Probe | Air | Difference | Result |
| ---: | ---: | ---: | ---: | ---: | --- |
| 43 | 3,880 Ω | 30.907 °C | 27.438 °C | +3.469 °C | Warning |
| 48 | 3,861 Ω | 31.031 °C | 27.478 °C | +3.553 °C | Warning |
| 49 | 4,045 Ω | 29.867 °C | 27.529 °C | +2.338 °C | Normal |

After the probe cooled, its resistance rose by 184 Ω between frames 48 and 49. Air temperature changed by only 0.051 °C. The difference fell below threshold and the board cleared the warning automatically. The displayed decimal places reflect the calculation precision. Calibration against a reference thermometer is still pending.

### How the alarm was simulated

Two 4.7 kΩ resistors in parallel give 2,350 Ω nominal. The board reported 2,345 Ω, a 5 Ω difference. The [lookup table](../H021/firmware_ns/src/h020_local_eval.h) maps this value to 43.207 °C. Against 27.539 °C ambient, the 15.668 °C difference triggered a one-second tone. The 0.213% difference from nominal resistance does not establish temperature accuracy.

### How long an update took

| Condition | Observed interval | Explanation |
| --- | ---: | --- |
| H020 normal | ≈ 50 s | 96 pairs at 500 ms require 48 s of acquisition. |
| H021 normal | 2.746–2.747 s | 96 pairs at 20 ms require 1.92 s, followed by processing, transmission and cooldown. |
| H021 open probe | ≈ 0.750 s | A fault frame can be sent before a successful full capture. |
| H021 critical alarm | ≈ 3.746 s | The board sounds the one-second tone before sending. |

The normal reporting rate improved by about **18.2×**. These are intervals between reports, not a bound on the delay from a physical event to an alarm.

## Authentication and recovery

**Board observation.** After session 4, the board reused the identifier from session 1. All 18 new messages carried valid tags but failed the retired-session check. These rejections were separate from the 18 accepted alarms. The receiver preserved its previous reading and could no longer accept reports under the repeated ID. The cause of ID reuse remains under investigation.

**Offline verification.** The [saved test output](offline-checks.txt) includes nine authentication cases, seven application and regression tests and six transition-profile tests. Coverage overlaps. The [final receiver trials](final-results.md) separately tested duplicate and modified copies of genuine board telemetry. Fresh records were accepted after each rejection.

| Input | Tag check | Freshness | Receiver action |
| --- | --- | --- | --- |
| New valid measurement | Pass | Pass | Display the new reading |
| Authenticated open-probe fault | Pass | Pass | Mark the probe unavailable and keep valid air data |
| Duplicate or retired session | Pass | Fail | Log the rejection and retain the accepted record |
| Modified authenticated payload | Fail | Skipped | Log the tag failure and retain the accepted record |

[Receiver logic](../H021/host/h021_authenticated_receiver.py) · [Offline harness](../H021/tools/h021_demo_harness.py) · [Firmware build and recovery notes](../H021/README.md#rebuild-without-programming)

## How the design changed

The team recorded three cycles on each of three labelled probes. A nearest-mean comparison separated those nine recordings within that small set. It did not establish how an unknown substitute would behave.

The final H021 demonstration uses a fixed rail and passive divider. It detects an open circuit and authenticates the resulting fault or measurement record. A fixed resistor can still imitate the expected voltage. The optional warming check needs a known heat stimulus and cannot prove probe identity.

| Processing location | Work performed |
| --- | --- |
| RA6E2 Secure | Capture ADC pairs, assign session and sequence fields, authenticate the measurement or fault. |
| RA6E2 Non-Secure | Read the HS4001, request a capture, calculate the local verdict, drive the buzzer and send the frame. |
| DA16600 | Carry TCP traffic over the local Wi-Fi connection. |
| Ubuntu laptop | Verify HMAC and freshness, retain session state, derive the displayed values, run the optional warming check and serve the dashboard. |

The power bank supplies the board. The laptop provides the hotspot. No external cloud service performs the analysis. See the [circuit](../H021/divider.png) and [gateway diagram](../H021/architecture.png).

## Dashboard views

The **live R22 dashboard** shows a verified, fresh reading at sequence 40. The probe estimate was **26.768 °C**, just **0.60 °C** above ambient. The temperature rose and fell as resistance moved in the opposite direction.

<p align="center"><a href="../H021/R22-live.png"><img src="../H021/R22-live.png" width="640" alt="Live R22 dashboard with verification status, replay history, thermal and humidity plots, resistance and fault timeline"></a></p>

[Open the full-resolution capture](../H021/R22-live.png) · 21 December 2026

The latest packet passed verification. The history shows 221 accepted records and 1,673 replay rejections. These counters belong to this capture and are separate from the four breadboard sessions above.

**Authentication preview.** The [H021 preview](../H021/preview.png) is an isolated simulation. The first copy of each sample updates the display. The duplicate increments the replay counter. This view illustrates why a valid tag and a freshness failure can appear together.
