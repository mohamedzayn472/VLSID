# H-017 fixed-resistor control

**10 December 2026 · Prepared for capture.** Rohan owns the divider, DMM measurements and scope capture. Role F completed the recovery firmware test and released the board. The external-source control can run with the Renesas board disconnected.

## Existing bench evidence

The team's *Preliminary Hardware Characterization and Experimental Handoff Report* covers 7–9 December. These are reported manual measurements on a standalone fixture.

| Test | Observation | Use |
| --- | --- | --- |
| H-001 / H-012 | Ten thermistors responded to heating. Baseline resistance distributions overlapped. | Keep the eight primary sensor IDs and two spares for later repeatability measurements. |
| H-002 | Upper and lower resistors each measured 4.73 kΩ. The battery measured 3.99 V and the midpoint 1.99 V. | The divider equation gives about 4,706 Ω for the lower resistor, about 24 Ω below its DMM reading using the rounded voltages. |
| H-009 / H-010 | Five N01 cycles changed by 7–67 mV. The fixed control changed by 4 mV. | Measuring both voltages together will help distinguish source movement from a changing divider ratio. |

## Capture and handoff

1. Confirm a bench slot, external source, scope model and shared-time CSV export. Record the fixture revision or wiring description. Use the existing fixture's reviewed voltage levels and record source mode, low/high settings and dwell. H-002's battery reading identifies the earlier experiment only.
2. Measure the actual upper series resistor and lower control resistor separately with the DMM. Record both values in ohms and ambient temperature in °C. Wire the upper resistor from excitation to midpoint and the lower resistor from midpoint to fixture ground.
3. Record CH1 at the divider input and CH2 at its midpoint, relative to fixture ground. Capture one excitation change with settled intervals before and after it. Use the scope's normal sample rate and save the original two-channel CSV on a single time axis.
4. Supply time and voltage units, actual sample rate, probe scaling for both channels and settling observations. Record channel **timing skew** in seconds or mark it unmeasured. Vertical offset and V/div are separate settings.
5. For a settled interval with a resolved voltage drop, calculate `R_lower = R_upper × V_mid / (V_exc − V_mid)` and compare it with the lower resistor's DMM reading. Keep the input CSV and analysis separately identifiable.

The accepted firmware has no verified DAC drive or paired ADC export. The future ADC target of 50 pairs/s applies to board acquisition. H-017 remains pending until the original waveform and bench notes are available. Subsequent work includes paired board acquisition, calibration, repeated NTC measurements and held-out sensor tests.
