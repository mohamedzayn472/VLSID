# V (NO BOARD) — PC Serial Receiver, Automated E1/E2 Trial Logging & Pilot Variance Analysis

A complete, standalone **PC-only** experimental data collection, verification, unattended trial-automation, and statistical variance analysis suite. No physical microcontroller board or external hardware is required; all workflows run using simulated serial frames, JSONL files, or `stdin`, while supporting real COM ports via `pyserial`.

---

## Folder Structure

```text
NO_BOARD_PC_TEST/
├── main.py                  # Desktop GUI & CLI entry point
├── serial_receiver.py       # Serial frame receiver (simulated, JSONL, stdin, pyserial COM)
├── protocol.py              # Configurable frame protocol encoder/decoder (JSONL / CSV)
├── verifier.py              # Frame validation & SQLite logging
├── unattended_trials.py     # Unattended E1/E2 trial-counter automation + crash recovery
├── pilot_variance.py        # Within-socket, between-socket & socket-swap variance analysis
├── simulator.py             # Configurable, seeded multi-device/socket test data generator
├── database.py              # Thread-safe SQLite storage, queries, and CSV export
├── dashboard.py             # Tkinter desktop GUI with live monitor & matplotlib charts
├── config.py                # Application, protocol, serial, and trial defaults
├── logger.py                # Structured console & rotating file logging
├── requirements.txt         # Python dependencies (pyserial, pytest, matplotlib)
├── README.md                # Installation and execution instructions
├── database/                # SQLite database files & runtime logs
├── data/                    # Generated/sample JSONL input files
├── reports/                 # Exported pilot variance Markdown & JSON reports
├── exports/                 # Exported CSV files (frames & rejects)
└── tests/                   # Automated pytest test suite
```

---

## Installation

Python 3.10+ with Tkinter support is recommended.

```powershell
cd D:\VLSID-main\NO_BOARD_PC_TEST

# Using the preconfigured virtual environment (or create your own):
# python -m venv .venv
# .\.venv\Scripts\Activate.ps1
# pip install -r requirements.txt
```

Using the project `.venv`:
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

---

## Running the Application

### 1. Launch Desktop GUI (Default)
```powershell
.\.venv\Scripts\python.exe main.py
```
The GUI includes five tabs:
- **Dashboard**: Receiver status, active Run ID, E1/E2 counts, accepted/rejected counts, quick pilot generator.
- **Serial Monitor**: COM port selection & baud rate (`pyserial`), Simulated Data Mode (JSONL replay & fault-injection burst), live color-coded frame log.
- **Trial Automation**: Configurable E1/E2 counts, interval, devices/sockets, Start / Pause / Resume / Stop, progress bars, and interrupted-run recovery.
- **Database**: View accepted `frames` and `rejects`, search/filter by Run ID / Event / Socket, export CSVs to `exports/`.
- **Pilot Analysis**: Filterable Within-Socket, Between-Socket, and Socket-Swap tables, embedded Matplotlib charts, and Markdown/JSON report export to `reports/`.

### 2. Run Complete End-to-End No-Board Demo (CLI)
```powershell
.\.venv\Scripts\python.exe main.py --demo
```
This generates a seeded simulated dataset (including fault-injected duplicates/malformed frames), streams it through `SerialFrameReceiver` -> `FrameVerifier` -> SQLite, runs an unattended E1/E2 trial sequence, exports CSVs to `exports/`, and writes the pilot variance report to `reports/`.

### 3. CLI Sub-Modes
```powershell
# Ingest frames from a JSONL file
.\.venv\Scripts\python.exe main.py --receive-file data\sample.jsonl

# Ingest frames from stdin
Get-Content data\sample.jsonl | .\.venv\Scripts\python.exe main.py --receive-stdin

# Receive from a real COM port (when hardware is attached)
.\.venv\Scripts\python.exe main.py --port COM3 --baud 115200

# Run unattended E1/E2 automation
.\.venv\Scripts\python.exe main.py --run-trials --e1 20 --e2 20 --interval 0.01

# Run pilot variance analysis and export report
.\.venv\Scripts\python.exe main.py --analyze --export-report reports\pilot_report.md
```

---

## Running Automated Tests

```powershell
cd D:\VLSID-main\NO_BOARD_PC_TEST
.\.venv\Scripts\pytest.exe -v
```

---

## Protocol & Database Contract

Default newline-delimited JSON frame format:
```json
{"run_id":"RUN001","seq":1,"event":"E1","socket_id":"S1","trial_id":"E1-00001","device_id":"D1","value":1.234}
```

SQLite tables in `database/v_trials.db`:
- `frames`: `id`, `received_timestamp`, `run_id`, `sequence_number`, `event`, `socket_id`, `trial_id`, `device_id`, `measurement_value`, `raw_frame`
- `rejects`: `id`, `received_timestamp`, `raw_frame`, `rejection_reason`
- `counters`: `run_id`, `event`, `accepted_count`
- `trial_runs`: persistent unattended trial state for pause/resume and crash recovery.
