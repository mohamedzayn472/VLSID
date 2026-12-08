# Hardware Integration Guide — Renesas BGK-RA6E2 (`R7FA6E2BB3CFM`)

> **Strict Hardware File Policy:** Per project constraints, no TrustZone startup files, linker scripts, Renesas FSP `configuration.xml`, pin/clock configurations, or interrupt vectors were created or modified locally. All items below document integration steps for physical hardware arrival on **Monday, 7 December**.

---

## 1. Pinned Target Toolchain (`BOARD_HANDOFF.md`)

- **IDE / Configurator:** Renesas `e² studio 2026-07`
- **FSP Version:** `6.6.0` (bare-metal paired Secure + Non-secure projects for `board.bgk_ra6e2` / `R7FA6E2BB3CFM#AA0`, 64-pin LQFP: 256 KB code flash, 40 KB SRAM, 4 KB Data Flash)
- **Compiler:** `arm-none-eabi-gcc 13.2.1.arm-13-7` (`-std=c11 -O2 -Wall -Wextra -Werror`)
- **Clocks:** Keep external main crystal `Y1` **disabled** (DNF in kit BOM); use internal **HOCO** (`20 MHz`).

---

## 2. Files to Include in FSP Projects

### Secure Project (`*_s`)
Include **only**:
- `thermoseal_security/firmware/hmac_sha256.{h,c}`
- `thermoseal_security/firmware/window.{h,c}`
- `thermoseal_security/firmware/capture.{h,c}` (`ts_probe_challenge` for controller-issued challenges)
- `thermoseal_security/firmware/gateway.{h,c}` (`ts_gw_run_probe_challenge`)
- `thermoseal_security/include/auth_*.h`, `key_manager.h`, `freshness_flash.h`
- `thermoseal_security/src/auth_errors.c`, `auth_state.c`, `key_manager.c`, `auth_engine.c`, `freshness_flash.c`
- Target RA6E2 Secure HAL adapters (written inside FSP project; NEVER include `platform/mock_*.c` or `tests/`)

### Non-Secure Project (`*_ns`)
- `reference/VLSID/thermoseal/ra6e2_trustzone/non_secure/uart_frame.{h,c}`
- `SCI0` (`P411` TXD0 / `P410` RXD0 -> J-Link OB VCOM `J8`) transport calling Secure NSC veneer `ts_gw_copy_frame()`.

---

## 3. Hardware Abstraction Mapping (RA6E2 FSP `6.6.0`)

| Interface | Target RA6E2 Peripheral / Driver | Implementation Notes |
| --- | --- | --- |
| `ts_crypto_if_t` | `hmac_sha256.c` (or Renesas RSIP/SCE driver) | `hmac_sha256.c` is pure C11 and RFC 4231 verified. |
| `ts_random_if_t` | `R_TRNG` (`r_trng`) | Draw 4+ bytes per challenge; fail closed if `R_TRNG` fails or returns `0`/`0xFFFFFFFF`. |
| `ts_timer_if_t` | Secure `AGT` or `GPT` monotonic ms timer | Must be Secure-attributed (`PmnPFS` / SAU); use 64-bit wrap-safe counter. |
| `ts_storage_if_t` | `r_flash_hp` Data Flash (`freshness_flash.c`) | Dual **`256`-byte** slots (`512` bytes total) using deterministic `148`-byte little-endian records; separate from Secure key storage (`role_f_firmware_review.md`). |
| `ts_key_provider_if_t` | Secure Data Flash / `SSD` (`0x08000000`) | Keep keys in a dedicated erase block separate from freshness slots; never expose keys via NSC/UART. |
| `ts_platform` (sensor) | `DAC12` (`P014`), `ADC12` (`P000`), `LED1` (`P104`) | Budget `>= 4 KB` Secure main stack (`ts_analyze` uses `2,048 B` arrays + `~552 B` `ts_window`). |

---

## 4. Dual-Slot Freshness & Epoch Flash Specification (`freshness_flash.h`)

- **Why 64-byte slots are NOT used:** `sizeof(ts_freshness_record_t)` is `152` bytes on host (with compiler padding), and the deterministic padding-free serialized record is **`148` bytes**. Any slot smaller than `148` bytes (including 64-byte and 128-byte slots) is rejected by `ts_flash_validate_layout()` with `TS_FLASH_ERR_SLOT_TOO_SMALL`.
- **Serialized Record Format (`148` bytes, explicit little-endian):**
  - `0..139` (`140` B): `magic` (`"TSFR"`), `format_version=2`, `synthetic`, `has_sensor_state`, `device_id`, `last_boot`, `last_sequence`, `last_challenge`, `record_generation` (`uint64_t`), `controller_epoch` (`uint64_t`), `last_frame_hash[32]`, `boot_history[16]`, `boot_history_count`, `boot_history_head`
  - `140..143` (`4` B): IEEE `crc32` over bytes `0..139`
  - `144..147` (`4` B): `commit_magic` (`0x434D5431` = `"CMT1"`), programmed **last**
