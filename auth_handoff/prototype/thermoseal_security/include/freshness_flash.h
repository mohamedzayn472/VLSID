#ifndef THERMOSEAL_FRESHNESS_FLASH_H
#define THERMOSEAL_FRESHNESS_FLASH_H

/**
 * @file freshness_flash.h
 * @brief Deterministic serialization, dual-slot range/overlap validation,
 *        epoch persistence, and power-fail-safe flash storage.
 */

#include "auth_platform_if.h"
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Explicit deterministic serialized layout (little-endian, zero compiler padding):
   0..3     magic (4B)
   4..5     format_version (2B) = 2
   6        synthetic (1B)
   7        has_sensor_state (1B)
   8..11    device_id (4B)
   12..15   last_boot (4B)
   16..19   last_sequence (4B)
   20..23   last_challenge (4B)
   24..31   record_generation (8B)
   32..39   controller_epoch (8B)
   40..71   last_frame_hash (32B)
   72..135  boot_history[16] (64B)
   136..137 boot_history_count (2B)
   138..139 boot_history_head (2B)
   140..143 crc32 over bytes 0..139 (4B)
   144..147 commit_magic written last (4B) */
#define TS_FRESHNESS_FORMAT_V2        2u
#define TS_FRESHNESS_PAYLOAD_CRC_SIZE 144u
#define TS_FRESHNESS_SERIALIZED_SIZE  148u
#define TS_FRESHNESS_COMMIT_MAGIC     0x434D5431u /* "CMT1" */

/* RA6E2 Data Flash documented geometry (role_f_firmware_review.md):
   64-byte erase block, 4-byte programming granularity.
   Selected slot size: 4 x 64-byte erase blocks = 256 bytes (>= 148 bytes). */
#define TS_FLASH_ERASE_BLOCK_SIZE     64u
#define TS_FLASH_WRITE_UNIT_SIZE      4u
#define TS_FLASH_SLOT_BLOCKS          4u
#define TS_FLASH_SLOT_SIZE            (TS_FLASH_SLOT_BLOCKS * TS_FLASH_ERASE_BLOCK_SIZE) /* 256 B */
#define TS_FLASH_TOTAL_SIZE           (2u * TS_FLASH_SLOT_SIZE) /* 512 B (Slot A + Slot B) */

typedef enum {
    TS_FLASH_OK = 0,
    TS_FLASH_ERR_INVALID_ARG = -1,
    TS_FLASH_ERR_OVERLAP = -2,
    TS_FLASH_ERR_OUT_OF_RANGE = -3,
    TS_FLASH_ERR_OVERFLOW = -4,
    TS_FLASH_ERR_ALIGNMENT = -5,
    TS_FLASH_ERR_SLOT_TOO_SMALL = -6,
    TS_FLASH_ERR_IO = -7,
    TS_FLASH_ERR_CORRUPT = -8,
    TS_FLASH_ERR_ROLLBACK = -9
} ts_flash_err_t;

typedef struct {
    uint32_t region_base;
    uint32_t region_size;
    uint32_t slot_a_addr;
    uint32_t slot_a_size;
    uint32_t slot_b_addr;
    uint32_t slot_b_size;
    uint32_t erase_block_size;
    uint32_t write_unit_size;
} ts_flash_layout_t;

typedef struct {
    int (*read)(void *ctx, uint32_t offset, uint8_t *out, size_t len);
    int (*erase_block)(void *ctx, uint32_t block_offset);
    int (*program_4b)(void *ctx, uint32_t offset, const uint8_t data[4]);
    void *ctx;
} ts_flash_hal_t;

typedef struct {
    ts_flash_hal_t    hal;
    ts_flash_layout_t layout;
    uint64_t          controller_epoch;
    uint64_t          last_generation;
    int               has_persisted_state;
} ts_flash_store_t;

const char *ts_flash_err_str(ts_flash_err_t err);

/**
 * @brief Validate dual-slot flash layout with overflow-safe range, alignment,
 *        minimum slot size, region containment, and overlap checks.
 */
ts_flash_err_t ts_flash_validate_layout(const ts_flash_layout_t *layout);

/**
 * @brief Serialize a freshness record into an explicit 144-byte LE buffer
 *        (payload + CRC-32, excluding the trailing 4-byte commit marker).
 */
int ts_freshness_serialize(const ts_freshness_record_t *rec,
                           uint8_t out_buf[TS_FRESHNESS_PAYLOAD_CRC_SIZE]);

/**
 * @brief Deserialize and validate a complete 148-byte flash slot image
 *        (checks commit_magic, format magic/version, and IEEE CRC-32).
 */
int ts_freshness_deserialize(const uint8_t in_buf[TS_FRESHNESS_SERIALIZED_SIZE],
                             ts_freshness_record_t *out_rec);

/**
 * @brief Initialize a dual-slot flash freshness store with an explicit layout,
 *        restore any existing valid persisted epoch/freshness state, and bind `iface`.
 */
ts_flash_err_t ts_flash_store_init_layout(ts_flash_store_t *store,
                                          ts_storage_if_t *iface,
                                          const ts_flash_hal_t *hal,
                                          const ts_flash_layout_t *layout);

/**
 * @brief Convenience initializer using default 256-byte slots and 64-byte erase
 *        blocks inside a region starting at min(slot_a, slot_b) or 0.
 */
int ts_flash_store_init(ts_flash_store_t *store,
                        ts_storage_if_t *iface,
                        const ts_flash_hal_t *hal,
                        uint32_t slot_a_offset,
                        uint32_t slot_b_offset);

/**
 * @brief Load active valid record (highest valid record_generation across Slot A/B)
 *        matching (device_id, synthetic).
 */
int ts_flash_store_load(ts_flash_store_t *store,
                        uint32_t device_id,
                        uint8_t synthetic,
                        ts_freshness_record_t *out_rec,
                        int *out_found);

/**
 * @brief Atomically write a new record to the inactive slot, verify CRC-32 on
 *        read-back, and program the commit marker last. Enforces monotonic
 *        record_generation and controller_epoch (anti-rollback).
 */
int ts_flash_store_save(ts_flash_store_t *store, const ts_freshness_record_t *rec);

#ifdef __cplusplus
}
#endif

#endif /* THERMOSEAL_FRESHNESS_FLASH_H */
