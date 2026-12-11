# ThermoSeal V (NO BOARD) — Secure TSW1 Verification, E1/E2 Attack Trials & Pilot Gate

PC-side verification, USB VCOM / simulated receiver, unattended E1/E2 security attack automation, and 3-feature Pilot Go/No-Go statistical variance engine built around the canonical ThermoSeal `TSW1` protocol (`thermoseal/host/verifier.py` and `thermoseal/firmware/window.c`).

---

## Folder Structure

```text
verification/
├── __init__.py              # Package export root
├── pyproject.toml           # Packaging & pytest configuration
├── main.py                  # Desktop GUI & CLI entry point
├── protocol.py              # TSW1 length-prefixed binary & hex/base64 line transport
├── verifier.py              # Wrapper around canonical thermoseal/host/verifier.py
├── serial_receiver.py       # USB VCOM / file / stdin / simulated binary & line receiver
├── database.py              # SQLite persistence (isolation_level=None, migrations, per-run queries)
├── simulator.py             # C-backed (window.c) TSW1 simulator using shared persistent DLL cache
├── unattended_trials.py     # Persistent E1 (fixed-resistor) & E2 (replay) attack runner
├── pilot_variance.py        # 3-feature within/between-sensor ANOVA, socket-swap & Pilot Gate
├── dashboard.py             # Tkinter + Matplotlib desktop GUI
├── config.py                # Paths, security key loading, transport, & serial settings
├── logger.py                # Rotating file & console logging
├── requirements.txt         # Runtime & test dependencies
├── README.md                # Usage & USB VCOM / SCI0 board-integration guide
├── database/                # SQLite databases & logs (gitignored)
├── data/                    # Captured/simulated TSW1 binary & hex files
├── exports/                 # Exported CSVs (gitignored)
├── reports/                 # Exported Pilot Gate Markdown & JSON reports (gitignored)
└── tests/                   # Automated pytest test suite
```

---

## Installation

Use Python 3.10+ with Tkinter support. All commands below run from the repository root using repository-relative paths.

```powershell
# Install package dependencies
python -m pip install -r verification/requirements.txt
```

---

## Running (Package & CLI Execution)

From the repository root:

```powershell
# Show CLI help
python -m verification.main --help

# Launch Desktop GUI
python -m verification.main

# Run complete no-board TSW1 Pilot Gate + E1/E2 attack demo
python -m verification.main --demo

# Run Pilot Gate evaluation on stored physical-board frames (excludes TS_SYNTHETIC)
python -m verification.main --analyze

# Run Pilot Gate evaluation including synthetic simulation frames
python -m verification.main --analyze --include-synthetic

# Verify a single canonical TSW1 .bin fixture
python -m verification.main --receive-file thermoseal/evidence/synthetic/preflight-20261130/normal.bin --device 1
```

Direct script execution (`python verification/main.py --help`) is also supported without depending on the current working directory.

---

## Running Automated Tests

From the repository root:

```powershell
python -m pytest verification/tests -v
```

---

## Shared Persistent DLL Cache & Windows Behavior

`TSW1Simulator` compiles `thermoseal/firmware/window.c` into a native shared library (`tsw1_window.dll` on Windows, `tsw1_window.so` on POSIX) stored in a **shared persistent platform user cache** outside the repository and outside `pytest` temporary directories:

- **Windows default:** `%LOCALAPPDATA%\ThermoSeal\cache\native\<os>-<arch>-<compiler>-<build_version>-<src_hash>\tsw1_window.dll`
- **Linux/macOS default:** `${XDG_CACHE_HOME:-~/.cache}/thermoseal/native/<os>-<arch>-<compiler>-<build_version>-<src_hash>/tsw1_window.so`
- **Override:** set `THERMOSEAL_CACHE_DIR` if a custom shared directory is desired.

On Windows, `ctypes.CDLL` retains a loaded DLL in process memory until process exit, so attempting to delete a DLL from a `pytest` `tmp_path` causes `PermissionError: [WinError 5]`. To prevent this:
1. The DLL is compiled once into the shared user cache and reused across simulator instances and test runs.
2. `TSW1Simulator` supports deterministic cleanup via `close()` and `with TSW1Simulator(...) as sim:` (joining worker threads and releasing instance state without deleting the shared DLL).

