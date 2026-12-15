# ThermoSeal Rev05 · Stage 3A preview

Open [Preview.html](Preview.html) locally in Chrome or Edge. All nine recordings are embedded. No server, firmware, local network, installation or external font is required. The previous dashboard is still available. This candidate does not connect to a board.

- [Motion walkthrough](media/Walkthrough.webm) · [Desktop](media/desk.png) · [Mobile](media/mobile.png)
- [Shooting PDF](media/Script.pdf) · [Editable narration and fallback lines](media/Script.md) · [Cycle results](results.csv)
- [Wiring, build notes and fit checks](hardware/Assembly.md) · [Signal path](hardware/path.svg) · [Blender model](hardware/ThermoSeal-Rev05-H017.blend)

**Start with N03 cycle 3.** Press restart to play from zero, or play to continue from pair 641. Click a phase or trace to inspect it. With the trace focused, arrow keys step one pair. The Ω button switches the trace from counts to resistance. The three dots per probe show the relative changes from that probe's first low mean. The animated ring envelope samples the excitation profile. The rotation, colour and decorative ripples are visual cues, not a model of pipe geometry, heat flow or temperature. Use the actual chart for measurements. Reduced-motion preferences suppress idle motion. CSV exports 1,500 derived rows with correct bench labels for the selected cycle.

## Evidence boundary

Stage 3A used three labelled thermistors with three cycles each. Each 30 s record contains 1,500 pairs. R was calculated per pair as 4,720 × A1 / (A0 − A1). Each phase summary omits 25 settling pairs and retains 475. Standard deviations use the sample formula. The mean low resistances were N01 5,792.38 Ω, N02 4,414.55 Ω and N03 4,273.77 Ω. Cycle 1 to 3 changes were −17.50, −83.96 and −53.80 Ω respectively. For each cycle, compute the mean low resistance of each probe using only the other eight cycles. The nearest mean predicted the held-out label in 9/9 cases. This describes a closed set of three known probes. No acceptance threshold, enrollment, generalization to new probes or authentication rate follows from it.

The original serial label FIX_4K7_BUF was inherited. Bench notes establish the physical labels. The archive lacks ambient readings and calibrated reference measurements. Recovery, return variability and high-drive shortfall remain unresolved. No claim of live telemetry, temperature conversion, secure signing, wireless reliability or installed hardware is made here. The earlier standalone Rev05 pin layout conflicts with H017. See the new wiring guide before any assembly. All core firmware is outside this change.

## Rebuild

Run python build_preview.py with the original ZIP path as an argument. The script checks the supplied SHA-256 and compares all 101 manifest hashes, all nine serial data tables with their CSV exports, and the 99 logged protected-memory digest pairs. It recalculates phase means and checks predictions. The verified archive SHA-256 is 01882c87bf5c2b2bad8c1f3b89cbfb2945c7fa0ae8b285c9ee1a47260f6329ab.

Run python check.py with Playwright Chromium and Pillow to create screenshots and test controls. Create the build directory if extracting a source-only copy. Use python motion.py to record the walkthrough. Run python media/print_script.py to refresh the PDF. The geometry generator hardware/make.py requires the original repository layout, Rev04 meshes, trimesh and manifold3d. Load the original Rev04 Blender file in Blender 5.3 background mode with --python pointing to hardware/scene.py to recreate the animation. It saves a separate copy.

Design references include [Linear's UI redesign](https://linear.app/now/how-we-redesigned-the-linear-ui) for interface hierarchy and [Grafana time series](https://grafana.com/docs/grafana/latest/visualizations/panels-visualizations/visualizations/time-series/) for inspecting measured signals. The ring drawing and controls are original and run offline.
