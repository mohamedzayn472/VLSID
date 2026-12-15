# ThermoSeal Decision, Contribution & AI-Assistance Log

**15 December 2026.** See [the current checkpoint and task order](../../RESUME.md) before using the earlier material below. H017 Stage 3A is complete. H018 remains offline. Do not follow an older board sequence as current authorization. The team supplied the physical Stage 3A evidence and H018 audit report. Codex assisted with independent checks, offline package reproduction, 3D visualization, proposed mechanical changes, diagnostics and presentation planning. The firmware teammate owns the integration.

**12 December update.** Codex assisted with isolated Smart Configurator integration, receiver and alarm regression fixes, offline checks and the Rev04 print model. The board holds the H-017 diagnostic. H and F own the next buffered run. [Results and open checks](PROJECT_STATUS.md)

**11 December update.** Role F completed H.3 and then passed the H-017 board-only acquisition checkout. Role H owns the next [buffered control](H017_BENCH.md). [Current tracker](PROJECT_STATUS.md)

**3 December historical entry.** F holds the board. Remaining analog components are expected 7 December, following the 6 December software handoff. The roster below is current. The dated procurement and pilot decisions are historical. The [README tracker](../../README.md) and [December 3 review](project_review_2026-12-03.md) record the gates tracked at that date.

The 3 December documentation review used Codex to inventory artifacts, compare build hashes and rerun host tests. F and D own final sign-off on board evidence.

Maintain this log at the end of every lab or integration session (`ThermoSeal_Execution_Plan.md`).

---

## 1. Team Role & Contribution Register (`F / H / V / D`)

| Role | Scope | Assigned Member | Key Artifacts Owned |
| --- | --- | --- | --- |
| **F** | Firmware, FSP `6.6.0` (`e² studio 2026-07`, `GCC 13.2.1.arm-13-7`) S+NS TrustZone integration, TRNG/Data Flash provisioning, DAC/ADC/GPT/UART | Mohamed Zayn Ismail | `thermoseal/firmware/`, target FSP projects, `.elf`/`.map`/build logs |
| **H** | Analog hardware, parts procurement, socket/switch fixtures, lab instruments, fridge rig | Rohan Kishore P | `thermoseal/templates/components.csv`, circuit schematics, scope traces |
| **V** | PC verifier, serial capture, pilot ANOVA/spread analysis, `E1`/`E2` loops, identity/health tables | Shathish K | `thermoseal/host/`, `verification/`, `runs.csv`, `identity.csv`, figure scripts |
| **D** | Claims matrix, isolation test (`C1`/`B1`), chairs correspondence, video shoot, final report/upload | Aswin Annamalai M | `thermoseal/isolation/`, `thermoseal/docs/`, `claims.csv`, `implementation_report.md`, `README.md` |

---

## 2. Engineering Decision Log

| Date | Decision | Rationale / Evidence | Status | Owner |
| --- | --- | --- | --- | --- |
| `2026-11-30` | Gate CUSUM updates on `TS_ID_MISMATCH` in `firmware/window.c` | Prevents a swapped/impostor window from poisoning the enrolled sensor's drift accumulator while preserving genuine prior drift (`preflight.py` verified). | **Implemented** | `F` / `V` |
| `2026-11-30` | Keep `evidence/synthetic/reference-v1/` frozen untouched; save new runs separately | Preserves historical baseline (`0x55` on `different_unit.bin`) while `preflight-20261130` & `controls-v1` document post-gating behavior (`0x51`). | **Frozen** | `V` / `D` |
| `2026-11-30` | Configure FSP system clock for internal **HOCO** (do not enable external 24 MHz XTAL) | Verified `Y1` (24 MHz crystal) is marked **DNF** in `QC Beginner Kit_BOM.csv`; `Y2` (32.768 kHz) is fitted; LED Blinky confirmed working. | **Board-verified** | `F` |
| `2026-11-30` | Use `LED1` (`P104`) as Secure alarm GPIO & `SCI0` (`P411`/`P410`) via J-Link OB `U3` VCOM | Verified in `QC Beginner Kit_SCH-20240416.pdf` that `P104` is active-HIGH and unshared with Arduino/PMOD; `U3` bridges `P411`/`P410` over `J8`. | **Schematic-verified** | `F` / `D` |
| `2026-11-30` | Order conditional AFE (`MCP6002-E/P` + trim/protection) & low-$\delta$ NTCs (`MF52`/`MF58 4.7K`) today for `4–5 Dec` arrival | `NTCLE100E3` `10 kΩ` ($\delta=7\text{ mW/K}$) gives only `~1.3–2.2 LSB` direct self-heating; online lead time (`4–5 Dec`) overlaps `6 Dec` pilot gate. | **Active** | `H` |
| `2026-11-30` | Primary key provisioning via `SSD` Data Flash TRNG + one-time J-Link `savebin` (`0x08000000`); PC-programmed key as fallback | Literally satisfies proposal ("TRNG-generated `K`, never reaches Normal World"); Day-1 `SSD` read check decides between primary and fallback. | **Pending Day-1 check** | `F` |
| `2026-11-30` | Defer `E3` (reactive emulator) until after `10 Dec` minimum demo | Protects single-board schedule for higher-priority pilot (`6 Dec`), `E1`/`E2`, and 8-unit/fridge studies; report as deferred if unfinished. | **Active** | `D` / `H` |
| `2026-11-30` | Pin target toolchain to `e² studio 2026-07` + `FSP 6.6.0` + `GCC ARM Embedded 13.2.1.arm-13-7` | Matches the installed build environment and verified `BGK-RA6E2` LED1 Blinky project; portable `thermoseal/firmware/*.c` has zero FSP dependencies. Verified in `FSP 6.6.0` headers: `r_flash_hp` (`64 B` erase / `4 B` write), `R_TRNG`/`HW_SCE_RNG_Read()`, runtime IDAU via `R_BSP_SecurityInit()` (`BSP_FEATURE_TZ_HAS_DLM == 0`), and external `P014` <-> `P000` loopback jumper required. | **Pinned (isolated S+NS built)** | `F` / `D` |
| `2026-12-10` | Use the isolated H-017 pair and two MCP6002 unity-gain buffers for the fixed-resistor diagnostic | Board-only capture passed. A0 senses the buffered excitation and A1 senses the output of the midpoint follower. | **Buffered run pending** | `F` / `H` |

---

## 3. AI-Assistance Disclosure Log

Record AI tool usage cleanly for team transparency and organizer disclosure rules:

| Date | Scope / Files | Tool Used | Human Verification Performed |
| --- | --- | --- | --- |
| `2026-11-30` | Portable C crypto/gateway (`hmac_sha256.{h,c}`, `gateway.{h,c}`, `capture.c` scrubbing), `check_firmware.c`, `run_synthetic_controls.py`, `isolation_test.{h,c}`, docs & registers | Antigravity (Gemini) | Compiled & executed locally via `.\thermoseal\check.ps1`, `check_isolation.exe`, and `verifier.py` CLI (`exit 0`); schematic/BOM pinouts cross-checked against Renesas PDFs. |
