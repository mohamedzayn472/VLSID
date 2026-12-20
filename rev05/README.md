> **Historical notes.** See the [20 December H021 Rev 2 handoff](../H021/README.md) for the current circuit, dashboard and tests. The steps below describe earlier revisions.

# R22 dashboard and Stage 3A recordings

Start with the [current handoff](../RESUME.md). The [3D inspection dashboard](cinema/Cinema.html) is the active preview. The [original signal viewer](stage3a/Preview.html) is the fallback. Both run offline with the same 13,500 pairs. Open the files locally after cloning. No server or board is needed.

![Inspection dashboard](cinema/Exterior.png)

[Zoom and pan](cinema/Inspection.png) · [Diagnostics](cinema/Diagnostics.png) · [Mobile](cinema/Mobile.png) · [Historical tour](cinema/Tour.mp4) · [Shooting script](stage3a/media/Script.pdf) · [Cinema shot changes](FILMING.md)

## Rebuild the dashboard

Use Python 3.10+ and Node.js with npm. From the repository root run these commands. On Windows, use npm.cmd if PowerShell blocks npm.ps1.

```sh
python rev05/check_recordings.py
cd rev05/cinema
npm ci --ignore-scripts
python make.py
python ../check_recordings.py
```

The checked-in mesh.json comes from the [R22 Blender assembly](../hardware/R22/ThermoSeal-R22.blend). The [measurement series](stage3a/runs.json) contains the bench labels, summary statistics and arrays of timestamp in microseconds, A0 and A1. The dashboard build combines these with stage.js, layout.html, diagnostics.js, style.css, monitor.css and the shared viewer logic in stage3a/instrument.js. Inspect the resulting Cinema.html after changes. The earlier viewer is a separate bundled file. Regenerate both for measurement changes. The original ZIP is needed only to repeat the full archive audit using stage3a/build_preview.py with its path as an argument.

For optional browser tests, from rev05/cinema run the following. The inspection test refreshes screenshots, so check the working tree afterward.

```sh
python -m pip install playwright
python -m playwright install chromium
python test_ui.py
python verify_zoom.py
```

The first test covers 3D and fallback modes, mobile widths, the evidence panel and CSV export. The second checks 72 sample positions across nine recordings, zoom, pan and reset. To re-record the tour install imageio-ffmpeg and run capture.py in the cinema folder. Review motion, labels and viewport cropping before using it in the video.

## Hardware and presentation

Use only [the Stage 3A carrier and mechanical drawings](stage3a/hardware/Assembly.md) for the next design review. The [schematic](stage3a/hardware/path.svg) is functional. The buffer pinout still needs verification. Run stage3a/hardware/make.py with trimesh, manifold3d and numpy to rebuild STL and SVG outputs from the tracked Rev04 source. Run these optional commands from the repo root with Blender 5.3 on PATH to rebuild the model and browser geometry. They regenerate outputs, so use a clean branch.

```sh
blender -b --disable-autoexec thermoseal/exhibit/Rev04/ThermoSeal-Pipe-Monitor-Rev04.blend --python rev05/stage3a/hardware/scene.py
blender -b --disable-autoexec rev05/stage3a/hardware/ThermoSeal-Rev05-H017.blend --python rev05/cinema/mesh.py
```

Then rerun the dashboard build. The Rev05 case and buffer deck passed digital mesh checks. Board positions are approximate. The Rev04 concept and original pin proposals are historical. Do not transplant old standalone firmware into the H017 target.

