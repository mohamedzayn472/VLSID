# ThermoSeal inspection preview

Open Cinema.html directly. It contains the model, controls and all nine Stage 3A recordings. Tour.mp4 shows the animated views and an inspection example. It is a recorded-data preview. Firmware, sensor telemetry and live alarms are outside this build.

## Inspect

Choose Exterior, Service or Exploded. Drag to rotate. Use the wheel, pinch, + or − to magnify between 60% and 400%. Above 100%, select Pan or hold Shift while dragging. Click the percentage to recenter at 100%. The curved arrow resets rotation as well. Keyboard users can focus the model and use arrows, Shift + arrows, +, − and 0. Changing view resets the camera. WebGL is required for free rotation. The fallback offers zoomable renders.

## Interpret

The five diagnostic fields describe the recording at the playback cursor. The window ends at that sample, spans up to one second and excludes the first 25 pairs of each 500-pair phase. Baseline shift uses the same probe’s first cycle as a descriptive comparison. The sample gap counter uses intervals over 30 ms for the 20 ms nominal sampling period. These are review aids, not calibrated alarm thresholds. Select Diagnostics for phase means and the return difference. In contrast to the rolling statistics, the phase table covers the complete selected recording.

## Rebuild in this workspace

Run python make.py from this directory using the existing build dependencies. To regenerate the mesh, run Blender in background mode on the Stage 3A .blend with mesh.py from the repository. The bundle uses Three.js 0.170.0 and esbuild installed by npm ci in rev05/cinema/. The HTML contains the Three.js license. Python scripts test_ui.py and verify_zoom.py use Playwright Chromium. capture.py uses imageio-ffmpeg for the video.
