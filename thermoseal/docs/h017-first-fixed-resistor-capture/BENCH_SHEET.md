# ThermoSeal H-017 first fixed-resistor capture

| Run details | Entry |
|---|---|
| Run ID | |
| Date and time | |
| Operator | |
| Fixture revision | |
| Ambient temperature and measurement method | |
| Board | Renesas BGK-RA6E2 |
| AFE | MCP6002 buffered dual-ADC divider |

## Role F settings

Role F verified the hashes of the planned image pair. ADC timing comes from the firmware source and device register definition. Hardware readback of the sampling registers is pending.

| Field | Confirmed value |
|---|---|
| Exact firmware build ID | `h017-diag-20261210-isolated` |
| Secure image and SHA-256 | `thermoseal_s_h017_code_only.bin` · `16F35F9D944E53ADDBA9DDC877754100EABD7A4B882019E36F22BCC3ED81699F` |
| Non-Secure image and SHA-256 | `thermoseal_ns_h017.bin` · `E0A413955DEA711EE95C75A12D3F23303B8D7E11123FA882A7F2240F6615571D` |
| Buffered excitation ADC channel, pin, and header | P000 / AN000, J6 pin 1 (A0) |
| Midpoint ADC channel, pin, and header | P001 / AN001, J6 pin 2 (A1) |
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

## Before capture

- [ ] Label the measured 4,720 Ω upper resistor and 4,740 Ω control resistor.
- [ ] With power off, verify the assembled divider, supply connections, common ground, and continuity.
- [ ] Confirm Role F’s ADC pin mapping before connecting the MCU signal wires.
- [ ] Record the ADC reference and take independent excitation and midpoint voltage readings at both DAC levels.

| Measurement | Reading | Instrument or method |
|---|---|---|
| Upper resistor | 4,720 Ω | Prior individual reading, Mastech MAS830L |
| Fixed control resistor | 4,740 Ω | Prior individual reading, Mastech MAS830L |
| Actual ADC reference (V) | | |
| Voltage meter range and uncertainty, if known | | |

## Capture and plateau readings

Collect **1,500 pairs at 50 pairs/s**, with 500 pairs per plateau. Record actual DAC-write timestamps from the acquisition.

| Phase | DAC code | Pair indices | Excitation (V) | Midpoint (V) | DAC-write time (µs) |
|---|---:|---|---|---|---|
| Baseline low | 1200 | 0–499 | | | |
| Step high | 3200 | 500–999 | | | |
| Return low | 1200 | 1000–1499 | | | |

- [ ] Check for missing, duplicate, out-of-order, invalid, or off-cadence pairs. Compare the recorded DAC schedule with the plan.
- [ ] Keep every raw pair. Exclude the first 500 ms after each DAC write from settled resistance statistics.
- [ ] Check for a 45–55 Hz effective pair rate and 18–22 ms adjacent intervals. Require at least 0.2 V excitation span, at most 1% pooled and per-plateau mean resistance error, and at most 0.5% plateau-to-plateau spread and within-plateau standard deviation.

## Real capture pass/fail

Use the matching cycle in `analysis/summary.json`. Mark each result after reviewing the real capture.

| Check | Pass when | Result (pass/fail) |
|---|---|---|
| Run identity and pair quality | `identity` matches the capture. `quality` shows 1,500 valid pairs and no flags. | |
| Acquisition integrity | `acquisition_integrity.status` is `pass`, with zero missing, duplicate, out-of-order, or invalid pairs. | |
| DAC schedule | `dac_schedule.status` is `pass`, and the recorded and observed DAC change indices match. | |
| Settled resistor control | `dac_schedule.guard_s` is 0.5, every plateau has at least 50 usable pairs, and every `fixed_resistor.checks` entry is `true`. | |
| Overall | `fixed_resistor.combined_control_status` is `pass`. | |

## Save the run

- [ ] Save the original raw export and firmware metadata in `raw/`.
- [ ] Save separate analysis metadata with measured values, methods, run identity, and confirmed settings in `metadata/`.
- [ ] Use `analysis/` as the analyzer’s new output directory. Keep `summary.json`, `samples.csv`, and the waveform plot there.
- [ ] Record any anomalies below.

**Bench notes**
