<h1 align="center">ThermoSeal</h1>
<p align="center"><strong>Authenticated thermal monitoring and sensor fault detection</strong><br>
Team Hexenzirkel · VLSID 2027 Design Contest · Entry 433</p>

<p align="center">
<a href="docs/figures/prototype-assembly.jpg"><img src="docs/figures/prototype-assembly.jpg" height="340" alt="Pipe clamps and assembled ThermoSeal unit"></a>
<a href="docs/figures/prototype-top.jpg"><img src="docs/figures/prototype-top.jpg" height="340" alt="RA6E2, sensor circuit and buzzer from above"></a>
<a href="docs/figures/prototype-front.jpg"><img src="docs/figures/prototype-front.jpg" height="340" alt="Front view showing the power bank below the board"></a>
</p>
<p align="center"><em>Assembled prototype · Soldered sensor circuit and RA6E2 · Power bank beneath the deck</em></p>


<p align="center">
  <a href="https://drive.google.com/file/d/1qF1B7W_JCO10MlShW7K6oJHw2NoJGZ0h/view"><strong>Watch demo</strong></a>　 · 　<a href="https://drive.google.com/file/d/1CWxfipRKTtU7UKYlIuOFQV3s-PvQSHNk/view"><strong>Read report (PDF)</strong></a>　 · 　<a href="#architecture">Architecture</a>　 · 　<a href="docs/README.md">Results</a>　 · 　<a href="#dashboard">Dashboard</a>　 · 　<a href="hardware/R22/README.md">Enclosure</a>
</p>

**The pipe monitor reads 27 °C. Is that a fresh measurement?**

A frozen display can hide a disconnected sensor or a replayed message. **ThermoSeal** compares pipe and air temperatures, sounds a local alarm and sends an authenticated reading over Wi-Fi. When the probe circuit opens, the board sends a fault. When an old message returns, the receiver rejects it and keeps the last accepted reading.

| 352 accepted | ≈ 2.75 s | 18 rejected |
| :--- | :--- | :--- |
| 119 readings and 233 faults over four sessions | Normal update interval, down from ≈ 50 s | A restart reused a retired boot ID |

