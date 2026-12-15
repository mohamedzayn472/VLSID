# Proposed migration and rollback · owner approval pending

**Decision requested from the firmware and board owner** — permit offline source integration now. Keep the installed Rev 2 diagnostic and N03 fixture unchanged. Defer deployment until the flash ownership map, matched rollback pair and transition tests have been reviewed. No approval for any board write is recorded here.

## Preserve the measured path

1. Start from the verified December 12 managed demo. Keep Rev 2 diagnostic startup and its entire physical blank-check contract intact as a separate baseline. The archived demo has its own acquisition adapter in thermoseal_s/src/demo_adc.c and demo_headers/demo_adc.inc. Port only the reviewed measurement changes from rev2-reference/h017_secure_acq.c. Do not substitute diagnostic hal_entry.c or bypass its guard.
2. P3 is mode 3. The diagnostic g_h017_mode variable is not a P3 default. Select the intended profile explicitly, confirm both ADSSTR readbacks are 255 and the initial mask is 3, and preserve clock checks, restoration and error exits. Run A0, A0, A1, A1, retaining the second sample of each channel. Count starts independently from emitted pairs. Check for late conversions, overrun, missed ticks, and incomplete pairs.
3. Stage 3A used 1,500 pairs at 20 ms, three 500-pair phases and 6,000 starts per cycle. The demo schedules five challenge-dependent steps over 2,400 pairs and retains 96 samples at 500 ms. P3 would require 9,600 starts for a complete demo capture. The guarded Rev 2 diagnostic accumulator covers only the first 1,500 pairs. Use schedule-aware diagnostics or keep that accumulator exclusive to the diagnostic target. Test both schedules separately. Check stack watermark, retained regions, latency and actual buffer headroom under radio traffic.
4. In demo_secure.c the fitted sample currently takes pair.dac_code and pair.adc_thermistor. In window_f32_compact.c resistance uses the drive field in its denominator. For Stage 3A parity use the post-buffer A0 measurement and A1 midpoint for R = 4720 × A1 / (A0 − A1). Keep the commanded DAC step independently available for challenge validation. Review packet semantics and host verification before changing the drive field. Confirm parity against recorded pairs, invalid inputs, transition handling and synthetic regression tests. No enrollment or classification threshold follows from nine held-out cycles.

## Ownership conflict

| Region | Existing use | Required decision |
|---|---|---|
| 0x08000080–0x08000EFF | Legacy secure_fault_log.h defines 58 slots, 64 bytes each | Its last four slots overlap the proposed signer. Keep that writer excluded. Review startup, erase, rollover, recovery and maintenance paths before any coexistence. |
| 0x08000E00–0x08000EFF | Rev 2 physically requires blank at startup, configure and disarm | In the signer profile only, dedicate E00/E40 to key A/B and E80/EC0 to boot A/B. Validate committed records using the lifecycle and storage logic. |
| 0x08000F00–0x08000FFF | Recovery journal at F00 and F80 | Preserve both copies and retained-state associations. No relocation or reuse proposed. |

The signer allocation is already pinned by sensor_ab_store.h and demo_secure.c. Do not silently relocate it into another apparently empty region. Retain all other diagnostic blank checks. If the old log must be restored in a signer build, its exclusive upper bound would need to be at most 0x08000E00 (54 slots if the original start is kept). Reconcile existing records, check every dependent assumption and test rollover before accepting that change. A header edit alone is insufficient.

## Release gates and rollback

- Prefer a separate compatible board for initial integration. First test simulated blank, valid, torn, conflicting and exhausted records, interrupted writes, resets, counter monotonicity, and fallback to a previously committed record. Verify the signer refuses invalid state and never signs before durable boot reservation. Review all writers and erase ranges in the actual linked build. Check gateways, interrupt ownership and memory boundaries again after FSP changes.
- Before a separately authorized transition, establish the exact installed Secure and Non-secure code hashes, option words, protected private recovery inventory and storage ownership with the board owner. Require physical blank verification of all four signer blocks. Unknown nonblank data, legacy evidence, failed blank checks or unresolved retained state stop the transition. Preserve evidence privately. Do not erase to force compatibility. Keep the original recovery material off this package.
- Before any persistent change, rollback means the privately verified installed Rev 2 code pair, only if its original storage, option and retained-state prerequisites still pass. The December 12 comparison BINs are not that rollback pair.
- After any signer write, even an interrupted one, do not boot stock Rev 2 against the changed layout. Stop and review. Use only a previously qualified pair that understands the current signer layout and preserves the latest counter, or keep the board offline. No such rollback pair is established by this package. Never restore a stale signer snapshot, reset counters, clear verifier history or reuse a key with a rolled-back counter. Returning to a blank diagnostic profile requires a separate owner-approved decommissioning process. If no safe fallback exists, defer provisioning.

## Proposed peripherals

The generated baseline lists Secure P000, P001, P014, P104, P108 and P300, with Non-secure P410/P411 for SCI0. SCI9 P109/P110 for DA16600 and P100/P101 for HS4001 are candidates. Validate Pmod jumpers, function selection, I²C-capable controller and driver, radio flow control, IRQ slots, clock and TrustZone attribution in both generated projects. Keep Pmod 2 pin 10 isolated from the sensor harness because P014 is the DAC. Check SCI0 sharing on Pmod 2 as well. Keep communication outside acquisition timing and preserve Secure ownership of sensing, timers and LED1. No new peripheral assignment has been applied.
