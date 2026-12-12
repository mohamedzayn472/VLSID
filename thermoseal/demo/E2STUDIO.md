# Isolated e² studio demo project

The `thermoseal_demo_pair` project builds the Secure and Non-Secure images together. CDT calls GNU Make, which runs the pinned Arm GCC build and links Secure before Non-Secure. The project links to the demo and portable firmware sources in this checkout. The H‑017 and FSP input archives are read-only build dependencies on this machine.

## Generate and build

From this checkout, use a new project directory and a separate IDE workspace.

```powershell
$runRoot = 'C:/workspace/thermoseal-e2studio-rebuild'
$project = Join-Path $runRoot 'demo-project'
$ideWorkspace = Join-Path $runRoot 'demo-ide'
.\thermoseal\demo\New-IsolatedE2StudioProject.ps1 -ProjectDirectory $project
$e2 = Join-Path $env:LOCALAPPDATA 'Programs/Renesas/RA/e2studio_v2026-07_fsp_v6.6.0/eclipse/e2studioc.exe'
$import = [uri]::new([IO.Path]::GetFullPath($project))
& $e2 --launcher.suppressErrors -nosplash -consolelog -application org.eclipse.cdt.managedbuilder.core.headlessbuild -no-indexer -data $ideWorkspace -import $import.AbsoluteUri -cleanBuild thermoseal_demo_pair/Debug
```

For the GUI, choose the same isolated workspace, import `thermoseal_demo_pair` as an existing project, then use **Project → Build Project**. The project is a CDT Makefile project and uses preserved FSP build inputs. The managed Smart Configurator copy is in `C:/workspace/neon-e2studio-thermoseal-20261211/smart-migration`. Open `build-ide`, generate and clean-build Secure, then generate and clean-build Non-Secure. Run `python verify_pair.py` in the smart-migration directory to check both ELFs. The December 12 rebuild passed with 748 bytes between Secure runtime data and retained metadata. [Renesas headless build guide](https://www.renesas.com/en/document/apn/how-use-jenkins-automate-build-and-report)

Each build creates a timestamped directory and writes its path to `latest-build.txt` after success. That directory contains the matched binary pair, both ELFs, both maps and their symbol lists. The archived builds remain available for comparison.

## December 11 Makefile build before the alarm fix

- e² studio 2026-07 imported and built the project with zero build errors and warnings. Its installation logged an unrelated LLVM plug-in manifest diagnostic during startup.
- The IDE-built code binaries matched a separate command-line build byte for byte. Secure SHA-256 is `AED074634FA043E40A882B7FFC888E5A667E5B058A442F6731F44E94B3256E93`. Non-Secure SHA-256 is `5EC22D6C8C082B3385648CA353993DC8FE0D9B57DCCEBCBFC6A466D1073A7CB9`.
- The linked reset vector sets Secure MSP to `0x20001060`. The map shows a 4,096-byte main stack plus its 8-byte seal, with 752 bytes between the end of runtime SRAM and the retained recovery region.
- Native tests cover all SFSR cause bits, an SFARVALID-only status, reset preparation with saved evidence, skipped writes for unexpected flags, and a stuck reset flag. The full native demo, alarm and verifier checks also passed. The provisioner rebuild stayed byte-identical to the previously checked provisioning image.

## Bench checks still due

Finish the buffered H‑017 capture on its known board image. Use the [bench run card](BENCH_RUN_CARD.md) for the subsequent demo checkout. The audit candidate initializes LED1 high when pin configuration runs and reasserts it in the Secure fault handler. Measure the boot and Secure fault transitions on hardware. Check `g_demo_reset_prepare_status` under cold power-on, software reset and external reset. A value of `0` means preparation was skipped, `1` means the expected reset-status readback matched, and `2` means readback differed. Confirm saved reset evidence and retained binding before treating recovery behavior as qualified.

The existing 4 KiB allocation is a linker result. The board checkout still needs an acquisition/signing stack watermark. The legacy recovery launch files, full Smart Configurator migration, clock and TRNG attribution, and production recovery qualification are still tracked in the [audit follow-up](../docs/NEON_AUDIT_FOLLOWUP.md).
