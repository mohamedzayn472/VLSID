# H-017 board-only checkout

**PASS · 10 December 2026 (IST) · F-H017-BOARD-20261210 · Role F.** The fixture was disconnected. The ADC inputs floated during this run. The export's fixture labels are firmware defaults.

## Installed build

The isolated pair reports firmware revision `h017-diag-20261210-isolated`. The SHA-256 values identify the final images. Toolchain: e² studio 2026-07, FSP 6.6.0 and Arm GNU 13.2.1.

- Secure Code Flash at `0x00000000`, 32,768 bytes, `F5C7B8DEFDB8F868633EB86DC4EE3C84409A673C077DE065D649AAAF549C29BC`.
- Non-Secure Code Flash at `0x00008000`, 8,116 bytes, `365748FA0FD9388554A4C9F6A512E4B0EC602712C5C197BBE57C3323DEE1A5AB`. The final erase block includes erased padding through `0x00009FFF`.
- Capture symbols for this pair are `g_h017_start_trigger = 0x200024F8`, `g_h017_last_rc = 0x200024F4` and `g_received_version = 0x200024FC`. The gateway version read back as `0x00010000`.

## Diagnostic corrections

1. Corrected the Secure startup attribution for ADC0, DAC0 and GPT0/GPT1. The IRQ split was verified through the Secure debugger view.
2. Fixed Non-Secure startup to route SCI0 transmit interrupts to slots 2 and 3. The prior initializer left both slots unset.
3. Corrected ADC0 software-start configuration and enabled its scan-end interrupt. The previous image scheduled 1,500 scans and completed zero.
4. Replaced unsupported newlib-nano `%llu` formatting for UART CSV and metadata with decimal formatting that preserves 64-bit timestamps. Configured GPT0 with a divide-by-64 prescaler and 31,250 counts for a 20 ms interval. GPT1 uses the same prescaler and accounts for 16-bit rollover.

## Final target evidence

- The receiver and board readback passed after one trigger. Firmware returned `0`. Both timers stopped, DAC0 was disabled and its output code read back as zero.
- All 1,500 pairs arrived, indexed 0–1499. All 1,499 adjacent timestamp intervals were 20,000 µs, or 50 pairs/s on the MCU timebase. Independent clock calibration remains open.
- DAC schedule 1200 → 3200 → 1200, with 500 pairs at each level. The UART trailer recorded indices 0, 500 and 1000 at 0, 10,000,007 and 20,000,007 µs. The first timestamp is a pre-arm placeholder. The later firmware timestamps precede the DAC calls.
- Zero incomplete scans, buffer overruns, DAC write failures, UART errors and UART timeouts. The receiver parsed a complete export and reproduced the CSV and metadata byte-for-byte on replay.
- All 11 checked regions matched after the run, including both firmware windows, the two option words and the protected Data Flash test word, four occupied records and two journals.

## Evidence location

Original files are in the local team handoff package `H017-teammate-handoff-rev2.zip`, archived under `h017-timing-checkout-20261210-182929` with capture prefix `board-only_fixture-disconnected_20261210-182929`. Role F holds the raw files and code images.

- UART log SHA-256 `F07C459BCD2CD4B329EBC46832BD9B7283C5E81DECFBB5D4726E80CEEE704017`.
- Capture CSV SHA-256 `84D08E112A898AB4E7CA5DD8FBF82282EDC61468D6887D8931C5A39E380A2E37`.
- Metadata SHA-256 `A37043F63C8B9DF32EA6E7B18459B848FA5CAF84169D67FA7A867ADD2FE30126`.
- Board checkout log SHA-256 `D16FE012448F00546134B3190781A8B781162B618B38956E523EC097560368DE`.

The [buffered run](BENCH_SHEET.md) will establish divider behavior, measured reference and voltage levels. Physical sensor enrollment, authenticated SCI0 capture, the integrated alarm demo and the physical E1 series remain open.
