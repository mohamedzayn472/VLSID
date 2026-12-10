# Role F firmware qualification and bench handoff

Updated 10 December 2026. F08.10H.3 passed on the Renesas BGK-RA6E2. The board has been released from the recovery test. H-017 is prepared for a physical fixed-resistor control run. Its measurements are pending.

## Build under test

The isolated Secure build was `deploy-1536` with diagnostics disabled, built using FSP 6.6.0 and GNU Arm GCC 13.2.1. The accepted 32,768-byte Secure code image has SHA-256 `1C190919CD994BA56C7BB5A03A68A82553CB8C81DB8B21ECEA3A310999B31A58`. The paired Non-Secure window at 0x00008000 through 0x0000FFFF has SHA-256 `612EEF5879BDF5DF2EF9CA870E955D13D26665B68715FB9B065F624DDE0E4F11`. Reproducing this image from the live IDE workspace remains an integration task.

## Qualification sequence

| Milestone | Result and evidence |
|---|---|
| Bring-up through F08.10E | Confirmed Secure and Non-Secure execution, gateway calls, isolation faults, Data Flash geometry, and retained record handling across classified resets. Event 1 exercised reservation, fault binding, authorized recovery and duplicate denial. |
| F08.10F | Event 2 demonstrated automatic persistent logging and authorized consumption on target. |
| F08.10G | Eight host fault-injection groups passed 327,859 assertions covering interrupted updates, corrupt records, storage exhaustion and replay. Physical brownout qualification remains open. |
| F08.10H.1–H.2 | Optimized the recovery build and increased Secure stack capacity from 1,024 to 1,536 bytes. Event 3 requalified the target. The accepted build had 2,580 bytes of Secure Flash margin and a 656-byte free Secure SRAM gap. |
| H.3 Phase 2A | Captured a genuine isolation fault and bound its retained record to reserved event 4. Measured Path C. |
| H.3 Phase 2B | Warm startup physically blank-checked the selected 64-byte slot. Hardware breakpoint observations confirmed the first write targeted Slot 3 at 0x08000140. The committed event 4 record matched the retained payload. Measured Path A. |
| H.3 Phase 2C | Signed the event 4 recovery grant offline using retained-record CRC 0x6DC6776C. The persistent logger record has a separate CRC, 0xF58D0492. |
| H.3 Phase 2D | Confirmed the gateway on the first-append boot. Duplicate warm startup reported an existing record with zero observed Flash write/erase breakpoint hits. Recovery executed the test action once. Replay and direct duplicate consumption both returned denial with the action counter still at one. |

### Final hardware evidence

Journal Copy A committed generation 9, event 4, action 1, consumed. Copy B preserved generation 8, event 4, reserved. Final warm startup reported no qualifying append, 58 slots checked, 54 blank and four occupied. The first blank was 0x08000180. All ten invariant Flash and option regions matched the pre-consumption checkpoint. The Non-Secure gateway reported version 0x00010000. The hardware runner exited successfully and closed its debugger session.

| Secure stack path | Observed bytes used | Remaining out of 1,536 bytes |
|---|---:|---:|
| C, genuine fault capture | 412 | 1,124 |
| A, first persistent append | 692 | 844 |
| D, duplicate startup (H.2) | 692 | 844 |
| R1, authenticated recovery | 852 | 684 |

The independent offline evaluator returned `H3_STACK_EVAL_PASS`. The full eight-byte seal remained intact. R1 includes 176 bytes of caller stack and 24 bytes of debugger argument space. Adding the modeled 416-byte nested-interrupt allowance leaves 268 bytes. Acquisition interrupts require a fresh stack assessment. The recovery action used a debugger-staged test callback and prototype credentials.

### Lessons from interrupted runs

Raw reads of erased Data Flash did not establish blank status. The accepted procedure observed the firmware's physical blank check and selected destination before programming. A 100 ms counter observation window also missed progress in a Non-Secure loop with a 500 ms delay. Bounded polling resolved the timing mismatch. The successful reset sequence entered Secure context before issuing the controlled warm reset. The failed attempts were retained separately from the passing run.

Local evidence identifiers for maintainers are `f08-10h3-phase2a-20261209-1736`, `f08-10h3-phase2b-run-20261209-1851`, `f08-10h3-phase2c-20261209-1859`, and `f08-10h3-phase2d-run-20261209-2045`. The final archive contains the run log, closeout report and stack evaluation.

## H-017 fixed-resistor control

The [bench run card and earlier measurements](H017_BENCH.md) identify the available manual baseline and the scope data still needed.

The accepted build has no active DAC excitation, paired timestamped ADC capture, or UART acquisition export. P014 is configured as an input. The initial control uses an external excitation source and a two-channel scope with the board disconnected.

1. Measure both nominal 4.7 kΩ resistors separately with a DMM. Record the upper series resistor and the lower control resistor in ohms.
2. Capture the divider input on CH1 and midpoint on CH2 on a shared time axis. Record one excitation change with settled intervals before and after. Save the original two-channel CSV.
3. Record the fixture revision, ambient temperature, source settings, scope model, actual sample rate, units and probe scaling. Record settling and channel timing skew, marking skew unmeasured when appropriate.
4. On a settled interval with a measurable voltage drop across the upper resistor, calculate the lower resistance as `R_top × V_mid / (V_exc − V_mid)` and compare it with its DMM reading. The 50 pairs/s target applies to the future board logger.

## Remaining Role F work

Resolve the Issue #8 Data Flash allocation conflict and UART routing with the integration team. Implement DAC excitation, paired ADC acquisition, timestamps and export. Integrate measurement authentication and alarm handling, then repeat memory, stack and end-to-end checks on the integrated build. Physical sensor characterization and H-017 results remain pending.
