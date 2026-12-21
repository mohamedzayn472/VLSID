# H021 Rev 2 · Engineering guide

[Project overview](../README.md) · [Report](ThermoSeal-433.pdf) · [Measured results](../docs/README.md) · [Offline demonstration](#try-the-receiver-offline) · [Build](#rebuild-without-programming)

![H021 Secure acquisition and Non-Secure radio application](architecture.png)

## Source map

| Design question | Implementation |
| --- | --- |
| What enters the Secure domain? | [Gateway, capture and boot identity](firmware_s/src/demo_secure.c) · [Acquisition timing](firmware_s/src/demo_headers/demo_logic.h) |
| What bytes are authenticated? | [TSA2 and TSF2 layout](firmware_s/src/demo_headers/h021_wire.h) · [HMAC implementation](firmware_s/src/secure_hmac_sha256.c) |
| How does a measurement trigger a tone? | [NTC conversion and thresholds](firmware_ns/src/h020_local_eval.h) · [Buzzer and transmit order](firmware_ns/src/demo_headers/demo_ns.inc) |
| How does the receiver reject old records? | [Frame verification and replay state](host/h021_authenticated_receiver.py) · [Tests](tests/) |
| How are releases recovered? | [Transition profiles and fixtures](profiles/) · [Rev 2.1 guide](profiles/docs/H021_Transition_Profiles_Rev2_1_Guide.md) |

This is the source release for the 20 December 2026 demonstration. It combines H021 Rev 2 firmware sources, the Rev 1.1 receiver used by the team, Rev 2.1 transition profiles and a public dashboard adaptation. Original installation images and the Ubuntu live wrapper stay with the team. The public dashboard integrates the existing R22 WebGL assembly, keeps the last accepted reading separate from the latest packet checks and uses a 12 s stale indicator. The CAD view is illustrative. It provides no physical position or TrustZone runtime evidence.

## Circuit and demonstration

The table describes breadboard trials. See the [soldered prototype tests](../docs/zero-pcb.md) for the audible open-input result and firmware review.

![Passive circuit](divider.png)

Connect A0 to P000 and A1 to P001. Use a common ground, 100 nF from each ADC node to ground and 10 µF across the supply. Leave the MCP6002 and P014 DAC jumper disconnected. Plug DA16600 into PMOD1 and HS4001 into PMOD2. DIP 3 gates D3/P408 through 470 Ω to the buzzer. See report pages 6–9 for the BOM and pin assignments.

| Switches on | Demonstration | Expected observation |
| --- | --- | --- |
| 1, 3 | N03 at rest | Probe close to room temperature |
| 1, 3 | Warm N03 gently, then release | Two short tones at 3 °C difference, normal as it cools |
| 3 | Open probe | Silent TSF2 with ambient data and unavailable probe |
| 2, 3 | Fixed 4.7 kΩ | May look like room temperature |
| 2, 3, 4 | Parallel resistors | 2.35 kΩ nominal and a one-second alarm |

The [evaluator](firmware_ns/src/h020_local_eval.h) sums valid pairs from the last 16 of 96 samples. R = 4720 × sum(A1) / (sum(A0) − sum(A1)). It interpolates the NTC table and compares against ambient. A Secure alarm flag or absolute difference of at least 8 °C triggers alarm. A valid humidity reading of at least 75% triggers a warning when thermal checks are clear. Without valid ambient data it uses 25 °C for classification. The optional warming screen looks for a 3% resistance drop within three readings. It cannot establish physical identity.

## Evidence and limits

[Selected observations](evidence.csv) transcribe the 20 December hardware handoff, sections 23–27. Empty cells mean unavailable or unreported. Differences use displayed temperatures. The parallel pair is an electrical simulation. The summaries below come from the team, without exporting private packet logs.

| Accepted session | Normal | Warning | Alarm | Fault | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 0 | 0 | 0 | 233 | 233 |
| 2 | 64 | 2 | 0 | 0 | 66 |
| 3 | 0 | 0 | 18 | 0 | 18 |
| 4 | 35 | 0 | 0 | 0 | 35 |
| Total | 99 | 2 | 18 | 233 | 352 |

![Counts and intervals](results.png)

Normal updates took 2.746–2.747 s versus roughly 50 s for H020. Sampling at 20 ms gives 1.92 s per complete window. The 0.5 s cooldown, processing and transport add to that. Faults arrived about every 0.750 s and alarms every 3.746 s.

[Secure capture](firmware_s/src/demo_secure.c) authenticates the [48-byte header](firmware_s/src/demo_headers/h021_wire.h) and any sample payload. TSA2 carries 576 sample bytes and a 32-byte tag. TSF2 omits samples. Both use a two-byte length followed by hex transport framing and a newline. HMAC does not encrypt data. Non-Secure code supplies HS4001 values, evaluates local alerts and controls transmission. The receiver records the device ID but relies on the shared key for authentication. No independent runtime attestation was performed.

A later power cycle reused session 1's retired identifier. All 18 subsequent frames were rejected separately from the 352 accepted frames. The Secure boot routine reads a .noinit counter, SysTick and ADC registers before normal acquisition. Repeated inputs after loss of power are plausible. Confirm by comparing cold and warm starts with protected diagnostics. Evaluate a power-loss-safe persistent counter in a separate version. Preserve the replay checks.

For a silent restart, distinguish Wi-Fi association from TCP startup. [net_core.c](firmware_ns/src/net_core.c) checks AT, WFSTAT, socket open and endpoint confirmation. Rev 2 handles an ERROR during socket cleanup. [r2_review.c](firmware_ns/src/r2_review.c) resets the UART session after failure, but the connection path expects prior association. Record the last successful step and time to first accepted frame with both immediate and delayed hotspot availability. Automatic recovery, calibrated accuracy and perfboard fit remain open.

## Try the receiver offline

Run from the repository root with Python 3.11 or newer. No third-party Python packages or board are needed.

```sh
python3 -B H021/tools/h021_demo_harness.py --verify-only
python3 -B -m unittest discover -s H021/tests
python3 -B -m unittest discover -s H021/profiles/tests
python3 -B H021/tools/preview.py
```

Open [the local preview](http://127.0.0.1:8091/). Each synthetic measurement arrives twice. The second copy passes HMAC and fails freshness. Watch the accepted sequence advance once per pair while the replay counter rises. Stop with Ctrl+C. This process generates an ephemeral key, never listens for board packets and leaves the real replay file untouched.

![Synthetic preview with the R22 enclosure](preview.png)

The nine harness cases cover genuine data, duplicate, modification, two wrong-key cases, session change, recovery, authenticated faults and receiver restart. The two unittest suites run seven receiver and Rev 2 checks plus six profile checks. Test coverage overlaps. The [controlled receiver trials](../docs/final-results.md) separately used copies of genuine hardware records.

## Rebuild without programming

The Rev 2 source archive omitted the generated project tree and response files referenced by its builder. The public package restores FSP 6.6.0, CMSIS, linker inputs and compile recipes from the team's H019 compact source, adds the Secure HMAC object listed in the Rev 2 map and retains the Rev 2 application and linker scripts. Legacy filenames such as h020_local_eval.h remain in use. Build only the listed objects. See [the builder](build_h021.py) and [link recipes](recipes/).

Use Arm GNU Toolchain 13.2.Rel1 with arm-none-eabi-gcc, objdump and size on PATH. The verified build environment was Windows with GCC 13.2.1. In PowerShell from the repository root, create a new private directory outside Git for each test.

```powershell
arm-none-eabi-gcc -dumpfullversion
$private = New-Item -ItemType Directory -Path (Join-Path $HOME ("h021-" + [guid]::NewGuid()))
python -c "import secrets,sys,pathlib; pathlib.Path(sys.argv[1]).write_text(secrets.token_hex(32))" "$private/test.key"
python H021/build_h021.py --key-file "$private/test.key" --out-dir "$private/images"
```

A local key contains 64 hexadecimal characters. The builder generates its header in a temporary copy, links Secure first and supplies the gateway import to Non-Secure. The exported binaries contain key material. Keep them private. The [placeholder](firmware_s/src/h021_key_table.h.example) documents the format only.

| Image | Installed text / data / BSS (bytes) | Local test-key build |
| --- | --- | --- |
| Secure | 14612 / 4 / 6800 | 14612 / 4 / 6800 |
| Non-Secure | 8142 / 12 / 5496 | 8150 / 12 / 5496 |

The installed Non-Secure region ended at 0x9FDC, leaving 36 bytes below 0xA000. The eight-byte text difference in the rebuilt application remains unexplained. Do not substitute a rebuild for the pinned images. The original two-phase readback passed. [Profile documentation](profiles/docs/H021_Transition_Profiles_Rev2_1_Guide.md) covers the original upgrade, rollback and interrupted-install cases. Live use depends on private artifacts and board-specific checks. The tests use fixtures.

## Receive from an already provisioned board

Use a dedicated Ubuntu hotspot with the DA16600 already associated. The [firmware endpoint](firmware_ns/src/h020_net_config.h) expects 10.42.0.1 on TCP 5000. Use the matching board key and the existing replay history for this board. On first commissioning only, a missing state file starts empty. Never delete history to clear a rejection. Keep the directory outside the clone and restrict it to the operator.

```sh
umask 077
# Set H021_PRIVATE to the existing private directory for this board.
: "${H021_PRIVATE:?Set the board state directory}"
python3 -B H021/host/h021_authenticated_receiver.py \
  --key-file "$H021_PRIVATE/board.key" --tcp-host 10.42.0.1 --tcp-port 5000 \
  --state-file "$H021_PRIVATE/h021_replay_state.json" \
  --log-file "$H021_PRIVATE/h021_telemetry_log.jsonl" \
  --http-host 127.0.0.1 --http-port 8090
```

Open [the board dashboard](http://127.0.0.1:8090/) and power the board from the power bank. Use one receiver per key and replay file. The JSON snapshot is at /api/status. The browser never needs a key. The team's Ubuntu wrapper used port 8091 for its own view. This release serves the integrated live view on 8090 and reserves 8091 for synthetic rehearsal.
