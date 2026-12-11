#ifndef THERMOSEAL_MOCK_PLATFORM_H
#define THERMOSEAL_MOCK_PLATFORM_H

/**
 * @file mock_platform.h
 * @brief Host-side mock platform implementations for PC testing ONLY.
 *        Do NOT include in Secure target firmware builds.
 */

#include "../include/auth_platform_if.h"
#include "../include/freshness_flash.h"

#ifdef __cplusplus
extern "C" {
#endif

#define TS_MOCK_MAX_SENSORS    16u
#define TS_MOCK_MAX_RECORDS    32u
#define TS_MOCK_FLASH_MAX_SIZE 4096u

typedef struct {
    uint8_t  memory[TS_MOCK_FLASH_MAX_SIZE];
    uint32_t region_base;
    uint32_t region_size;
    uint32_t op_count;
    uint32_t power_cut_after_ops;
    int      fail_read;
} ts_mock_flash_ctx_t;

typedef struct {
    int fail_hmac;
    int fail_sha256;
    int fail_ct_equal;
} ts_mock_crypto_ctx_t;

typedef struct {
    uint64_t state;
    int      fail_get_bytes;
    int      force_zero_bytes;
    uint32_t call_count;
} ts_mock_random_ctx_t;

typedef struct {
    uint64_t current_ms;
    int      fail_now_ms;
} ts_mock_timer_ctx_t;

typedef struct {
    ts_freshness_record_t records[TS_MOCK_MAX_RECORDS];
    uint8_t               record_used[TS_MOCK_MAX_RECORDS];
    uint64_t              controller_epoch;
    int                   has_epoch;
    int                   fail_load_freshness;
    int                   fail_save_freshness;
    int                   fail_epoch;
    int                   enforce_generation_monotonic;
} ts_mock_storage_ctx_t;

typedef struct {
    uint32_t device_id;
    uint8_t  key[TS_KEY_SIZE_BYTES];
    uint32_t key_version;
    int      revoked;
    int      in_use;
} ts_mock_key_slot_t;

typedef struct {
    ts_mock_key_slot_t slots[TS_MOCK_MAX_SENSORS];
    int                fail_get_key;
} ts_mock_key_provider_ctx_t;

void ts_mock_crypto_init(ts_crypto_if_t *iface, ts_mock_crypto_ctx_t *ctx);
void ts_mock_random_init(ts_random_if_t *iface, ts_mock_random_ctx_t *ctx, uint64_t seed);
void ts_mock_timer_init(ts_timer_if_t *iface, ts_mock_timer_ctx_t *ctx, uint64_t initial_ms);
void ts_mock_timer_advance(ts_mock_timer_ctx_t *ctx, uint64_t delta_ms);
void ts_mock_storage_init(ts_storage_if_t *iface, ts_mock_storage_ctx_t *ctx);
void ts_mock_key_provider_init(ts_key_provider_if_t *iface, ts_mock_key_provider_ctx_t *ctx);
void ts_mock_key_provider_scrub(ts_mock_key_provider_ctx_t *ctx);
void ts_mock_flash_init(ts_flash_hal_t *hal, ts_mock_flash_ctx_t *ctx);
void ts_mock_flash_init_region(ts_flash_hal_t *hal,
                               ts_mock_flash_ctx_t *ctx,
                               uint32_t region_base,
                               uint32_t region_size);

#ifdef __cplusplus
}
#endif

#endif /* THERMOSEAL_MOCK_PLATFORM_H */
