# VLSID submission coverage plan: video, report and evidence

**15 December 2026.** See [the current checkpoint and task order](../../RESUME.md) before using the earlier material below. H017 Stage 3A is complete. H018 remains offline. Do not follow an older board sequence as current authorization.

Working release plan, 2026-12-11. H-017 passed its fixture-disconnected checkout. The buffered control and live authenticated NTC demo remain pending. The [original proposal](../../VLSID_Report.pdf), [execution plan](../../ThermoSeal_Execution_Plan.md), [current checkpoint](PROJECT_STATUS.md), [claims register](../templates/claims.csv) and [run register](../templates/runs.csv) are the sources of truth. Keep the registered submission title/author order on START; describe the actual prototype platform as Renesas RA6E2 / Arm Cortex-M33 TrustZone.

## What the submission should prove

1. **Physical idea:** a controlled drive pulse and the bead’s resulting thermal response can be studied as a sensor signature. Show the real thermistor and the measured excitation/response if available. The passive cutaway motor illustrates the application, not a live motor or heat source.
2. **Transport and fault demo:** on the board, capture a real signed NTC window, verify it on the PC, submit the identical packet to the same verifier state and observe rejection, then show a controlled dropout and Secure LED1. Show a clean baseline first. Message authenticity/freshness, physical identity and fault behavior are separate verdicts.
3. **Evidence and limits:** film one representative run per visual result, not hundreds of trials. Summarize the remaining tests with provenance and denominators. Use pending, inconclusive or deferred where appropriate. The signed-capture/dropout sequence is still pending in the current checkpoint; the recorded Role F runs are separate.

## Claim-to-evidence matrix

Evidence labels: **board-measured**, **offline with board-recorded inputs**, **host/synthetic**, **archived board validation**, **planned/not run**. Attach a run ID or archive reference to every measured statement.

| Proposal item | Best evidence for the video | What belongs in the report and current boundary |
| --- | --- | --- |
| Physical excitation and response | Close-up of N01, then the actual recorded DAC/ADC trace; identify the drive change, response and interval. | Fixture diagram, divider and calibration, measured loading/settling, ambient, sampling timing and repeatability. The real response is not established by the Blender animation or by synthetic traces. |
| Packet authenticity and freshness / B2 | One fresh signed SCI0 frame followed by rejection of the identical bytes with the same verifier database. Highlight board origin, boot and sequence. | State exactly what HMAC and freshness check. Compare HMAC-only against thermal evidence only if the physical control exists. Host evidence already exists; a physical signed run and the matched comparison remain open. |
| C1 / B1: TrustZone isolation | Short archived selected board-isolation result, labelled with its exact scope. If the matched flat baseline is measured, show the two results together. | Report protected resources, image IDs, expected/actual access matrix and the flat versus TrustZone comparison. H.2 Gate 4 covers selected isolation, not full acquisition attribution or a completed matched B1 comparison. |
| C2 / C3: thermal identity and repeatability | If measured, one genuine matched test and one held-out comparison, plus a compact results graphic. | Separate enrollment and test sessions. Pilot ≥3 beads × ≥20 attempts, both sockets and reseating; extended plan eight same-part sensors, two verified lots and two conditions. Record counts and conditions actually achieved, FAR/FRR denominators, invalid/unscored runs and EER only if estimable. Current pipeline examples are synthetic; ten beads are reported in hand, lot separation unconfirmed. |
| C2 / B3: alarm, dropout and drift | Uncut live controlled dropout with LED1 visible. Add a paired drift comparison or clean-window result only if measured. | Record true trigger, onset, detection delay, alarm recovery/clear, misses and false alarms per clean windows. Compare CUSUM and fixed threshold using the same traces. Integrated board LED1 and physical drift tests remain open; host/synthetic tests are not field alarm performance. |
| E1: fixed-resistor control | Brief fixed-control trace/row with the measured count, if run. | Distinguish bench sanity check from the physical E1 series. Report measured resistor, actual accepts/attempts, and dependence. Synthetic control evidence exists; physical series not established. |
| E2: recorded-response control | If run, show the A+A / B+B / B+A comparison with a prominent **offline, board-recorded input** label. A physical fixture result gets a different label and a different count. | Offline runner is planned, not implemented or run. Separate invalid-input rejections from valid-range fit or identity decisions. Preserve genuine controls and source IDs. Physical E2 is not satisfied by offline tests or packet replay. Do not turn the proposal’s target of 0 accepts in ≥500 attempts into a result. |
| E3 / E4: response latency / model comparison | Include a measured timing summary only if available; otherwise one short limitations card. | E3 requires independently measured delay and a response to current excitation; offline shifts address sensitivity only. Physical E3 not run in the checkpoint; E4 optional. |
| Role F: recovery and persistent fault logging | Show the archived H.3 append, duplicate denial and one recovery callback as a board qualification result. | Cite the [H.3 evidence](role_f_qualification.md). Event 4 was consumed once. Observed R1 stack depth was 852 B. Production recovery and physical brownout qualification remain open. |

