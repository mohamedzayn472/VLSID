# Final demonstration results

21 December 2026 · IST · H021 Rev 2 · [Report](../H021/ThermoSeal-433.pdf)

The team documented eleven test categories. Rows 1–3 use the earlier breadboard trials. The soldered-board observations and controlled receiver tests are separate from the [352-record dataset](README.md). Switch digits run from 1 to 4, with 1 meaning on. The receiver tests used local copies of genuine telemetry. The table summarizes team observations and log checks, without raw logs.

| Test | Recorded evidence | Interpretation |
|---|---|---|
| 1 Normal | Earlier NTC reading 27.563 °C, ambient 27.42 °C, 4497 Ω | Probe and ambient differed by 0.14 °C. |
| 2 Warming | Earlier genuine NTC #48, 31.031 °C, 3861 Ω, +3.553 °C | As resistance fell, the deviation crossed the 3 °C warning threshold. |
| 3 Automatic recovery | Same run #49, +2.338 °C, NORMAL | Cooling cleared the warning automatically. |
| 4 Disconnection | Zero PCB 0010, 647101 Ω raw, SENSOR_FAULT, ambient 25.57 °C and RH 55.2% | Probe estimate was unavailable while environmental readings continued. The operator heard the buzzer in this run. |
| 5 Critical alarm | Zero PCB 0111, 11:54:44 and 11:54:48, authenticated alarm #1–2. Latest 2359 Ω, 43.060 °C equivalent, 26.64 °C ambient, +16.42 °C, 54.7% RH | Two parallel resistors simulated heat. The operator confirmed the repeated one-second beep. After restoring 1010, normal authenticated readings resumed through #12 at 11:57:56. |
| 6 Authentication | Alarm #2 showed verified authentication, fresh sequence and 96/96 samples | A valid packet can report an alarm. Packet verification and sensor condition are separate. |
| 7 Replay | 12:03:43, genuine #3 accepted, repeated #3 rejected as REPLAY_DETECTED | The receiver deliberately reprocessed the same record. Earlier retired-boot rejections were a separate issue. |
| 8 Tampering | 13:17:40, #3 accepted at 4653 Ω, altered copy rejected with HMAC_MISMATCH | A sample byte changed while the original tag stayed intact. Genuine #4 followed at 13:17:43. |
| 9A Genuine NTC | Operator-supplied challenge result SENSOR_RESPONSIVE | The genuine probe responded to warming. |
| 9B Fixed resistor | 0110, #56–59 at 4699, 4701, 4702 and 4699 Ω. Manual result SUBSTITUTION_SUSPECTED | The 3 Ω span and insufficient response raised suspicion during the manual challenge. Passive screening alone was inconclusive. |
| 10 Incorrect key and identity | 13:20:02 wrong-key copy of #3 rejected with HMAC_MISMATCH. 13:20:11 changed identity plus wrong key on #6 rejected with AUTHENTICATION_FAILED | The second case changed both identity and key. It does not establish rejection of a different identity carrying a valid tag. |
| 11 Recovery after rejection | Replay followed by #4–5, tamper followed by #4, identity tests followed by #4 and #7–10 | The receiver continued accepting fresh measurements after each rejection. |

The manual challenge required deliberate warming. Autonomous substitution detection, physical humidity warning tests, boot ID reuse and intermittent Wi-Fi recovery remain engineering limitations. Rev 3.2 was reviewed separately.
