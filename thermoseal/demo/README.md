# ThermoSeal demo firmware

The demo uses the H‑017 Secure GPT0, DAC and two-channel ADC path at 20 ms. Each challenge starts a 2,400-pair probe lasting about 48 seconds. The Secure signer retains one reading every 500 ms for a 96-sample TSW1 frame. The frame carries the DAC command and AN001 reading. AN000 and AN001 both feed the electrical continuity check.

Non-Secure SCI0 sends the sealed frame through J-Link VCOM at 115200 8N1. The UART record is 458 bytes, a two-byte little-endian length followed by the 456-byte TSW1 frame. Save the record in binary and pass the frame body to the [PC verifier](../host/verifier.py). Retain the same SQLite freshness database when replaying the original bytes.

Secure LED1 on P104 combines the existing capture alarm and a detector latch. An out-of-range pair or missing scan can latch the detector during the probe. Three consecutive clean pairs and an explicit Secure local-clear request can release the latch. Capture failures, poor fit, unenrolled probes, dropout, drift and identity mismatch can still keep LED1 on. The electrical checks are provisional. Between probes the ADC is idle.

## Offline build and checks

Use the [isolated e² studio project](E2STUDIO.md) to build the pair from the IDE or from its headless command line.

Run the following from the repository root on the bench PC. The build uses the preserved H‑017 project and Option A signing objects under `C:/workspace` with the pinned Renesas FSP 6.6.0 and Arm GCC 13.2.1 toolchain. The tests use native MinGW GCC and Python 3.

```powershell
.\thermoseal\demo\Build-IsolatedDemo.ps1 -OutputDirectory C:\workspace\thermoseal-demo-build
.\thermoseal\demo\Run-OfflineDemoChecks.ps1 -OutputDirectory C:\workspace\thermoseal-demo-checks
```

The build produces a paired Secure code-only binary at `0x00000000` and a Non-Secure binary at `0x00008000`, plus both ELFs, maps and symbol lists. Use the symbol lists that came with the pair. The offline test runs the acquisition and signing code with mocked hardware, checks both alarm inputs and passes the exported packet through the real verifier. Its disposable key, simulated capture and freshness database are test evidence.

## Before target checkout

Use the [final demo bench run card](BENCH_RUN_CARD.md) for the sequence, stop conditions and evidence to save.
Use the separate [one-time provisioner](PROVISIONING.md) to install a new key and initial boot counter once the allocation is reviewed.

- Complete the [H‑017 buffered fixed-resistor run](../docs/H017_BENCH.md) and review the measurements before freezing the continuity guard and fit settings. The demo currently uses the earlier 4,720 Ω series measurement and nominal 3.3 V.
- Review and back up board Data Flash before provisioning. This build expects an already-provisioned key and a committed boot counter. The key slots are `0x08000E00` and `0x08000E40`. The boot slots are `0x08000E80` and `0x08000EC0`. The legacy 58-slot fault logger claimed these addresses. Check the board contents and agree on the slot migration before any writes there. The demo links out the legacy persistent log and recovery-journal writers.
- For the first signed bring-up the default build reports `unenrolled`. LED1 stays asserted under the capture alarm policy. Once real enrollment is ready, `-EnrollmentHeader` accepts a local header defining `static const ts_enrollment demo_enrollment` with the approved parameters. Confirm a clean LED1-off baseline, then a controlled dropout and recovery before filming.

For checkout, the debugger supplies a nonzero `g_demo_challenge` and sets `g_demo_trigger` to `1` after the binary receiver is ready. `g_demo_last_status` is `INT32_MIN` while idle, `INT32_MIN + 1` while running and `0` on a complete send. Positive values are gateway status codes. Negative completion codes report UART open, transmit or close failures. Check `g_demo_startup_status` and `g_demo_store_status` if signing is unavailable. Request detector clear using Secure `g_demo_local_clear` during a clean active probe. SCI0 is transmit-only in this build.