## Cut order and shot checklist

Follow the [shot list](video_shot_list.md): roughly **15% problem and prototype → 25% architecture and measured trace → 35% live proof → 25% results and limits**. These are editing proportions, not official runtime limits.

- **Setup shot:** show the motor cutaway, bead label, board, LED1 opening and one exit cable. Show a simple architecture overlay with Secure acquisition and signing, Non-Secure UART, PC verifier and Secure alarm. Verify which functions are implemented on the filmed image; label any planned path.
- **Live take:** keep frame/verdict and LED1 visible together via synchronized footage. Record board/build ID, sensor/lot, fixture, run ID and date. If the device is unenrolled, show that real status. Preserve the raw uncut take. An edited view may shorten waiting time only with elapsed time or a speed-up indicator; don’t hide failed trials or merge separate tests into a false single run.
- **Results:** group completed experiments into a single comparison card or two. Lead with actual board measurements. Use a compact result/count for each tested proposal area and label anything offline or synthetic. Show the strongest limitation explicitly. A blocked live segment must be labelled blocked; archived results do not substitute for end-to-end sensor evidence.
- **Release:** check sound, readability, LED visibility and playback on a second device. Review screen recordings for passwords, key material, device identifiers, raw debugger dumps and private paths; use sanitized excerpts.

## Report structure and evidence packet

Use the [working implementation report](../templates/implementation_report.md), then transfer the material into the confirmed organizer template. Write the abstract last, using only the strongest supported result.

1. **Abstract, problem and contributions**: state what was built and which evidence tiers support it.
2. **Hardware and architecture**: BOM, board revision, divider, probe fixture, calibration, TrustZone boundary, wire/run data, verifier and alarm; include the cutaway as an illustration rather than a measured figure.
3. **Methods and acceptance criteria**: protocol, defined controls, enrollment/held-out split, baseline builds, temperature/fixture provenance, fault rules, planned denominators and any deviations.
4. **Results**: separate board, offline from recorded traces, and synthetic results. For each result record numerator/denominator, device/build/run identifiers and condition. Link each figure and video segment to a row in the claims register and its run IDs.
5. **Limitations and conclusion**: distinguish incomplete tests, inconclusive results, observations from one board, and proposed criteria. Do not claim production readiness or physical anti-replay from packet replay.
6. **Reproducibility and appendices**: include source revision, toolchain, configuration and maps, fixture/photo, sampling settings, test commands, data origin, actual run counts and a redacted evidence index. Keep private keys, key-bearing artifacts and raw device dumps out of public GitHub and out of the video.

For each new result save: **run ID, date/time zone, operator, source/condition, build and fixture ID, sensor/lot/socket, expected and observed outcome, actual denominator, raw local archive reference or hash, sanitized screenshot/plot, report section and video timestamp**. Update the claim and run records together; do not add a measured run row for an unrun test.

## Owners and release checks

- **H:** verify parts, physical fixture, instruments, calibration and raw captures.
- **F:** approve/operate target tests and lock the filmed build. Use the archived H.3 recovery evidence and identify the build used for any later acquisition take.
- **V:** verify raw records and freshness, keep independent enrollment/evaluation folds, generate result tables.
- **D:** reconcile video and report claims, review both exports and verify the actual START requirements and receipt. The team-recorded acceptance deadline is **21 December 2026 at 23:59, time zone not confirmed**. [Public schedule](https://vlsid.org/call-for-design-contest/) differs; confirm the applicable slot, template, video limits and file/link requirements in the [clarification record](chairs_clarification_email.md) before submitting.
