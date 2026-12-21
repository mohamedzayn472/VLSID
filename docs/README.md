# ThermoSeal experimental results

[21 December · Soldered zero PCB tests and outstanding checks](zero-pcb.md)

[Project overview](../README.md) Â· [Design report](../H021/ThermoSeal-433.pdf) Â· [Bench readings](../H021/evidence.csv) Â· [Software test output](offline-checks.txt)

The hardware results below come from the team's 20 December 2026 bench handoff, sections 23â€“27. The CSV contains selected readings. Session totals come from the team's summary of the Ubuntu log. The public repository excludes raw private logs, keys and flash images.

## Hardware sessions

![Counts of accepted records and observed reporting intervals](../H021/results.png)

| Session | Normal | Warning | Alarm | Sensor fault | Accepted |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 Â· Disconnected probe | 0 | 0 | 0 | 233 | 233 |
| 2 Â· N03 warming and recovery | 64 | 2 | 0 | 0 | 66 |
| 3 Â· Parallel resistor pair | 0 | 0 | 18 | 0 | 18 |
| 4 Â· N03 restored | 35 | 0 | 0 | 0 | 35 |
| **All sessions** | **99** | **2** | **18** | **233** | **352** |

The receiver accepted 119 complete measurements and 233 authenticated faults. The high fault count reflects a deliberate open-circuit test. It cannot estimate a field failure rate.

### How a warning cleared

The firmware compares the magnitude of the probe-to-air difference with a 3 Â°C warning threshold and an 8 Â°C alarm threshold. The following are selected frames from session 2. Sequence numbers 44â€“47 are omitted.

| Sequence | Resistance | Probe | Air | Difference | Result |
| ---: | ---: | ---: | ---: | ---: | --- |
| 43 | 3,880 Î© | 30.907 Â°C | 27.438 Â°C | +3.469 Â°C | Warning |
| 48 | 3,861 Î© | 31.031 Â°C | 27.478 Â°C | +3.553 Â°C | Warning |
| 49 | 4,045 Î© | 29.867 Â°C | 27.529 Â°C | +2.338 Â°C | Normal |

After the probe cooled, its resistance rose by 184 Î© between frames 48 and 49. Air temperature changed by only 0.051 Â°C. The difference fell below threshold and the board cleared the warning automatically. The displayed decimal places reflect the calculation precision. Calibration against a reference thermometer is still pending.

### How the alarm was simulated

Two 4.7 kÎ© resistors in parallel give 2,350 Î© nominal. The board reported 2,345 Î©, a 5 Î© difference. The [lookup table](../H021/firmware_ns/src/h020_local_eval.h) maps this value to 43.207 Â°C. Against 27.539 Â°C ambient, the 15.668 Â°C difference triggered a one-second tone. The 0.213% difference from nominal resistance does not establish temperature accuracy.

### How long an update took

| Condition | Observed interval | Explanation |
| --- | ---: | --- |
| H020 normal | â‰ˆ 50 s | 96 pairs at 500 ms require 48 s of acquisition. |
| H021 normal | 2.746â€“2.747 s | 96 pairs at 20 ms require 1.92 s, followed by processing, transmission and cooldown. |
| H021 open probe | â‰ˆ 0.750 s | A fault frame can be sent before a successful full capture. |
| H021 critical alarm | â‰ˆ 3.746 s | The board sounds the one-second tone before sending. |

The normal reporting rate improved by about **18.2Ã—**. These are intervals between reports, not a bound on the delay from a physical event to an alarm.

## Authentication and recovery

**Board observation.** After session 4, the board reused the identifier from session 1. All 18 new messages carried valid tags but failed the retired-session check. These rejections were separate from the 18 accepted alarms. The receiver preserved its previous reading and could no longer accept reports under the repeated ID. The cause of ID reuse remains under investigation.

**Offline verification.** The [saved test output](offline-checks.txt) includes nine authentication cases, seven application and regression tests and six transition-profile tests. Coverage overlaps. The controlled duplicate and modified-message checks ran in software. An intentional duplicate using the live board remains pending.

| Input | Tag check | Freshness | Receiver action |
| --- | --- | --- | --- |
| New valid measurement | Pass | Pass | Display the new reading |
| Authenticated open-probe fault | Pass | Pass | Mark the probe unavailable and keep valid air data |
| Duplicate or retired session | Pass | Fail | Log the rejection and retain the accepted record |
| Modified authenticated payload | Fail | Skipped | Log the tag failure and retain the accepted record |

[Receiver logic](../H021/host/h021_authenticated_receiver.py) Â· [Offline harness](../H021/tools/h021_demo_harness.py) Â· [Firmware build and recovery notes](../H021/README.md#rebuild-without-programming)

## How the design changed

The [original proposal](https://github.com/mohamedzayn472/VLSID/blob/330861bf1c6b8631dd88d94acb3f20531cee373c/VLSID_Report.pdf) asked whether changing the electrical excitation could help identify the thermistor. The team recorded three cycles on each of three labelled probes. A nearest-mean comparison separated those nine recordings within that small set. It did not establish how an unknown substitute would behave.

The final H021 demonstration uses a fixed rail and passive divider. It detects an open circuit and authenticates the resulting fault or measurement record. A fixed resistor can still imitate the expected voltage. The optional warming check needs a known heat stimulus and cannot prove probe identity.

| Processing location | Work performed |
| --- | --- |
| RA6E2 Secure | Capture ADC pairs, assign session and sequence fields, authenticate the measurement or fault. |
| RA6E2 Non-Secure | Read the HS4001, request a capture, calculate the local verdict, drive the buzzer and send the frame. |
| DA16600 | Carry TCP traffic over the local Wi-Fi connection. |
| Ubuntu laptop | Verify HMAC and freshness, retain session state, derive the displayed values, run the optional warming check and serve the dashboard. |

The power bank supplies the board. The laptop provides the hotspot. No external cloud service performs the analysis. See the [circuit](../H021/divider.png) and [gateway diagram](../H021/architecture.png).

## Dashboard views

**Assembly and probe trace.** The [overview](figures/dashboard.jpg) shows the original R22 dashboard with recorded H017 N03 data. Its 3D view represents the proposed mount. The [archived measurements](../rev05/stage3a/results.csv) predate the current passive circuit.

**Monitoring and fault analysis.** In the replay below, trial 6 is the open circuit and trial 7 restores the probe. The archive lacks ambient and humidity readings. Blank plots preserve those gaps. Select the image to inspect the complete timeline.

<p align="center"><a href="../H021/R22-analysis.png"><img src="../H021/R22-analysis.png" width="560" alt="Original R22 replay with temperature and resistance plots, archived ADC traces and seven recorded events"></a></p>

**Authentication preview.** The [H021 preview](../H021/preview.png) is an isolated simulation. The first copy of each sample updates the display. The duplicate increments the replay counter. This view illustrates why a valid tag and a freshness failure can appear together.
