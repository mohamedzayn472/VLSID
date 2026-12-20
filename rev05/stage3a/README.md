# H017 Stage 3A recordings

[Current prototype](../../README.md) · [R22 viewer](../cinema/Cinema.html) · [Cycle results](results.csv) · [ADC samples](runs.json)

Open [Preview.html](Preview.html) locally for the original signal viewer. All nine recordings are embedded. No board or server is required.

**Start with N03 cycle 3.** Press restart to play from zero, or play to continue from pair 641. Click a phase or trace to inspect it. With the trace focused, arrow keys step one pair. The Ω button switches the trace from counts to resistance. The three dots per probe show the relative changes from that probe's first low mean. The animated ring envelope samples the excitation profile. The rotation, colour and decorative ripples are visual cues, not a model of pipe geometry, heat flow or temperature. Use the actual chart for measurements. Reduced-motion preferences suppress idle motion. CSV exports 1,500 derived rows with correct bench labels for the selected cycle.

## Evidence boundary

Stage 3A used three labelled thermistors with three cycles each. Each 30 s record contains 1,500 pairs. R was calculated per pair as 4,720 × A1 / (A0 − A1). Each phase summary omits 25 settling pairs and retains 475. Standard deviations use the sample formula. The mean low resistances were N01 5,792.38 Ω, N02 4,414.55 Ω and N03 4,273.77 Ω. Cycle 1 to 3 changes were −17.50, −83.96 and −53.80 Ω respectively. For each cycle, compute the mean low resistance of each probe using only the other eight cycles. The nearest mean predicted the held-out label in 9/9 cases. This describes a closed set of three known probes. No acceptance threshold, enrollment, generalization to new probes or authentication rate follows from it.

The original serial label FIX_4K7_BUF was inherited. Bench notes establish the physical labels. The archive lacks ambient readings and calibrated reference measurements. Recovery, return variability and high-drive shortfall remain unresolved. No claim of live telemetry, temperature conversion, secure signing, wireless reliability or installed hardware is made here.

## Check the data

Run `python rev05/check_recordings.py` from the repository root. It checks pair counts, spacing, phase statistics, held-out labels and both embedded viewer datasets. The verified input archive SHA-256 is `01882c87bf5c2b2bad8c1f3b89cbfb2945c7fa0ae8b285c9ee1a47260f6329ab`. Only a full regeneration with `build_preview.py` needs that original private archive.

For browser interaction and export checks, run `python rev05/stage3a/check.py` with Playwright Chromium and Pillow installed. Screenshots go to the ignored build folder.
