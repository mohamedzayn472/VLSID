# Freshness-Record Dual-Slot Flash Storage Design

## 1. Size Investigation & Why 64-Byte Slots Were Invalid

- **Host C structure size (`sizeof(ts_freshness_record_t)`):** **`152` bytes** (includes `uint64_t controller_epoch` and 4 bytes of compiler ABI alignment padding before `uint64_t record_generation`). Target Cortex-M33 structure size may differ across compilers/ABIs, so raw C structs are **never** written directly to flash.
- **Explicit deterministic serialized record size:** **`148` bytes** (`144` bytes payload + IEEE CRC-32, plus `4` bytes trailing commit marker `0x434D5431`).
- **Flash Geometry (`role_f_firmware_review.md`, physical target confirmation pending):**
  - Erase block size: `64` bytes (`PENDING HARDWARE CONFIRMATION` on target `r_flash_hp` build)
  - Programming granularity: `4` bytes (`PENDING HARDWARE CONFIRMATION` on target `r_flash_hp` build)
  - Total RA6E2 Data Flash: `4 KB` (`4,096` bytes; exact partition base address `PENDING HARDWARE CONFIRMATION`)

Because `148` bytes exceeds both `64` bytes (`1` erase block) and `128` bytes (`2` erase blocks), **64-byte slots are insufficient and explicitly rejected (`TS_FLASH_ERR_SLOT_TOO_SMALL`)**. The selected slot size is **`256` bytes per slot (`4 × 64`-byte erase blocks)** (`512` bytes total for Slot A + Slot B, leaving `108` bytes of erased `0xFF` headroom).

---

## 2. Explicit Little-Endian Serialization Format (`148` Bytes)

All fields are encoded deterministically in little-endian byte order ([freshness_flash.c](file:///d:/vlsid_project/thermoseal_security/src/freshness_flash.c)):

| Byte Offset | Size | Field | Description |
| --- | --- | --- | --- |
| `0..3` | 4 | `magic` | `0x54534652` (`"TSFR"`) |
| `4..5` | 2 | `format_version` | `2` |
| `6` | 1 | `synthetic` | `0` (physical) or `1` (synthetic) |
| `7` | 1 | `has_sensor_state` | `0` (epoch-only) or `1` (epoch + sensor freshness) |
| `8..11` | 4 | `device_id` | Sensor ID (`0` before first sensor record) |
| `12..15` | 4 | `last_boot` | Last accepted boot ID |
| `16..19` | 4 | `last_sequence` | Last accepted per-boot sequence |
| `20..23` | 4 | `last_challenge` | Last accepted challenge ID |
| `24..31` | 8 | `record_generation` | Strictly monotonic update counter (`>= 1`) |
| `32..39` | 8 | `controller_epoch` | Persistent controller restart epoch (`>= 1`) |
| `40..71` | 32 | `last_frame_hash` | SHA-256 of last accepted `TSW1` frame |
| `72..135` | 64 | `boot_history[16]` | 16-entry seen boot epoch ring |
| `136..137` | 2 | `boot_history_count` | Number of valid entries (`0..16`) |
| `138..139` | 2 | `boot_history_head` | Ring head (`0..15`) |
| `140..143` | 4 | `crc32` | IEEE CRC-32 over bytes `0..139` |
| `144..147` | 4 | `commit_magic` | `0x434D5431` (`"CMT1"`), programmed **last** |

---

## 3. Slot Layout, Overlap Validation & Controller Epoch Persistence

- **Slot Address Ranges (relative to region base):**
  - **Slot A:** `[base + 0x0000, base + 0x0100)` (`256` bytes)
  - **Slot B:** `[base + 0x0100, base + 0x0200)` (`256` bytes)
- **Strict Validation (`ts_flash_validate_layout`):**
  - Rejects `0`-sized or undersized slots (`< 148` B) -> `TS_FLASH_ERR_SLOT_TOO_SMALL`
  - Rejects unaligned slot addresses or sizes (`% erase_block_size != 0`) -> `TS_FLASH_ERR_ALIGNMENT`
  - Rejects 32-bit address wraparound (`addr > UINT32_MAX - size`) -> `TS_FLASH_ERR_OVERFLOW`
  - Rejects slots outside `[region_base, region_base + region_size)` -> `TS_FLASH_ERR_OUT_OF_RANGE`
  - Rejects any overlap (`!(a_end <= b_start || b_end <= a_start)`, including `0x1000+256` vs `0x1080+256`, A-in-B, B-in-A, and identical starts) -> `TS_FLASH_ERR_OVERLAP`
- **Epoch Persistence Across Restarts:**
  - `ts_flash_store_init_layout()` scans Slot A and Slot B on startup, restores `controller_epoch` and `last_generation`, and `ts_auth_engine_init()` increments and commits `controller_epoch + 1` atomically to the inactive slot.
  - Rollback attempts (`new.record_generation <= active.record_generation` or `new.controller_epoch < active.controller_epoch`) are rejected.
  - If both slots contain non-erased corrupted data, `ts_flash_store_init_layout()` fails closed with `TS_FLASH_ERR_CORRUPT`.

---

## 4. Power-Failure-Safe Update Sequence & Host Tests

1. Select active slot (highest valid `record_generation` with valid `commit_magic` & CRC-32).
2. Target only the inactive slot (`4` erase blocks × `64` B).
3. Program `0..143` (`36 × 4`-byte units), read back and verify `memcmp` + CRC-32.
4. Program final 4-byte `commit_magic` (`144..147`) last, then re-verify.

- [test_flash_overlap.c](file:///d:/vlsid_project/tests/test_flash_overlap.c): `10/10` overlap/range/overflow/alignment cases verified.
- [test_epoch_persistence.c](file:///d:/vlsid_project/tests/test_epoch_persistence.c): consecutive restarts (`1 -> 2 -> 3 -> 4`), 40-point mid-write power cuts, active-slot corruption, rollback rejection, and double-corrupt fail-closed verified.
- [test_freshness_flash.c](file:///d:/vlsid_project/tests/test_freshness_flash.c): `41` power-cut points verified against `mock_flash.c`.
- **Hardware Caveat:** Physical RA6E2 `r_flash_hp` Data Flash execution remains `PENDING HARDWARE CONFIRMATION`.