The [15-page report](H021/ThermoSeal-433.pdf), [measurement table](H021/evidence.csv) and [dashboard captures](docs/README.md#dashboard-views) can all be read here without a board or software installation.

**[Final results across 11 tests](docs/final-results.md)** · The [soldered prototype](docs/zero-pcb.md) reported two authenticated alarms during a resistor simulation. A manual warming challenge flagged the fixed resistor. The Ubuntu receiver rejected replayed and altered copies of genuine measurements, then accepted fresh readings.

## Architecture

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/figures/signal-path.png">
  <img src="docs/figures/signal-path.gif" alt="N03 probe to Secure acquisition and HMAC, then the Non-Secure alarm and Wi-Fi application, followed by the Ubuntu receiver. The HS4001 supplies the Non-Secure application.">
</picture>

The **Renesas BGK-RA6E2** runs two applications on one Arm Cortex-M33. TrustZone separates probe acquisition and the authentication key from the radio code. The board makes the local alarm decision. An Ubuntu laptop verifies and displays records over a local hotspot. No cloud service is involved.

1. **Measure.** Two ADC inputs read the passive thermistor divider. The Secure application captures 96 sample pairs, or reports a failed acquisition.
2. **Authenticate.** Secure firmware adds a boot ID and sequence number, then computes an HMAC-SHA256 tag. A narrow gateway passes the completed record to the Non-Secure application.
3. **Warn locally.** The board compares the probe with the HS4001 air temperature. A difference of 3 °C triggers a warning and 8 °C triggers an alarm. The buzzer runs before the DA16600 attempts transmission.
4. **Verify on Ubuntu.** The receiver checks the tag and session history, recomputes the thermal verdict from accepted samples and logs the result. The optional warming check runs here. A valid fault clears the probe value. A rejection leaves the last accepted value intact.

[Block diagram](H021/architecture.png) · [Circuit schematic](H021/divider.png) · [Firmware and receiver](H021/README.md) · [Static signal path](docs/figures/signal-path.png)

## Breadboard results · 20 December

| Trial | Measured outcome |
| --- | --- |
| Physical warming | At 3.553 °C above ambient, the buzzer warned. The next reading was 2.338 °C above ambient and the warning cleared. |
| Open circuit | The probe value disappeared. The receiver still displayed 27.34 °C air temperature and 60.3% relative humidity. |
| Alarm simulation | Two parallel resistors measured 2,345 Ω, equivalent to 43.207 °C. The buzzer sounded for one second without heating the pipe. |
| Power cycle | The board reused a retired boot ID. All 18 messages passed authentication but failed freshness, blocking new updates. |

In [nine offline checks](docs/offline-checks.txt), the receiver rejected a duplicate, detected a changed message and accepted a later valid reading. The hardware restart above was accidental. In a separate [controlled receiver trial](docs/final-results.md), the receiver accepted genuine record 3, rejected its duplicate and accepted records 4 and 5.

**What the tag proves.** It protects the record against modification in transit. A fixed resistor or a loose probe can still produce a plausible temperature. The HS4001 readings enter through Non-Secure code, and the wireless payload is unencrypted.

[See the session totals, timing comparison and offline checks →](docs/README.md)

## Dashboard

The **live R22 dashboard** shows a verified, fresh reading at sequence 40. The probe estimate was **26.768 °C**, just **0.60 °C** above ambient. The temperature rose and fell as resistance moved in the opposite direction.

<p align="center"><a href="H021/R22-live.png"><img src="H021/R22-live.png" width="640" alt="Live R22 dashboard with verification status, replay history, thermal and humidity plots, resistance and fault timeline"></a></p>

[Open the full-resolution capture](H021/R22-live.png) · 21 December 2026

The latest packet passed verification. The history shows 221 accepted records and 1,673 replay rejections. These counters belong to this capture and are separate from the four breadboard sessions above.

## Where it could be used

- **Pipework and HVAC.** Compare a pipe or heat exchanger with room air and flag an unexpected temperature difference near the equipment.
- **Cold storage.** Distinguish a missing probe from an old reading during transport. Product-specific absolute limits and calibration would be needed because the air and product may warm together.
- **Electrical enclosures.** Monitor a contact point relative to cabinet air. A local buzzer can warn a technician even when the receiver is unavailable.

## What comes next

The assembled unit holds the pipe, soldered sensing circuit, RA6E2, buzzer and power bank in one enclosure. The soldered circuit passed fixed-resistor and open-input checks. The N03 warming measurements came from the breadboard.

| Priority | Next experiment |
| --- | --- |
| Reliable restarts | Test a persistent boot counter across complete power loss and interrupted writes. Retain the receiver’s replay checks. |
| Wi-Fi recovery | Start with the hotspot available, delayed and interrupted. Measure time to the first accepted frame and record where each failed connection stopped. |
| Measurement quality | Compare N03 with a reference thermometer across temperatures and mounting positions. Test a loose contact and a fixed resistor under controlled warming. |
| Mechanical integration | Check the [R22 drawings](hardware/R22/R22-dimensioned-sketch.pdf), cable clearance, probe contact and airflow. Repeat the N03 warming trials on the mounted unit. |

## Submission materials

| Material | Where to look |
| --- | --- |
| Demo video | [Watch the ThermoSeal demonstration on Google Drive (MP4)](https://drive.google.com/file/d/1qF1B7W_JCO10MlShW7K6oJHw2NoJGZ0h/view) |
| Final contest report | [Read the submitted report on Google Drive (PDF)](https://drive.google.com/file/d/1CWxfipRKTtU7UKYlIuOFQV3s-PvQSHNk/view) |
| Report in this repository | [Design and circuit, pp. 4–8 · Tests and results, pp. 9–14 · Conclusion and sources, p. 15](H021/ThermoSeal-433.pdf) |
| Evidence | [Results guide](docs/README.md) · [Selected hardware readings](H021/evidence.csv) · [Software checks](docs/offline-checks.txt) |
| Implementation | [H021 Rev 2](H021/README.md) · [Secure firmware](H021/firmware_s/src/demo_secure.c) · [Non-Secure application](H021/firmware_ns/src/demo_headers/demo_ns.inc) · [Receiver](H021/host/h021_authenticated_receiver.py) |
| Mechanical design | [Assembly guide](hardware/R22/Guide.md) · [Print files](hardware/R22/Individual/) · [Component placement](hardware/R22/Placement.png) |
| Design history | [How the design changed](docs/README.md#how-the-design-changed) · [Earlier H017 measurements](rev05/stage3a/results.csv) |

**Team Hexenzirkel** · Chennai Institute of Technology<br>
F Mohamed Zayn Ismail, Rohan Kishore P, Shathish K and Aswin Annamalai M
