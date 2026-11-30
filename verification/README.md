# ThermoSeal V (NO BOARD) — Secure TSW1 Verification, E1/E2 Attack Trials & Pilot Gate

PC-side verification, USB VCOM / simulated receiver, unattended E1/E2 security attack automation, and 3-feature Pilot Go/No-Go statistical variance engine built around the canonical ThermoSeal `TSW1` protocol (`../VLSID-main/thermoseal/host/verifier.py` and `../VLSID-main/thermoseal/firmware/window.c`).

---

## Folder Structure

```text
NO_BOARD_PC_TEST/
├── __init__.py              # Package export root
├── pyproject.toml           # Packaging & pytest configuration
├── main.py                  # Desktop GUI & CLI entry point
├── protocol.py              # TSW1 length-prefixed binary & hex/base64 line transport
├── verifier.py              # Wrapper around canonical thermoseal/host/verifier.py
├── serial_receiver.py       # USB VCOM / file / stdin / simulated binary & line receiver
├── database.py              # SQLite persistence (isolation_level=None, migrations, per-run queries)
├── simulator.py             # C-backed (window.c) TSW1 binary frame & attack generator
├── unattended_trials.py     # Persistent E1 (fixed-resistor) & E2 (replay) attack runner
├── pilot_variance.py        # 3-feature within/between-sensor ANOVA, dropout, & Pilot Gate
├── dashboard.py             # Tkinter + Matplotlib desktop GUI
├── config.py                # Paths, security key loading, transport, & serial settings
├── logger.py                # Rotating file & console logging
├── requirements.txt         # Runtime & test dependencies
├── README.md                # Usage & USB VCOM / SCI0 board-integration guide
├── database/                # SQLite databases & logs
├── data/                    # Captured/simulated TSW1 binary & hex files
├── exports/                 # Exported CSVs (frames, rejects, attempted_windows)
├── reports/                 # Exported Pilot Gate Markdown & JSON reports
└── tests/                   # Automated pytest security, receiver, DB, E1/E2, & stats suite
```

---

## Installation

Use Python 3.10+ with Tkinter support. Commands below use relative paths (no hardcoded drive paths).

```powershell
# From repository root (recommended package mode)
python -m pip install -r NO_BOARD_PC_TEST/requirements.txt

# Or inside NO_BOARD_PC_TEST/.venv
.\NO_BOARD_PC_TEST\.venv\Scripts\python.exe -m pip install -r NO_BOARD_PC_TEST/requirements.txt
```

---

## Running (PC-Only Simulation Mode)

From the repository root:

```powershell
# Launch Desktop GUI
python -m NO_BOARD_PC_TEST.main

# Run complete no-board TSW1 Pilot Gate + E1/E2 attack demo
python -m NO_BOARD_PC_TEST.main --demo

# Run Pilot Gate evaluation on stored physical-board frames (excludes TS_SYNTHETIC)
python -m NO_BOARD_PC_TEST.main --analyze

# Run Pilot Gate evaluation including synthetic simulation frames
python -m NO_BOARD_PC_TEST.main --analyze --include-synthetic

# Verify a single canonical TSW1 .bin fixture
python -m NO_BOARD_PC_TEST.main --receive-file VLSID-main/thermoseal/evidence/synthetic/preflight-20261130/normal.bin --device 1
```

From inside `NO_BOARD_PC_TEST/`:

```powershell
.\.venv\Scripts\python.exe main.py --demo
```

---

## Running Automated Tests

```powershell
# From repository root
.\NO_BOARD_PC_TEST\.venv\Scripts\pytest.exe NO_BOARD_PC_TEST/tests -v

# Or from inside NO_BOARD_PC_TEST/
.\.venv\Scripts\pytest.exe -v
```

---

## Key Management & Security Rules

- **Canonical TSW1 binary layout**: 40-byte little-endian header (`TSW1`, version `1`, flags, sample count `1..128`, `device`, `boot`, `sequence`, `challenge`, `interval_us`, `baseline_mohm`, `gain_mohm_per_mw`, `tau_ms`), `4 * count` bytes of `(drive, adc)` pairs (`0..4095`), and trailing 32-byte `HMAC-SHA-256`.
- **Real-board mode (`--board`)**:
  - Strictly blocks `PUBLIC_FIXTURE_KEY` (`0x00..0x1f`).
  - Requires a dedicated 32-byte key supplied via `--key-file <path>` or environment variable `THERMOSEAL_DEVICE_KEY_HEX` (64 hex characters).
  - Secret keys are never logged or stored in SQLite.
- **`TS_SYNTHETIC` separation**: Synthetic frames are marked `synthetic=1` in SQLite and **excluded** from real Pilot Gate decisions unless `--include-synthetic` is explicitly passed for PC simulation.

---

## Board-Integration Workflow (BGK-RA6E2 USB VCOM / SCI0)

Per `VLSID-main/thermoseal/BOARD_HANDOFF.md`:
1. **Hardware UART (`SCI0`)**: MCU pins `P411` (`TXD0`) / `P410` (`RXD0`) route through the on-board J-Link OB (`U3`) to **USB Virtual COM (`J8` Micro-USB B)**.
2. **Baud & Line Framing**: Default `115200` baud, 8N1.
   - Recommended wire framing from Non-secure UART task: **2-byte little-endian length prefix (`uint16_t`) followed by the exact `72 + 4 * count` binary `TSW1` bytes** returned by the TrustZone NSC copy service, OR `TSW1HEX:<hex>\n` / `TSW1B64:<b64>\n` for text-line debugging.
3. **Key Provisioning**: Provision each `BGK-RA6E2` unit with a unique 32-byte Secure-only HMAC key (`SSD` / Data Flash) and supply the matching 32-byte key to the PC receiver via `--key-file` or `THERMOSEAL_DEVICE_KEY_HEX`:
   ```powershell
   $env:THERMOSEAL_DEVICE_KEY_HEX = "<64-hex-chars>"
   python -m NO_BOARD_PC_TEST.main --board --port COM3 --baud 115200 --device 1
   ```
4. **Pilot Gate Checklist (6 Dec)**: Run >= 3 physical sensors × >= 20 cycles each with explicit reseating (`session_id` / `reseat_id`) and Socket A/B swap (`--socket`), then evaluate with `--analyze` (without `--include-synthetic`) so only real board measurements count toward `PILOT GATE: PASS / FAIL / INSUFFICIENT DATA`.