---

## Pilot Gate Mandatory Criteria (Including Socket-Swap)

`PilotVarianceAnalyzer.evaluate_pilot_gate()` enforces all mandatory checks before returning `PASS`:

1. **Sensor Count:** At least `3` distinct sensors (`>= 3`).
2. **Cycle Count:** At least `20` attempted cycles per sensor (`>= 20`), retaining `TS_POOR_FIT` and `TS_DROPOUT` in the attempted denominator.
3. **Reseating Evidence:** At least `2` distinct `(session_id, reseat_id)` groups per sensor.
4. **Feature Completeness:** Valid data for all 3 thermal features (`baseline_mohm`, `gain_mohm_per_mw`, `tau_ms`).
5. **Between-Sensor vs Within-Sensor Spread:** `between_sensor_std > within_sensor_std` independently for all 3 features (via unbalanced one-way random-effects ANOVA).
6. **Mandatory Socket-Swap Check (`SOCKET-SWAP CHECK`):**
   - At least `2` distinct sockets (`>= 2`).
   - Paired measurements for the same sensors across Socket A and Socket B (`analyze_socket_swap` returns `status = ok`).
   - Missing socket pairs reported explicitly.
   - `abs(mean_paired_difference) < between_sensor_std` evaluated independently for `baseline_mohm`, `gain_mohm_per_mw`, and `tau_ms`.
7. **Data Quality:** Per-sensor dropout and poor-fit rates reported descriptively.

Decision rule:
- **`INSUFFICIENT DATA`** if required sensors, cycles, reseating, feature estimability, or paired socket-swap evidence are missing.
- **`FAIL`** if sufficient evidence exists and either between-vs-within spread or the socket-swap criterion fails on any feature.
- **`PASS`** only when every mandatory criterion succeeds.

---

## Key Management & Board Integration (BGK-RA6E2 USB VCOM / SCI0)

Pin the expected device in the GUI Device ID field or pass `--device` for COM, file and stdin intake. Record `--run-id`, `--sensor-id`, `--socket-id`, `--session-id` and `--reseat-id` for physical captures. The equivalent fields are in the Serial Monitor. Board serial defaults to length-prefixed binary. The monitor presents tag verification, measurement verdict and the alarm derived from signed capture flags. The Secure LED can also be held on by its local detector latch.

The synthetic replay counter is a PC verifier check using an identical signed packet. Physical recorded-response E2 has a separate run register and remains pending.

For the identity feature CSV, prepare a label file with `run_id,split,condition`. Use `enroll` or `test` for the split and assign each session to one split. Export the authenticated records from a single origin.

```powershell
python -m verification.export_identity --db $captureDb --labels $labelsCsv --output $identityCsv
```

The exporter creates a new file, keeps each window traceable to its device, boot and sequence, and converts the three milli-unit fields for `thermoseal/host/identity.py`. Signed quality failures stay in the export as invalid windows. Use `--origin synthetic` for a synthetic dataset. The synthetic signer uses the native firmware library, so simulation requires GCC or Clang.

- **Real-board mode (`--board`)** strictly blocks `PUBLIC_FIXTURE_KEY` (`0x00..0x1f`) and requires a 32-byte key via `--key-file` or `THERMOSEAL_DEVICE_KEY_HEX`. Secret keys are never logged or stored in SQLite.
- **`TS_SYNTHETIC` frames** are excluded from real Pilot Gate decisions unless `--include-synthetic` is explicitly supplied.
- Per `thermoseal/BOARD_HANDOFF.md`, MCU `SCI0` (`P411`/`P410`) bridges through J-Link OB to **USB Virtual COM (`J8`)** at `115200` baud:
  ```powershell
  $env:THERMOSEAL_DEVICE_KEY_HEX = "<64-hex-chars>"
  python -m verification.main --board --port COM3 --baud 115200 --device 1
  ```