- **Selected Slot Size & Alignment:**
  - **Slot size:** **`256` bytes per slot** (`4` erase blocks × `64`-byte erase granularity = `256` bytes; `108` bytes spare `0xFF` headroom).
  - **Alignment:** Both `slot_a_addr` and `slot_b_addr`, as well as `slot_a_size` and `slot_b_size`, must be exact multiples of `erase_block_size` (`64` bytes), with `erase_block_size` divisible by `write_unit_size` (`4` bytes).
- **Slot A and Slot B Address Ranges:**
  - Relative offsets inside the dedicated freshness flash region (`region_size >= 512` bytes):
    - **Slot A:** `[base + 0x0000, base + 0x0100)` (`256` bytes)
    - **Slot B:** `[base + 0x0100, base + 0x0200)` (`256` bytes)
  - Physical Data Flash base address on `R7FA6E2BB3CFM`: **`PENDING HARDWARE CONFIRMATION`** (must be assigned from the generated FSP `r_flash_hp` Data Flash partition map, non-overlapping with the Secure key erase block).
- **Non-Overlap & Overflow Validation:**
  - `ts_flash_validate_layout()` enforces overflow-safe end calculations (`addr <= UINT32_MAX - size`), region containment, minimum slot size (`>= 148` B), alignment, and strict disjointness (`a_end <= b_start || b_end <= a_start`), rejecting overlaps with `TS_FLASH_ERR_OVERLAP`.
- **Flash Erase & Programming Requirements:**
  - From FSP header notes in `role_f_firmware_review.md`: `64`-byte Data Flash erase block, `4`-byte minimum programming unit (`144` B payload+CRC = `36 × 4`-byte writes, followed by `1 × 4`-byte commit write).
  - Erase/program timing, Data Flash endurance, and brown-out behavior on silicon: **`PENDING HARDWARE CONFIRMATION`**.
- **Commit Marker Procedure & Interrupted-Write Recovery:**
  1. Validate active slot (`commit_magic == "CMT1"`, `magic == "TSFR"`, `format_version == 2`, `crc32` valid).
  2. Reject rollback (`new.record_generation <= active.record_generation` or `new.controller_epoch < active.controller_epoch`).
  3. Erase and program **only** the inactive slot (`0..143` in 4-byte units); read back and compare `memcmp`.
  4. Program final 4-byte `commit_magic` (`144..147`) **last**, then re-verify slot.
  5. If power fails before step 4 completes, the partial inactive slot lacks a valid commit marker/CRC and is ignored on reboot; the previous active slot remains intact. If both slots are invalid and non-erased, `ts_flash_store_init_layout()` fails closed (`TS_FLASH_ERR_CORRUPT`).
- **Controller Epoch Persistence:**
  - `controller_epoch` (`uint64_t`) is persisted inside the dual-slot flash record (`bytes 32..39`).
  - `ts_flash_store_init_layout()` restores `controller_epoch` from flash on startup; `ts_auth_engine_init()` increments and atomically persists `controller_epoch + 1` before returning `TS_AUTH_OK`, preventing reset to `0`/`1` or epoch rollback across restarts.

---

## 5. Items Remaining to Validate on Cortex-M33 Toolchain & Hardware

1. Cross-compilation and link map verification under `arm-none-eabi-gcc 13.2.1.arm-13-7` (`>= 4 KB` Secure MSP).
2. `PENDING HARDWARE CONFIRMATION`: Exact `r_flash_hp` Data Flash base address, erase-block/write-unit behavior, and physical brown-out recovery on `R7FA6E2BB3CFM`.
3. Hardware `cmse_check_address_range()` behavior (`__ARM_FEATURE_CMSE == 3U`) and `C1`/`B1` isolation probes (`isolation_test.c`).
4. `R_TRNG` entropy readiness and `P014` (`DA0`) -> `P000` (`AN000`) divider settling, `LED1` (`P104`), and `SCI0` VCOM throughput.

---

## 6. Monday (7 December) Hardware Integration Checklist

- [ ] Open paired `e² studio 2026-07` / FSP `6.6.0` Secure + Non-secure projects (`Y1` disabled, `HOCO` 20 MHz, `>= 4 KB` Secure stack).
- [ ] Add `thermoseal_security/firmware/` + `include/` + `src/` to Secure project; verify clean Arm build and inspect `.map` sizes.
- [ ] Confirm Data Flash partition addresses (`Slot A` `256` B, `Slot B` `256` B, separate key block) and implement `ts_flash_hal_t` over `r_flash_hp`.
- [ ] Implement Secure HAL adapters for `R_TRNG`, Secure millisecond timer, `DAC12`/`ADC12`, and `LED1`.
- [ ] Provision unique disposable bench key (NOT `0x00..0x1f`) and verify `ts_km_get_sensor_key()` rejects `PUBLIC_FIXTURE_KEY`.
- [ ] Verify end-to-end loop (`Challenge -> ts_gw_run_probe_challenge -> ts_gw_copy_frame -> SCI0 -> TSW1Verifier`), power-cycle epoch persistence, replay rejection, and `C1` isolation.
