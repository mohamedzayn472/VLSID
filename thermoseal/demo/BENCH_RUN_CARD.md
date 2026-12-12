# Final ThermoSeal demo bench run card

Use this card after the buffered H‑017 evidence arrives. F owns the firmware, debugger and provisioning steps. H owns the fixture and measurements. V owns the verifier and enrollment records. Use a fresh timestamped directory under `C:\workspace` and record the operator, board revision and ID, fixture revision, bead ID and lot, ambient conditions and instrument settings. Use the same physical bead and final build for the held-out baseline and filmed dropout.

## 1. Accept the buffered H‑017 result

- [ ] Match the run ID, fixture and H‑017 build hashes across the raw UART log, CSV, metadata, checkout log, bench readings and `analysis/summary.json`. Confirm both receiver and board readback passed.
- [ ] Require 1,500 valid pairs at 50 pairs/s nominal, zero missing, duplicate, invalid or out-of-order pairs, and the DAC changes at 0, 500 and 1000. Check 45–55 Hz effective rate and 18–22 ms adjacent intervals.
- [ ] Confirm the 500 ms settling exclusion, at least 50 usable pairs per plateau, ≥0.2 V excitation span, ≤1% pooled and per-plateau mean resistance error, and ≤0.5% plateau spread and within-plateau standard deviation. Require `fixed_resistor.combined_control_status = pass`.
- [ ] Confirm MCP6002 A output feeds the divider top and AN000. The raw midpoint feeds B input, and B output alone feeds AN001. Record both buffer outputs at each DAC level, measured series and control resistance, and actual ADC reference. Use the board-specific connector mapping.

Stop here if the package is incomplete or a check fails. Use the [H‑017 bench sheet](../docs/h017-first-fixed-resistor-capture/BENCH_SHEET.md) to resolve the failed or missing item. F records whether the measured values support the demo's 4,720 Ω, 3.3 V and 16-code continuity guard. If calibration changes, rebuild and record both new hashes before collecting NTC enrollment windows.

## 2. Check the board and load the matched pair

Start with a passive uncached J-Link preflight using the established bench setup. Record the installed H‑017 pair, option words and TrustZone monitor reads. Archive the current Code Flash windows and a restricted 4 KiB Data Flash snapshot. Review the occupied fault records and recovery journal and confirm no pending fault depends on retained state. Before loading the demo, check the four signer blocks at `0x08000E00–0x08000EFF`. Stop for F's review if any contain data, since programming tools may reset and run the new image. Preserve the verified H‑017 package for rollback. Stop on a short read, unexpected halt, unexpected image or partition.

The December 12 standalone code-only pair is in `C:/workspace/neon-e2studio-thermoseal-20261211/review-20261212-122829/pair`. Compare sizes and SHA-256 before programming. The managed Smart Configurator projects have their own link order and debugger addresses. Use the symbols from the selected pair.

- Secure at `0x00000000`, 32,768 bytes, `thermoseal_demo_s_code_only.bin`, `E179BDC75A97E5FA46C62A19423F99195A38FF415CCEEABC5BDFF89AE335DE94`.
- Non-Secure at `0x00008000`, 2,908 bytes, `thermoseal_demo_ns.bin`, `5EC22D6C8C082B3385648CA353993DC8FE0D9B57DCCEBCBFC6A466D1073A7CB9`.

