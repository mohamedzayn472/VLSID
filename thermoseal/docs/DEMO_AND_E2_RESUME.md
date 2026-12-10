# ThermoSeal demo and offline E2 resume guide

Updated 2026-12-10. Start with the [H-017 external-source control](H017_BENCH.md), then schedule integrated acquisition. This is an implementation handoff, not a test result. Preserve the [original evaluation plan](../../ThermoSeal_Execution_Plan.md) and use the [checkpoint](PROJECT_STATUS.md) for current target evidence. The immediate goal is one repeatable board capture and one uncut demo take; the offline E2 comparison does not block filming.

## 1. Bench inventory and first actions

| Item | Status / action |
| --- | --- |
| BGK-RA6E2, MF52 beads | One kit in hand. Team reports ten HaiWang MF52 4.7 kΩ (at 25 °C), B=3600 K beads; count is team-reported. Retain the reported labels N01–N08 and SP-1/SP-2 and record part/lot provenance. Eight beads meet the count, but two traceable lots are still unconfirmed. One bead is enough for the live demo. |
| Two-pin pluggable terminals | 2.54 mm type received. Verify complete mating halves and reliable short leads; assemble two repeatable socket positions for the reseating pilot. |
| Breadboard, jumpers, DIP switch | Breadboard and jumpers reported available; verify fit and strain relief. Four-way DIP received but remains unwired unless separately adopted and validated. |
| Fixed resistors | H-002 reported two measured 4.73 kΩ resistors. Measure the actual upper and lower resistors used for H-017. 4.7 kΩ / 1% is a candidate series resistor, not a validated DAC configuration. Use bench Check 2 to verify drive loading, settling, reference and noise before freezing the value. |
| Equipment | Lab borrowing is available for DMM, two-channel scope and probes, reference thermometer, controlled-temperature enclosure and decade box / measured series resistors. Confirm booking and actual instruments. Verify data-capable Micro-USB B cable on J8 and SCI0 Virtual COM on the demo PC. |
| Exhibit | Use the cutaway motor concept, nominal 240 × 170 mm base: exposed MF52 bead, two-pin terminal, removable electronics tray and a sight opening for the board's LED1. The motor, windings and housing are printed scenery; no live motor, heater, pump or external LED. Dry-fit the actual board, breadboard, terminal and USB plug; verify LED1 sightline. The team's Blender rehearsal is not hardware evidence or fabrication sign-off. |

1. H + F: use the [board handoff](../BOARD_HANDOFF.md) for the approved fixture, fixed-resistor check and first labeled NTC trace. Confirm count, socket, interval, applied drive codes, ADC codes and real divider settings. Rehearse with the tray open before printing or closing it.
2. F + V: capture a complete signed TSW1 NTC window via J8/SCI0, verify it on the existing PC verifier, then submit the identical bytes against the same freshness database. This checks message integrity and freshness, not physical sensor identity. Keep the original frame and its metadata private until sanitized for publication.
3. F: confirm a healthy LED1-off baseline and a repeatable controlled dropout that turns the on-board LED on; confirm reconnect behavior according to the accepted procedure. Unenrolled or invalid windows may alter the alarm state; do not force it off just for the video. No target workspace changes, programming, resets or wiring changes are authorized by this handoff.
4. D: follow the [shot list](video_shot_list.md). Keep the model, LED window and PC verdict visible in the uncut take. Label archived Gate 4/5 footage or logs as a separate board result; those tests did not come from this sensor disconnect.

## 2. Offline E2 with board-recorded traces (planned, not implemented or run)

Purpose: compare matched challenge/response windows against a reused response under a different drive pattern using the actual portable analysis code. This exercises the detector **after sample acquisition**, not the physical ADC path. It is separate from PC packet replay and does not close physical E2.

**Inputs and gate.** For the same labeled bead, collect real windows A and B with distinct drive sequences, equal sample counts and intervals, and comparable starting conditions. Preserve challenge ID, session/socket, build and fixture revision, raw drive/ADC sample pairs, interval, measured divider/reference configuration, and provenance. Keep data used for enrollment/threshold selection separate from held-out runs. If there are no real traces, use existing synthetic controls only as a rehearsal and label them synthetic; do not invent readings or board run IDs.

**Implementation on resume.**

- Add a small host-only runner, for example in `thermoseal/host/`, around the existing [`ts_analyze()`](../firmware/window.c). Use [`fixture_driver.c`](../host/fixture_driver.c) for the existing harness pattern, not for its hard-coded 10 kΩ, 500 ms, synthetic enrollment or thresholds. Pass the validated real fit configuration and enrollment (if available). Use fresh equivalent detector state for each independent case. Keep current golden preflight fixtures unchanged.
- Run A drive + A ADC and B drive + B ADC as matched controls, then B drive + saved A ADC as the offline replay case. Preserve the two distinct source-window IDs. Infer a new detector result from the samples; do not reuse recorded flags, rewrite signed frames or count a PC freshness rejection. Keep the raw input files immutable.
- Emit case IDs, provenance, flags, fitted features where available, and the actual pass/reject/unscored counts. Classify an invalid-input/dropout rejection separately from a valid-range poor fit or enrolled identity mismatch. An unenrolled or invalid window is not proof of identity rejection. If a matched genuine control fails, mark the comparison inconclusive. Multiple pairings from the same capture are not independent physical trials.
- Run the existing [host preflight](../README.md) from a fresh output directory after implementing the runner. Add a run row only after execution, with actual case counts and a label such as **offline, board-recorded input**. Test results from this runner will not constitute target firmware integration or a board demo.

## 3. Remaining original tests and claims

- **E1:** physical fixed-resistor substitution is separate from the initial bench sanity check; keep actual counts. **B3:** run stepped-resistance/drift and clean-window checks on the same traces for both comparison methods.
- **Physical E2:** requires an independent recorded-response fixture during fresh board challenges. **E3:** requires responses that react to current excitation and independently measured delay. Neither is evidenced by the offline runner, same-packet PC replay, or a simulated video. Do not buy hardware solely to finish the minimum cut. Defer explicitly if not run; E4 is optional.
- **Identity pilot:** at least three labeled beads × 20 attempts, with reseats and both sockets. Extended study: eight same-part beads from two traceable lots at two recorded conditions. If only one lot is available, report the one-lot scope. Keep actual denominators and separate enrollment from evaluation.
- **C1/B1 and recovery:** existing board-only isolation and logger checkpoints are useful evidence, not the full matched flat/TrustZone comparison or physical sensor run. See [claims](../templates/claims.csv) and [runs](../templates/runs.csv).
