# ThermoSeal | H017 Stage 3A · 10-minute submission cut

Read the quoted lines. Leave the remaining seconds for the actions. This cut assumes only the verified archive is available. Keep the Recorded badge visible. Use the real fixture for the bench shots and caption all CAD views as proposed packaging. Speaker assignments are suggestions.

## 00:00–00:30 | Aswin · One reading, three probes

Open on the installed bead without touching it. Cut to a tight shot of N02 and N03 in the probe library. Hold the two numbers side by side for four seconds.

> If two thermistors differ by just a hundred and forty ohms on average, can we reliably tell them apart? And what happens if the same thermistor changes between measurements? Those questions shaped our latest ThermoSeal experiment. We’ll show you the circuit, replay a recorded measurement, and explain where the evidence still leaves us uncertain.

Fallback — Show the three labelled probe means from the results card. Keep the opening question.

## 00:30–01:15 | Aswin · The experiment

Title card “ThermoSeal / H017 / Stage 3A”. Show a three-by-three grid of probes and cycles. Highlight the last cell.

> In a pipe monitoring system, a temperature change and a change in the sensing circuit can both move the reading. We wanted to see what the electrical signal itself could tell us. Our first experiment used three physical thermistors, labelled N01, N02 and N03. We recorded three cycles from each one. The sensors were measured in sequence, with no external heating. The nine recordings let us compare variation within a probe against differences between probes. We’ll start with the last recording, N03 cycle three, and then step back to compare all nine.

Fallback — Open results.csv and highlight the three rows for each probe. The pipe installation is a proposed application.

## 01:15–02:00 | Mohamed · The two measurements

Trace the drawing from left to right. Overlay “DA0 → buffer → 4,720 Ω → NTC → ground”. Point to A0 and A1 in different colours.

> The RA6E2 sets an excitation level on its digital-to-analog converter. A buffer drives the divider. Our first ADC input, A0, measures the actual drive after that buffer. The second input, A1, measures the junction between the series resistor and the thermistor. Why use two channels? The drive we ask for and the drive we receive can differ. Measuring both gives us the information we need to calculate resistance, even when the excitation falls short of the command.

Fallback — Show hardware/path.svg full screen and use the cursor to follow each signal.

## 02:00–03:00 | Rohan · Working fixture and proposed carrier

Film the untouched bench wiring, then the component drawing and Blender frame 100. Caption the transition “Proposed Rev05 carrier”. Show the buffer deck and ports.

> This is the working Stage 3A fixture. We are preserving the series resistance of four thousand seven hundred and twenty ohms, the buffer and both measurement points. The next assembly moves the connections onto a soldered zero PCB. It gives us separate access to the output of the buffer, the divider midpoint and ground. The enclosure has a removable deck for the existing buffer and space for the kit’s environmental sensor and wireless module. Before making the move we need to verify the buffer connections, power rails and physical dimensions. Then we’ll repeat the electrical checks so we can tell whether the new wiring changes the result.

Fallback — If bench photography is unavailable, keep the design label visible. Start with “Here is the proposed carrier for the Stage 3A circuit.” Leave out the first sentence above.

## 03:00–04:00 | Mohamed · How a cycle works

Use the three phase buttons. Show the index changes at 500 and 1,000. Zoom into the shaded start of each phase.

> A cycle lasts thirty seconds. Every twenty milliseconds the instrument records one pair of ADC readings. The first ten seconds establish a low baseline. Then we step the DAC command from twelve hundred to thirty-two hundred. Ten seconds later we return to twelve hundred. That produces five hundred pairs per phase and fifteen hundred pairs per cycle. We retain the raw transitions. For phase statistics we leave out the first twenty-five pairs, equivalent to half a second, and average the remaining four hundred and seventy-five observations. This gives each phase the same analysis window. The return phase also lets us ask whether the signal has really settled.

Fallback — Use the exported CSV and show rows with sample indices 0, 500 and 1,000. Leave the phase markers visible for five seconds.

## 04:00–05:00 | Mohamed · Integrity and scope

Show the evidence dialog and a redacted checkout log. Keep the words “Logged before and after” in frame. Show raw metadata beside the bench identifiers.

> Across nine runs the firmware reported fifty-four thousand ADC conversion starts, thirteen thousand five hundred sample pairs and zero acquisition errors. We compared the raw serial records with the nine exported tables, row by row. They matched. All one hundred and one manifest entries verified. The eleven protected-region hashes recorded before and after each run also matched. There is one important detail about the labels. The diagnostic firmware still prints an older fixed-resistor identifier. We used the physical sensor and cycle recorded in the bench notes. These checks give us confidence in the recorded files. They cannot establish the identity of a newly connected sensor.

Fallback — Use the archive verification summary and an example bench note. Keep the identifier caveat audible.

## 05:00–06:00 | Shathish · Reading the instrument

Open Preview.html, select N03 and Cycle 3. Show the orange A0 line, cyan A1 line, the resistance view and the library. Close the evidence dialog before the next shot.

> This dashboard replays the Stage 3A recordings offline. The top number is the resistance at the selected sample. The orange line follows the drive and the blue line follows the midpoint. The rings give a visual summary of the excitation profile. Their radius changes with the recorded drive. The chart beneath them is where we inspect exact samples. We can switch from ADC counts to resistance, move the cursor through a cycle and export the selected recording. The probe library shows the overall low mean for each thermistor. The values below the cycle selector describe only the chosen recording. We have no ambient reading for these runs, so we keep the display in ohms.

