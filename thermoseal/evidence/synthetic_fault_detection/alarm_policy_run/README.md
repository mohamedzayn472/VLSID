# Fault detector and Secure alarm rehearsal

From the repository root, run the following commands with a fresh output directory.

```powershell
.\thermoseal\check.ps1
python -B thermoseal/host/run_alarm_policy_dry_run.py --output alarm-review
```

The preflight exercises the Secure wiring with a virtual clock and LED. Capture starts with its alarm asserted. After a detector timeout, three clean samples, a quiet tick and a local clear, the detector latch reads 0 and LED1 demand reads 1. Releasing the capture alarm then drops LED1 demand to 0. Bind the capture alarm callback to `ts_app_capture_alarm` when integrating the board.

The samples CSV records 665 synthetic observations. The fixture verdict CSV records five independent first/duplicate verdict pairs, including the public synthetic unenrolled fixture from the authentication handoff. The summary identifies the tested source commit. The archived M33 compile note is historical. F owns approval of the proposed clear policy, scheduling and real LED1 measurements.
