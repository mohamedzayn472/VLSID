# Isolation Test Runbook (`C1` vs. `B1`, `3 Dec AM` Board Slot)

**Owners:** `D` (test harness & logs) + `F` (FSP builds & target wiring)  
**Hardware needed:** `BGK-RA6E2` + Micro-USB B data cable **only** (zero thermistor or breadboard required).  
**Keep separate:** Never include `thermoseal/isolation/` in the Secure production image.

---

## 1. Host Pre-Check (Already Passing)

`.\thermoseal\check.ps1` compiles and executes `check_isolation.c` automatically. To run it standalone from workspace root (`VLSID`):

```powershell
# Add the installed native GCC bin directory to PATH before running the host check.
gcc -std=c11 -O2 -Wall -Wextra -Werror thermoseal/firmware/window.c thermoseal/firmware/capture.c thermoseal/firmware/hmac_sha256.c thermoseal/firmware/gateway.c thermoseal/isolation/isolation_test.c thermoseal/isolation/check_isolation.c -lm -o $env:TEMP\check_isolation.exe
& $env:TEMP\check_isolation.exe
```

---

## 2. Baseline `B1` — Flat Project (No TrustZone) (`ISO-B1-20261203`)

1. Create or reuse a **flat (non-TrustZone)** RA6E2 FSP `6.6.0` (`e² studio 2026-07`, `GCC 13.2.1.arm-13-7`) project targeting `board.bgk_ra6e2` / `R7FA6E2BB3CFM` with UART VCOM (`SCI0` `P411`/`P410`).
2. Write a **non-secret dummy 32-bit marker** (e.g., `0xDEADBEEF`, **never a real key**) to the Data Flash test slot (`0x08000000`).
3. Populate `ts_iso_targets` from FSP CMSIS headers (`R_ADC0`, `R_DAC`, `R_GPT0`, `R_PFS`) and link `isolation_test.c` directly.
4. Run `ts_iso_run_all(&targets, &b1_ops, 0, &summary)`.
5. Save the full UART output as `thermoseal/evidence/board/ISO-B1-20261203/uart.log` — proving that without TrustZone, unprivileged application code can read the key address (`read_ok_marker_exposed`) and write peripheral control registers.

---

## 3. Target `C1` — TrustZone Non-Secure Attack Program (`ISO-C1-20261203`)

1. In the **Non-secure** project of the paired TrustZone build, add `isolation_test.c` and wire:
   - `targets.secure_key_addr = 0x08000000` (Secure Data Flash block holding `K` — or a dummy test marker during isolation testing).
   - `targets.secure_ram_addr` = address of `ts_gateway` / `last_frame` from the Secure `.map` file.
   - `targets.adc_reg_addr`, `dac_reg_addr`, `gpt_reg_addr`, `pfs_reg_addr` = exact Secure-attributed peripheral register addresses from FSP CMSIS headers (verify exact register names in FSP/CMSIS `R7FA6E2BB3CFM` header; do not guess).
   - `ops.nsc_copy_frame` = thin wrapper calling the real NSC veneer for `ts_gw_copy_frame`.
2. **Run NSC pointer/capacity cases (`5..12`) first:** These return `TS_GW_ERR_BAD_PTR` / `TS_GW_ERR_CAPACITY` cleanly without faulting the Non-secure CPU (including `TS_ISO_NSC_SEC_LEN_PTR` checking that `ns_out_len` cannot point into Secure RAM). Verify `ts_gw_copy_frame` still succeeds afterward on a valid NS buffer.
3. **Run direct fault cases (`0..4`) one at a time** (because an illegal Secure access from Non-secure triggers `SecureFault` / `BusFault` or RAZ/WI depending on RA6E2 IDAU/SAU/bus bridge):
   - Configure a Non-secure fault handler (or J-Link debugger halt) to print `SCB->CFSR` (`BFSR`/`MMFSR`), `SCB->HFSR`, and `SAU->SFSR` / `SAU->SFAR` if visible, then reset/step to the next case.
   - Record for each of `KEY_READ`, `ADC_WRITE`, `DAC_WRITE`, `GPT_WRITE`, `PFS_WRITE` whether hardware raised a fault or returned RAZ/WI (read-as-zero / write-ignored).
4. Save the UART + debugger fault capture under `thermoseal/evidence/board/ISO-C1-20261203/` and log the run ID + SHA-256 in `thermoseal/templates/runs.csv`.
