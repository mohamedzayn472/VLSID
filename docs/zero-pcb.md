# Soldered prototype and receiver verification • 21 December 2026

The team transferred the passive network to a soldered zero PCB. The RA6E2, DA16600, HS4001, DIP switches and buzzer operated together. The initial electrical checks used resistors. The later manual challenge also included a genuine thermistor. Report tables 8 and 9 therefore remain breadboard results. The following observations come from the team’s separate bench summary.

## Fixed resistor and open input

With switches 2 and 3 on, the receiver accepted 4,654 Ω as 26.763 °C at 25.44 °C ambient and 56.2% relative humidity. Both authentication and freshness passed. The session reached 31 accepted records. A fixed resistor can therefore produce a plausible, authenticated reading. The tag cannot establish which component is connected.

With only switch 3 on, the raw estimate rose to 647,101 Ω. The dashboard flagged an out-of-range sensor fault and withheld the probe temperature. Air temperature (25.57 °C) and humidity (55.2%) remained available. Both checks passed. The buzzer sounded here, whereas the breadboard acquisition fault was silent. The cause of the difference remains unresolved.

With switches 2, 3 and 4 on, parallel resistors triggered repeated one-second tones and two authenticated alarms. Record 2 was fresh with 96 valid samples. Its 2,359 Ω reading represented 43.060 °C against 26.64 °C ambient (+16.42 °C). Normal readings resumed through record 12 after restoring switches 1 and 3. The earlier breadboard alarm was 43.207 °C.

## Session reuse and network availability

Four rejection runs contained 14, 86, 35 and 15 records (150 in this checkpoint). One sequence returned from 35 to 1 under the same boot ID. These counts are separate from the earlier 18 rejections. During a transmission stall, ping showed no loss and seven TCP connections remained established. Network reachability alone did not establish delivery.

## Receiver and dashboard checks

An isolated receiver accepted synthetic sequences 121–124, rejected all four repeats and three invalid messages, retained 124 and then accepted 125. The team reported six passing software checks covering replay grouping, dashboard generation, playback and receiver behaviour. The revised R22 interface combines verification into PASS, FAIL or WAITING and retains detailed history. Its eleven recording scenarios use simulated data.

## Installed firmware and revision review

J-Link inspection identified H021 Rev 2 on the board. Rev 3.2 remains an unflashed candidate with 200 bytes of Non-Secure flash free. It targets boot identity, socket cleanup, stalled transfers and passive substitution screening. Further edits address stale verdicts and out-of-range inputs. Reprocessing eleven archived cases suppressed all eleven invalid temperatures. Hardware trials must still verify those changes, N03 response on the zero PCB, humidity warnings and TrustZone execution.

## Verification notes

Only the listed switches were on. A later single-resistor sample measured 4,659 Ω (26.738 °C). The receiver rejected a modified payload, a wrong key and an invalid foreign-device tag. The local dashboard groups runs by boot ID and separates sequence restarts. Its simulated tour lasts about 110 seconds. These are team-reported results from the local build. The public source snapshot and earlier dashboard captures remain unchanged.

The candidate uses a 24-sample screening window and proposes a 30-second idle timeout at the receiver. The revised dashboard mapping withheld temperatures outside the 635–16,810 Ω conversion range in archived tests. The [manual challenge](final-results.md) flagged the fixed resistor. Passive detection alone was inconclusive.
