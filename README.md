# ThermoSeal · VLSID 2027 Design Contest

**Team Hexenzirkel · Submission 433 · 20 December 2026**

F Mohamed Zayn Ismail, Rohan Kishore P, Shathish K and Aswin Annamalai M

ThermoSeal monitors a surface with an NTC probe and compares it with ambient air. A disconnected probe produces an authenticated fault. A repeated packet produces a rejection while the dashboard retains the last accepted measurement. The Renesas BGK-RA6E2 makes the audible decision locally and sends HMAC-SHA256 records through a DA16600.

[Read the design report](H021/ThermoSeal-433.pdf) · [Build and run H021 Rev 2](H021/README.md) · [Bench observations](H021/evidence.csv) · [R22 CAD and print files](hardware/R22/README.md)

![Secure and Non-Secure data flow](H021/architecture.png)

The team recorded **352 accepted frames** across four sessions. There were 99 normal measurements, two physical warming warnings, 18 simulated high-temperature alarms and 233 open-probe faults. Normal updates took about **2.75 seconds**. A later restart reused a retired session and 18 additional records were rejected. Cold-start uniqueness and Wi-Fi recovery remain unresolved.

## Run an offline demonstration

From a full checkout with Python 3.11 or newer, run the following commands and open [the local dashboard](http://127.0.0.1:8091/).

```sh
python3 -B H021/tools/h021_demo_harness.py --verify-only
python3 -B H021/tools/preview.py
```

The preview uses synthetic duplicates and the R22 CAD model. [Live setup](H021/README.md#receive-from-an-already-provisioned-board) requires a provisioned board and matching private state. The public rebuild has not been flashed. The breadboard demonstration used a passive divider. Physical probe identity, industrial calibration and enclosure fit remain unverified.

## Earlier work

[December 19 and earlier project log](HISTORY.md) · [H017 recordings](rev05/stage3a/results.csv) · [Recorded 3D viewer](rev05/README.md)

The original proposal, H017 diagnostics, H018 planning and historical firmware remain available for comparison. Use the H021 directory for the current demo.
