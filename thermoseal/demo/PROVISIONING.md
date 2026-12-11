# One-time ThermoSeal provisioning

Use this procedure once the [buffered H‑017 checks](BENCH_RUN_CARD.md) pass and F approves the board's Data Flash allocation. It installs a new device identity and its initial boot counter. The provisioning image and host tool have passed offline tests. Physical programming, physical blank checks and board readback still need the bench run.

The Secure provisioning image checks all four signer blocks with `R_FLASH_HP_BlankCheck`. It writes the initial boot record to `0x08000E80`, then activates the key in `0x08000E00`. Each 64-byte record uses a 60-byte write and readback before the final four-byte commit. The two B slots at `0x08000E40` and `0x08000EC0` stay blank. The image has no erase function, Non-Secure interface or generic write command. The host performs a fresh uncached readback of both records, every other Data Flash byte and both option words.

## Prepare

1. Complete the approved passive H‑017 preflight and archive the rollback Code Flash images. With the board running, save a fresh 4 KiB Data Flash snapshot and the two option words. Set `$benchPython` and `$jlinkDll` to the 32-bit Python and J-Link DLL from the board debugging instructions. Set `$snapshot` to a new directory inside a protected parent. The backup may contain sensitive records. Review the existing fault records and recovery journal. If the signer blocks contain data or any fault evidence depends on retained state, stop for F's review. The earlier logger used these blocks as fault slots.

   ```powershell
   & $benchPython -B .\thermoseal\demo\provision_board.py backup --dll $jlinkDll --output $snapshot
   $backup = Join-Path $snapshot 'data-flash.bin'
   $ofs0Backup = Join-Path $snapshot 'ofs0.bin'
   $ofs1Backup = Join-Path $snapshot 'ofs1-sec.bin'
   ```
2. Assign a new nonzero device ID and a key version. Confirm the verifier uses that identity and that any previous freshness state is preserved for other identities. Prepare a dedicated raw 32-byte key in a protected location outside the repository. The provisioning image rejects the public fixture key and an all-zero key. Keep the key with the operator and the verifier, outside logs and screenshots. No key is embedded in the image.
3. Check the backup with the host tool. This checks the saved bytes. The Secure image repeats the check using physical blank-check commands before any writes.

   ```powershell
   python .\thermoseal\demo\provision_board.py check-backup $backup
   ```

## Write and check

1. Build the temporary Secure image in a fresh directory, or use the recorded, reviewed build with its companion manifest.

   ```powershell
   .\thermoseal\demo\Build-IsolatedDemo.ps1 -ProvisionOnly -OutputDirectory $build
   ```

2. With the fixture disconnected, load only `thermoseal_demo_provision_code_only.bin` at `0x00000000`, 32,768 bytes, with the approved code-only J-Link method. Verify its SHA‑256 against `provision-manifest.json`. Use the already validated H‑017 partition, retain the current Non-Secure Code Flash, and verify Data Flash and option words against the preflight. Reset and run the Secure image. Close the previous debug session so the host can attach. The provisioner waits for a request in Secure SRAM.
3. In Windows PowerShell, set the variables to the reviewed build directory, Data Flash backup, two option-word binary files, private key path and approved device ID. Set `$benchPython` and `$jlinkDll` to the 32-bit Python and J-Link DLL from the board debugging instructions. The option backups are the raw four bytes from `0x0100A100` and `0x0100A200`, respectively. For a new identity the command below starts with boot ID 1 and key version 1.

   ```powershell
   & $benchPython -B .\thermoseal\demo\provision_board.py apply --build $build --backup $backup --ofs0 $ofs0Backup --ofs1-sec $ofs1Backup --key-file $keyFile --dll $jlinkDll --device $device
   ```

4. Require the final `PASS` confirming both committed A records, unchanged Data Flash outside those records and matching option words. Save that sanitized verdict. A timeout, short read, rejected request or readback failure is a stop condition. Preserve board state for a passive readback and review before resetting or retrying. A final commit can have persisted even when the response failed, so a failure message alone cannot authorize a retry or erase.
5. Restore the matched normal demo pair using code-only programming and fresh readback. Boot and require both `g_demo_startup_status` and `g_demo_store_status` to be zero. The demo reserves its next boot ID before signing. With initial ID 1 and one normal startup the first signed frame should carry boot ID 2. Additional boots can advance it further. Keep the durable verifier database and continue at [UART capture and replay](BENCH_RUN_CARD.md#4-capture-verify-and-replay-one-uart-record).

## Repeat the offline tests

With MinGW GCC and Python 3 on `PATH`, use a separate, empty test directory `$check`. Set `$build` to the compiled provisioning image directory. This generates a disposable test key and simulates writes against a Data Flash image populated with mock log and journal bytes.

```powershell
New-Item -ItemType Directory -Path $check
$store = 'C:\workspace\issue8-opta-val-20261210-1040\src'
gcc -std=c11 -Wall -Wextra -Werror -O2 -Ithermoseal/demo "-I$store" thermoseal/demo/tests/provision_host.c thermoseal/demo/provision.c "$store/sensor_ab_store.c" -o "$check/provision_host.exe"
if ($LASTEXITCODE) { throw 'Native build failed.' }
python -c "from pathlib import Path; import os, sys; Path(sys.argv[1]).write_bytes(os.urandom(32))" "$check/test-only.key"
if ($LASTEXITCODE) { throw 'Test key generation failed.' }
& "$check/provision_host.exe" "$check/test-only.key" "$check/mock-before.bin" "$check/mock-after.bin"
if ($LASTEXITCODE) { throw 'Mock Flash check failed.' }
python -B .\thermoseal\demo\tests\check_provision.py $build $check -v
if ($LASTEXITCODE) { throw 'Host tool check failed.' }
```

Keep test keys and mock Flash files in that test directory. Take only the Secure provisioning binary, manifest, matching ELF/map and sanitized results to the bench. After provisioning, keep the reserved identity blocks outside any legacy logger's write area.
