# Board integration handoff

The C files in `firmware/` are portable application code. The native build in `host/` exercises them with fixtures. A generated RA6E2 project, TrustZone partitions, hardware acquisition, target cryptographic provider and a linked board image still require integration. The team confirmed its BGK-RA6E2 from the QuickConnect Beginner’s Kit V2.0 (QC-BEKITPOC2Z). The NTC order code is pending.

## Build-only work for the BGK-RA6E2

**Current status.** The Windows host preflight passes with MSYS2 GCC 16.2.0 and Python 3.12.14. The local target build is pending the Renesas configurator, FSP and Arm cross-compiler. Use a college lab PC with the toolchain already installed or set up one team build machine. The board can stay disconnected for compile and link.

1. Start with the Windows bundle `setup_fsp_v6_1_0_e2s_v2025-07.exe`. It provides e² studio and FSP 6.1.0. Make sure an Arm GNU toolchain is selected in e² studio and record the version the build actually invokes. Renesas’ FSP release lists Arm GNU 13.2. The vendor BGK example declares `13.3.1.arm-13-24`. If reproducing that example, use its declared compiler when available. For a new project use a release-supported toolchain and pin it after the build passes. Check that the board wizard resolves `board.bgk_ra6e2` and MCU `R7FA6E2BB3CFM` (64-pin LQFP). Use the matching Renesas board support package if the profile is absent. Build the vendor BGK Blinky example before integrating ThermoSeal. [FSP 6.1.0 Windows bundle and tool list](https://github.com/renesas/fsp/releases/tag/v6.1.0) [Renesas BGK configuration](https://github.com/Renesas-Software-and-Digitalization/qcs_lab/blob/main/UniversityProgram/bgk_ra6e2_baremetal_customizeBlinkyApp/REQ2_Toggle_LED_With_button/bgk_ra6e2_baremetal/configuration.xml)
2. Generate a matched bare-metal TrustZone Secure project and Non-secure project. Build Secure first and reference its generated interface/import library when linking Non-secure. Include only `firmware/window.c`, `firmware/capture.c`, `firmware/hmac_sha256.c` and `firmware/gateway.c` in the Secure application. Link the compiler's math library (`-lm`) if needed. Keep `host/` out of both images. Review code/data flash placement, stack use (`ts_analyze` allocates two 128-double arrays = `2,048` B on stack, plus `ts_window` ~`552` B in `ts_probe` — budget at least `4 KB` Secure main stack inside the `40 KB` SRAM), veneers, map sizes and Secure RAM against the actual partition.
3. Implement the five Secure platform callbacks in `capture.h`. The boot reservation succeeds only after a monotonic counter is durably committed. The random challenge uses hardware entropy. Acquire into Secure-owned buffers on bounded timing with measured settling. For the calibrated drive series, translate the per-window random challenge into safe excitation choices and record the applied drive alongside each ADC sample. Bind HMAC to the per-device Secure-only key using a vetted library. Alarm owns its GPIO and defaults active on errors.
4. The Secure scheduler owns the settings, enrollment, workspace, output pointer and timing. Call `ts_start` once on boot and serialize `ts_probe` calls. Only a completed frame of the returned nonzero length may leave Secure storage. Implement an NSC service that copies the last sealed record to a checked Non-secure output range. Review CMSE validation, bounds, pin configuration, event routing, interrupts and DMA/DTC access. The Non-secure application handles UART transmission only. A failed capture exposes a diagnostic and alarm and releases zero bytes. A sample-level open circuit can produce an authenticated invalid window.
5. Pin an independent verifier to a provisioned device ID/key. Keep keys outside the project and diagnostic output. Arrange board provisioning and durable boot recovery with the mentor. Build both generated projects without opening a debug session. Save the FSP and compiler versions, board ID, project configuration, clean build log, both Arm ELF files and both linker maps. Record the minimal paired-project build separately if the ThermoSeal adapters are still incomplete. During the bench phase, test target HMAC with RFC 4231 before comparing a public fixture frame. Target timing, memory headroom at run time and isolation remain bench checks. [Renesas TrustZone development guide](https://renesas.github.io/fsp/_s_t_a_r_t__d_e_v.html#secure-connection-to-non-secure-project)

## Parts to gather while software progresses

Use `templates/components.csv`. First collect the data cable, divider resistor sized to the actual bead, breadboard, short leads and socket. Borrow a DMM, two-channel scope and reference thermometer for the pilot. Record quantity and lot evidence before claiming eight devices or two lots. Reserve the temperature enclosure and resistor box for later runs. One matched fixed resistor is enough for the first control. Check an external UART adapter is necessary before sourcing one.

## First bench card for later

| Order | Check | Evidence to save |
| --- | --- | --- |
| 1 | Identify the board, connector orientation, ground, reference and occupied PMODs. Verify the correct BSP boots and UART emits a known record. | Board revision photo, map, BSP/build ID and UART capture. |
| 2 | Check a passive fixed-resistor divider. Measure unloaded/loaded drive, midpoint, settling, noise and ADC reference. Verify worst-case source loading against the datasheet, including probe capacitance. | Schematic revision, scope traces on both nodes, DMM values, instrument ranges and a run ID. |
| 3 | Repeat thermistor heating/cooling, allow recovery, then reseat. Record ambient, drive, timing, actual NTC data and residuals. Compare with the control. | At least five pilot cycles as proposed in the plan, repeated after reseating. Decide whether signal, recovery and repeatability justify enrolling sensors. |

The BGK manual shows Arduino A0/AN000 and UART TX on D1/P411 (figure 2), and P014 on PMOD2 (figure 4). P014 supports DA0 on this MCU. At the first bench session, check connector orientation and fitted PMODs against the BGK figures and the kit schematic in `QuickConnect Beginner's Kit PCB Design Files/RA6E2_MCU_Board/`. The 10 kΩ divider and 3.3 V reference in the laptop fixture are modeling inputs. Determine real thresholds, settling and allowed drive from the actual part and the bench data. Keep the fast electrical injection check and the slow thermal fit as separate experiments. The fixture implements the slow fit. [Kit manual](https://www.renesas.com/en/document/mat/qc-bekitpoc2z-manual) · [RA6E2 electrical specifications](https://www.renesas.com/en/document/dst/ra6e2-group-datasheet)

## Schematic-verified BGK-RA6E2 pin, jumper, and clock map

Verified from `QuickConnect Beginner's Kit PCB Design Files/RA6E2_MCU_Board/QC Beginner Kit_SCH-20240416.pdf` and `QC Beginner Kit_BOM.csv` (v1.0):

| Signal / Function | MCU Pin (`U1` R7FA6E2BB3CFM) | Board Header / Net | Jumpers & BOM Notes |
| --- | --- | --- | --- |
| Excitation DAC (`DA0`) | `P014` (pin 53) | `PMOD2` pin 10 (`GPIO`), `J4` pin 12 | Direct route; keep `PMOD2` unoccupied or check pin 10 |
| Sense ADC (`AN000`) | `P000` (pin 64) | Arduino `J6` pin 1 (`ADC0`/`A0`), `J4` pin 1 | Direct route; secondary channels `P001..P003`/`P013` on `J6` pins 2–6 |
| Analog supply & ref | `AVCC0` (56), `VREFH0` (59), `AVSS0` (57), `VREFL0` (58) | `3.3V` (`U2` `ISL80102IRAJZ`, `R7=2.61K`, `R8=464R` -> `3.3125 V` nom.) & `GND` | Trace-cut `E11`/`E16`/`E13`/`E14` default **CLOSED**; `E18` (`ARDUINO_AREF`), `E42`, `E43` default **OPEN** |
| Secure Alarm LED (`LED1`) | `P104` (pin 44) | Green `LED1`, `J4` pin 21 | Trace-cut `E8` default **CLOSED**, `R12=10K` series, active-HIGH; not shared with Arduino/PMOD |
| Spare User LED (`LED2`) | `P112` (pin 37) | Green `LED2`, `J4` pin 28 | Trace-cut `E7` default **CLOSED**, `R14=10K` series, active-HIGH; not shared with Arduino/PMOD |
| Host UART (`SCI0`) | `P411` (`TXD0`, 12), `P410` (`RXD0`, 13) | J-Link OB `U3` (`R7FA4M2AD3CFL` pins 23/22), Arduino `J5` pins 2/1 (`D1`/`D0`), `PMOD2` pins 2/3 | `U3` provides USB Virtual COM over `J8` Micro-USB B; `E46`/`E47` default **CLOSED** bridge `P411`/`P410` to `PMOD2` pins 2/3 |
| Clocks (`Y1`, `Y2`) | `P213`/`P212` (9/10), `XCIN`/`XCOUT` (6/7) | `Y1` 24 MHz (DNF), `Y2` 32.768 kHz (fitted) | `Y1` is **DNF** in BOM: configure FSP to use internal **HOCO** (do not enable external main XTAL) |

## Local toolchain audit & missing prerequisites (this PC)

| Prerequisite | Audit Result (`2026-11-30`) | Owner | Exact Next Action / Command |
| --- | --- | --- | --- |
| Native C11 & Python host tools | **Installed** (`MSYS2 GCC 16.2.0`, `Python 3.12.14`) | Complete | `.\thermoseal\check.ps1` |
| Renesas `e² studio` + FSP `6.1.0` | **Missing** (`C:\Renesas`, `rasc`, `e2studio` absent) | `F` (pending assignment) | Install `setup_fsp_v6_1_0_e2s_v2025-07.exe` on build PC; generate TrustZone Secure + Non-secure bare-metal pair for `board.bgk_ra6e2` / `R7FA6E2BB3CFM` |
| Arm GNU Toolchain (`arm-none-eabi-gcc`) | **Missing** (`arm-none-eabi-gcc` absent on PATH) | `F` (pending assignment) | Select FSP-pinned `13.3.1.arm-13-24` (or release-supported Arm GNU 13.2) in `e² studio`, build Secure first then Non-secure, archive `.elf`, `.map`, and build logs |
| SEGGER J-Link Software Pack | **Missing** (no local J-Link folder found) | `F` / `H` (pending assignment) | Install J-Link Software (`JFlashLite.exe`, J-Link Configurator) before bench Session 1 |
