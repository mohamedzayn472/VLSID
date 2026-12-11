# ThermoSeal H-017 buffered fixed-resistor capture

**Pending hardware run.** The [fixture-disconnected checkout passed](BOARD_ONLY_RESULT.md). Use the local revision 2 team package from Role F for the receiver and preflight/trigger tools.

| Run details | Entry |
|---|---|
| Run ID | |
| Date and time | |
| Operator | |
| Fixture revision | |
| Ambient temperature and measurement method | |
| Board and revision | Renesas RA6E2; record silkscreen and revision |
| AFE | MCP6002 buffered dual-ADC divider |

## Role F settings

Role F verified this image pair on the board. ADC timing comes from the firmware source and device register definition. Hardware readback of the sampling registers is pending.

| Field | Build setting or source-derived value |
|---|---|
| Exact firmware build ID | `h017-diag-20261210-isolated` |
| Secure image and SHA-256 | `thermoseal_s_h017_code_only.bin` · `F5C7B8DEFDB8F868633EB86DC4EE3C84409A673C077DE065D649AAAF549C29BC` |
| Non-Secure image and SHA-256 | `thermoseal_ns_h017.bin` · `365748FA0FD9388554A4C9F6A512E4B0EC602712C5C197BBE57C3323DEE1A5AB` |
| Buffered excitation ADC channel, pin, and header | MCP6002 A output → P000 / AN000 (A0), BGK J6 pin 1 |
| Buffered midpoint ADC channel, pin, and header | MCP6002 B output → P001 / AN001 (A1), BGK J6 pin 2 |
| ADC conversion order | AN000 first, AN001 second |
| ADSSTR0 | `0x0B` reset default, 11 ADC clock cycles |
| ADSSTR1 | `0x0B` reset default, 11 ADC clock cycles |
| ADC clock frequency | 50 MHz nominal, PCLKC from 200 MHz PLL ÷ 4 |
| ADC sampling aperture | 220 ns per channel, derived from 11 cycles at 50 MHz |
| Configured scan period | 20 ms (50 pairs/s) |
| Measured DAC write to first ADC sample delay | |
| Measured intra-pair skew | |

- **Startup.** DAC code 1200 is written before UART metadata and header. First scan occurs on the first 20 ms timer tick after arming, so the delay also includes pre-arm UART time.
- **Normal transitions.** At indices 500 and 1000 the preceding scan completion normally stages the DAC write, leaving slightly less than 20 ms before the next sample.
- **Fallback.** If staging is missed, the fallback writes the DAC and starts the ADC scan on the same timer tick, with no explicit settling delay.

## Wiring and preflight

Follow the board-specific schematic for connector numbering. On BGK-RA6E2 (QC-BEKITPOC2Z), the references are PMOD2 pin 10 for P014/DA0, J6 pin 1 for A0/AN000 and J6 pin 2 for A1/AN001. Confirm the labels on the actual board.

- DA0 feeds MCP6002 channel A in unity gain. Its output drives the top of the 4,720 Ω series resistor and A0. The 4,740 Ω control resistor connects the divider midpoint to common ground.
- The raw midpoint feeds MCP6002 channel B in unity gain. Channel B output drives A1. For PDIP-8, connect midpoint to pin 5, join pin 7 to pin 6 for feedback, and connect pin 7 to A1.
- Use a shared ground and confirm the measured MCP6002 supply and ADC reference. Probe channel A and B outputs for the plateau voltages. See the [MCP6002 datasheet](https://www.microchip.com/en-us/product/MCP6002).

## Before capture

- [ ] Label the measured 4,720 Ω upper resistor and 4,740 Ω control resistor.
- [ ] With power off, verify the assembled divider, supply connections, common ground, and continuity.
- [ ] Confirm Role F’s ADC pin mapping before connecting the MCU signal wires.
- [ ] Verify the fixture’s input/output limits and the installed firmware using the preflight in the revision 2 run card.
- [ ] Record the ADC reference and take independent readings at both buffer outputs for both DAC levels.

| Measurement | Reading | Instrument or method |
|---|---|---|
| Upper resistor | 4,720 Ω | Prior individual reading, Mastech MAS830L |
| Fixed control resistor | 4,740 Ω | Prior individual reading, Mastech MAS830L |
| MCP6002 supply VDD − VSS (V) | | |
| Actual ADC reference VREFH0 − VREFL0 (V) | | |
| Voltage meter range and uncertainty, if known | | |

## Capture and plateau readings

Collect **1,500 pairs at 50 pairs/s**, with 500 pairs per plateau. Retain the recorded applied-DAC timestamps and use a scope for physical edge timing. Start the 115200 8N1 receiver before the single trigger. Require both receiver and board readback pass verdicts.

| Phase | DAC code | Pair indices | Excitation (V) | Midpoint (V) | DAC-write time (µs) |
|---|---:|---|---|---|---|
| Baseline low | 1200 | 0–499 | | | |
| Step high | 3200 | 500–999 | | | |
| Return low | 1200 | 1000–1499 | | | |

- [ ] Check for missing, duplicate, out-of-order, invalid, or off-cadence pairs. Compare the recorded DAC schedule with the plan.
- [ ] Keep every raw pair. Exclude the first 500 ms after each DAC write from settled resistance statistics.
- [ ] Check for a 45–55 Hz effective pair rate and 18–22 ms adjacent intervals. Require at least 0.2 V excitation span, at most 1% pooled and per-plateau mean resistance error, and at most 0.5% plateau-to-plateau spread and within-plateau standard deviation.

## Real capture pass/fail

Use the local handoff analyzer output. Find the matching cycle in `analysis/summary.json`. Mark each result after reviewing the real capture.

| Check | Pass when | Result (pass/fail) |
|---|---|---|
| Run identity and pair quality | `identity` matches the capture. `quality` shows 1,500 valid pairs and no flags. | |
| Acquisition integrity | `acquisition_integrity.status` is `pass`, with zero missing, duplicate, out-of-order, or invalid pairs. | |
| DAC schedule | `dac_schedule.status` is `pass`, and the recorded and observed DAC change indices match. | |
| Settled resistor control | `dac_schedule.guard_s` is 0.5, every plateau has at least 50 usable pairs, and every `fixed_resistor.checks` entry is `true`. | |
| Overall | `fixed_resistor.combined_control_status` is `pass`. | |

## Save the run

- [ ] Save the original UART log, extracted CSV, firmware metadata, checkout log and any scope trace in `raw/`.
- [ ] Save separate analysis metadata with measured values, methods, run identity, and confirmed settings in `metadata/`.
- [ ] Use `analysis/` as the analyzer’s new output directory. Keep `summary.json`, `samples.csv`, and the waveform plot there.
- [ ] Record any anomalies below.

**Bench notes**
