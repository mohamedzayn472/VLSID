# H-017 fixed-resistor control

**15 December 2026.** See [the current checkpoint and task order](../../RESUME.md) before using the earlier material below. H017 Stage 3A is complete. H018 remains offline. Do not follow an older board sequence as current authorization.

**11 December 2026.** The [board-only checkout passed](h017-first-fixed-resistor-capture/BOARD_ONLY_RESULT.md) with the fixture disconnected. The passing isolated firmware is installed. The first buffered fixed-resistor run awaits MCP6002 installation and electrical checks.

## Next run

1. **H:** Install both MCP6002 unity-gain followers. Channel A buffers DA0/P014 and drives the divider top and A0/AN000. The raw midpoint feeds channel B’s non-inverting input. Channel B’s output drives A1/AN001. Keep the raw midpoint and buffer output as separate nodes. Confirm the board silkscreen and connector numbering before wiring.
2. **H:** Verify the 3.3 V supply, common ground and fixture continuity. Record the actual VREFH0-to-VREFL0 reference and measure the two buffer outputs at DAC codes 1200 and 3200. Record the actual resistors and instruments. Prior individual readings are 4,720 Ω series and 4,740 Ω control.
3. **H + F:** Follow the [bench sheet](h017-first-fixed-resistor-capture/BENCH_SHEET.md) and the local revision 2 team run card. Verify the already installed pair, start SCI0 VCOM reception, then trigger one buffered cycle. Retain the original UART log, CSV, metadata, checkout log and bench readings under a distinct run ID. Save the scope trace if measured.
4. **V + D:** Verify the complete acquisition and compare settled resistance against the measured resistor. Record the result in the run register with its build, fixture and evidence. Keep the fixed-resistor checkout separate from sensor enrollment and physical E1 trial results.

## Earlier standalone measurements


The team's *Preliminary Hardware Characterization and Experimental Handoff Report* is held by the team and covers 7–9 December. These are reported manual measurements on a standalone fixture.

| Test | Observation | Use |
| --- | --- | --- |
| H-001 / H-012 | Ten thermistors responded to heating. Baseline resistance distributions overlapped. | Keep the eight primary sensor IDs and two spares for later repeatability measurements. |
| H-002 | Upper and lower resistors each measured 4.73 kΩ. The battery measured 3.99 V and the midpoint 1.99 V. | The divider equation gives about 4,706 Ω for the lower resistor, about 24 Ω below its DMM reading using the rounded voltages. |
| H-009 / H-010 | Five N01 cycles changed by 7–67 mV. The fixed control changed by 4 mV. | Measuring both voltages together will help distinguish source movement from a changing divider ratio. |