- [ ] With the fixture disconnected, load code only using the verified J-Link programming method configured for these two images. Use the matching symbol files for every address. Follow the existing bench instructions for uncached readback and probe close.
- [ ] Compare both images byte-for-byte in a fresh passive session and verify the option words and protected Data Flash. The passing H‑017 checkout had Non-Secure code from `0x00008000`, NSC from `0x00007C00`, and Non-Secure SRAM from `0x20002000`. The 4 KiB Data Flash region is Secure.
- [ ] Boot the pair and check `g_demo_gateway_version = 0x00010000`. Blank signer storage should give `g_demo_startup_status = 1`, `g_demo_store_status = -3` and LED1 on. If storage already holds records, have F review them before proceeding. The demo may reserve a boot counter on startup when given valid key and boot slots. Record `g_demo_reset_prepare_status` and the saved reset evidence on cold, software and external resets as described in the [IDE build notes](E2STUDIO.md#bench-checks-still-due).

## 3. Provision the signer once

**Stop before writing Data Flash until F has reviewed the slot map and approved the [one-time provisioning tool and procedure](PROVISIONING.md).** The normal demo advances an existing boot counter. The separate provisioner installs a new identity while preserving the fault records and recovery journal. The earlier 58-slot logger claimed the four blocks below. Require physical blank checks for a new installation and handle any existing data through the agreed migration. Preserve all other blocks, including the recovery journal at `0x08000F00–0x08000FFF`.

- [ ] Assign a unique nonzero device ID, positive key version and initial provisioning generation. Use a dedicated 32-byte key from the approved provisioning path. Give the matching key to the verifier through the team's protected channel. Keep keys, dumps containing keys and the raw verifier key file out of the repo, logs and bench evidence package.
- [ ] For a new identity, provision a version-1 key record in A (`0x08000E00`) and a version-1 initial committed boot record in A (`0x08000E80`). Leave the respective B slots (`0x08000E40`, `0x08000EC0`) blank. Use the archived `sensor_ab_store.h` and `sensor_store_crc32()` as the layout and CRC source. The approved writer must validate the payload and CRC before committing each 64-byte record. Verify bytes 0–59 before the final four-byte commit, then validate the committed record. Record the initial positive boot ID and generation. Keep any existing identity's boot history and verifier high-water mark.
- [ ] Cold boot and require `g_demo_startup_status = 0`, `g_demo_store_status = 0`. Verify the selected boot record advanced from the initial value and that the other protected regions still match. If boot reservation fails, retain the diagnostics and stop. Avoid automatic erase, rollback to the old logger, or counter reset after provisioning. Coordinate rollback with F so the logger cannot claim credential blocks.

## 4. Capture, verify and replay one UART record

Reconnect the verified fixture with power off. Replace only the control resistor with the labeled NTC and confirm the two buffered ADC connections. Allow the bead to return to the documented starting condition before each trial.

Use two consoles and the debugger. From the repo root, set the real COM port and a unique output path for each run. This receiver uses Windows PowerShell and saves the bytes before checking the packet shape.

```powershell
$portName = 'COM3'                   # Set the J-Link VCOM port
$uart = 'C:\workspace\demo-bench\probe-001.uart.bin'  # Existing parent; new file
$frame = $uart -replace '\.uart\.bin$', '.tsw1'
if ($frame -eq $uart) { throw 'Use a .uart.bin capture filename.' }
if ((Test-Path -LiteralPath $uart) -or (Test-Path -LiteralPath $frame)) {
    throw 'Use new capture paths.'
}
$port = [System.IO.Ports.SerialPort]::new($portName, 115200, 'None', 8, 'One')
$packet = [byte[]]::new(458)
$count = 0
try {
    $port.Open()
    $port.DiscardInBuffer()
    $timer = [Diagnostics.Stopwatch]::StartNew()
    Write-Host 'Receiver ready. Trigger one probe now.'
    while ($count -lt $packet.Length) {
        $remaining = 75000 - $timer.ElapsedMilliseconds
        if ($remaining -le 0) { throw 'UART capture timed out.' }
        $port.ReadTimeout = [int]$remaining
        $count += $port.Read($packet, $count, $packet.Length - $count)
    }
} finally {
    $port.Dispose()
    if ($count -gt 0) { [IO.File]::WriteAllBytes($uart, [byte[]]$packet[0..($count - 1)]) }
}
if ($count -ne 458 -or $packet[0] -ne 0xC8 -or $packet[1] -ne 0x01 -or
    [Text.Encoding]::ASCII.GetString($packet, 2, 4) -ne 'TSW1') {
    throw 'Unexpected demo packet shape. Preserve the UART file.'
}
[IO.File]::WriteAllBytes($frame, [byte[]]$packet[2..457])
```

1. When the receiver says ready, write a new nonzero 32-bit `g_demo_challenge`, then set `g_demo_trigger = 1` once. Use the symbols from the loaded pair. Bring-up addresses for this exact pair are `0x2000270C` (challenge), `0x20002708` (trigger), and `0x20002700` (status). Let the core run for the full probe (~48 s). Avoid halting it during sampling. Require terminal `g_demo_last_status = 0` and exactly 458 UART bytes. If possible, inspect `g_h017.meta` after the run for 2,400 scheduled and emitted pairs and zero incomplete scans, overruns and DAC write failures.
2. In the other console, verify the saved 456-byte **body**. Here `$frame` is the saved `.tsw1` path, `$db` is the protected persistent freshness database path for this deployment, `$device` is the provisioned integer device ID and `$keyFile` is the protected 32-byte key path. Set `$challenge` to the value entered in the debugger for this probe. Use the original challenge when replaying a saved frame. Run this exact command a second time using the same file and database.

   ```powershell
   python .\thermoseal\host\verifier.py $frame --database $db --device $device --key-file $keyFile --expected-challenge $challenge
   ```

3. Require exit `0` on the first call with the recorded challenge, device ID, boot ID, sequence, 96 samples and `interval_us = 500000`. Require exit `1` and `Rejected: stale boot or sequence` on the identical second call. Save both outputs and the frame SHA‑256. The first valid fit from the unenrolled build reports `probe, unenrolled`. Treat `poor_fit` and `dropout` as unusable for enrollment even when the signature passes.
4. Power-cycle between probes and capture with a new challenge. Require a higher boot ID and a newly accepted frame using the same database. Recheck rejection of the original pre-cycle frame. Preserve both captures, the boot comparison and the verifier outputs for the replay evidence.

## 5. Enroll the demo bead and verify a held-out window

- [ ] Use genuine, freshly accepted NTC windows with a valid fit and no dropout. Plan five accepted enrollment windows with distinct challenges and documented equilibrium before each run. Save all attempts and their verdicts. Reserve a new acquisition session for held-out checks. The [study plan](../docs/SUBMISSION_COVERAGE.md) has separate denominators for broader identity claims.
- [ ] V and F freeze the profile from the enrollment set. Use the means for `center` and sample standard deviations with positive, agreed floors for `spread`. The order is baseline (Ω), gain (Ω/mW), tau (s). Divide the three signed milli-unit feature fields by 1,000. Record the selected distance limit, CUSUM allowance and alarm limit before opening the held-out results.
- [ ] Place `static const ts_enrollment demo_enrollment` in a local header with `.center`, `.spread`, `.distance_limit`, `.allowance` and `.alarm_limit`. Build with `Build-IsolatedDemo.ps1 -OutputDirectory <new-path> -EnrollmentHeader <local-header>`. Record profile provenance and the new pair hashes. Repeat code-only program/readback, preserve the deployed identity and freshness database, and use the new pair's symbols.
- [ ] In a new session with the same bead, collect a held-out clean window. Require verifier acceptance, `probe` with the alarm-causing flags clear, and physical LED1 off after completion. If the fit or identity fails, save the failure and review the profile or fixture before recording a new held-out session.

## 6. Show LED1 asserting and recovering

1. Confirm LED1 off after the clean held-out window. If using a switch, install it with power off in series with the NTC lower leg. Check the fixture again. Keep the MCU inputs and grounds connected during the fault test.
2. Arm a new capture and, during the active probe, open the NTC lower leg for roughly 1–2 seconds, for example around 10 seconds into the run. This gives the 20 ms guard time to observe the open and spans at least one retained 500 ms sample. Record the physical switch and LED1 together. Require LED1 to turn on during the open. Reconnect and let the probe finish. Log the signed fault frame and its flags if available. A sampled open may set `dropout`, while the 20 ms detector can latch independently. A failed acquisition reports an error and emits no complete frame.
3. Allow the bead to recover to the starting condition. Run a clean probe with no clear request and confirm that the detector latch still holds LED1 on after the otherwise clean signed window. If the frame has capture alarm flags, resolve those before treating the result as a latch check.
4. Start another clean probe. Once well into clean active sampling, write `1` to Secure `g_demo_local_clear` using the matching symbols. The request is evaluated during acquisition and needs three consecutive clean pairs in the current probe. Requests left over from idle or an earlier probe are discarded. Require LED1 off by the completion of the clean signed probe. A clear can release the detector latch while a capture alarm continues to hold LED1 on. Keep power and debugger run state uninterrupted from onset through recovery.

## Close out and film

- [ ] Save the H‑017 acceptance summary, measured fixture values, both build hashes and readbacks, sanitized provisioning verdict, enrollment profile and session split, raw UART records and frame hashes, first/replay/reboot verdicts, and the LED1 onset/reconnect/clear times and outcomes. Keep secrets and restricted Flash snapshots with F.
- [ ] Record the final take after an enrolled clean baseline, live UART acceptance, identical replay rejection and controlled LED1 test all pass. Keep the board LED and PC verdict visible and preserve the uncut evidence. Record any deviation against its actual run ID.