Fallback — Play Walkthrough.webm marked “Recorded screen capture · 4× replay”, or show desk.png. The recording and the preview use the same dataset.

## 06:00–06:20 | Mohamed · Demo 1 / Timing

Set 2× speed, press restart and let the cycle finish in 15 seconds. Leave the recorded badge visible. Return speed to 1×.

> Here is the full thirty-second recording at twice normal speed. Watch the drive step up and return. The playback clock follows the samples, and the phase indicator changes at ten and twenty seconds.

Fallback — Click each phase manually. Say “These are the three phase boundaries in the recording.”

## 06:20–06:45 | Rohan · Demo 2 / Resistance

Reload the preview to restore N03 cycle 3, pair 641. Hold the calculation card. Show the difference between the selected sample and the phase mean.

> At this point the drive reads two thousand three hundred and ninety-nine counts. The midpoint reads eleven hundred and thirty-eight. We multiply the midpoint by the series resistance and divide by the difference between those two counts. That gives about four thousand two hundred and sixty ohms for this pair.

Fallback — Show desk.png and overlay “4,720 × 1,138 / (2,399 − 1,138) = 4,259.60 Ω”. This is one sample.

## 06:45–07:10 | Rohan · Demo 3 / High drive

Hold N03 cycle 3 in ADC view. Compare requested DAC code 3,200 with settled A0 mean 2,402.71 counts. Label both units.

> The high command is thirty-two hundred. Across the settled high phase, A0 averages about twenty-four hundred counts. This shortfall is still under investigation. We have no calibrated reference or synchronized measurements across the buffer to pinpoint its cause.

Fallback — Show the high_a0_mean field in stage3a_summary.csv. Do not infer a measured voltage from the nominal reference.

## 07:10–07:35 | Rohan · Demo 4 / Return instability

Switch to Ω and select Return. Point to the spread of the trace. Highlight the return standard deviation.

> The drive returns to its low setting. Now look at how widely the resistance varies. For this cycle the return standard deviation is nearly ninety-five ohms, compared with about thirty-six at the initial low setting. The return command alone cannot establish thermal recovery.

Fallback — Use the last row of results.csv and the original low_sample_sd_ohms value. State the numbers without attributing them to a specific cause.

## 07:35–07:55 | Shathish · Demo 5 / Baseline drift

Select N02, then switch through cycles 1, 2 and 3. Open the evidence table to hold all three values.

> N02’s low mean drops from about forty-four fifty-seven to forty-three seventy-three ohms. N03 also drifts down across its three cycles. We need controlled ambient readings and repeatable recovery intervals to interpret that trend.

Fallback — Highlight the N02 and N03 rows in results.csv. Say “The direction is visible across all three recorded cycles for each probe.”

## 07:55–08:15 | Shathish · Demo 6 / Held-out check

Show the prediction column of results.csv, then the 9 / 9 figure. Caption “Offline · three known probes”.

> We held out one cycle at a time and compared its low resistance with the nearest probe mean calculated from the remaining cycles. All nine labels matched. Every probe was already represented in the comparison set.

Fallback — Use the saved results table. Keep the known-probe qualifier on screen.

## 08:15–08:30 | Mohamed · Demo 7 / Traceability

Download N03 cycle 3 as CSV. Match zero-based index 640 to displayed pair 641 and the original export. Hold for three seconds.

> We can trace this screen reading back to its recorded ADC pair. The export includes the bench label, original timestamp, both channels and the calculated resistance.

Fallback — Show the original CSV row and the screenshot side by side. Explain that the original label is inherited from diagnostic firmware.

## 08:30–09:15 | Aswin · What the results support

Show the three low means in ohms. Highlight 5,792.38, 4,414.55 and 4,273.77. Place the within-probe changes next to the 140.78 Ω separation.

> Averaged over three cycles, N01 is clearly separated from the other two probes in this dataset. N02 and N03 are much closer. Their low means differ by about one hundred and forty-one ohms. N02 alone shifted by nearly eighty-four ohms from its first cycle to its last. That scale of movement matters. A good result on this small dataset could depend on the conditions of the session. We have no enrollment decision, acceptance threshold or estimate of false accepts for unfamiliar probes.

Fallback — Use the printed results card. Keep the low means separate from individual cursor readings.

## 09:15–09:45 | Aswin · Next tests

Show the vent, empty buffer deck and wireless module positions. Finish with a physical shot of N03 if available.

> Next we plan to log local temperature and humidity with the HS4001, compare the DAC and buffer outputs at the same time, and repeat the measurements after recovery and reseating. The DA16600 is our proposed wireless link. We’ll compare it with the serial record before using it for a demonstration.

Fallback — Use the CAD render labelled “Planned integration”. Neither module supplied these nine recordings.

## 09:45–10:00 | Team · Credits

> ThermoSeal recorded nine complete cycles. Our next question is whether those fingerprints hold across conditions.

Roll credits for Mohamed Zayn Ismail, Rohan Kishore P, Shathish K and Aswin Annamalai M. Credit the Renesas kit and actual contributions. For a strict cap, start credits under the final line and end by 09:58.
