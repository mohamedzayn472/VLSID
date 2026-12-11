#ifndef THERMOSEAL_AUTH_PLATFORM_IF_H
#define THERMOSEAL_AUTH_PLATFORM_IF_H

/**
 * @file auth_platform_if.h
 * @brief Portable platform abstraction interfaces (RNG, monotonic timer,
 *        persistent storage, key provider, and crypto).
 */

#include "auth_crypto_if.h"
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define TS_FRESHNESS_MAGIC    0x54534652u /* "TSFR" */
#define TS_FRESHNESS_VERSION  1u
#define TS_BOOT_HISTORY_CAP   16u
#define TS_KEY_SIZE_BYTES     32u

/**
 * @brief Durable per-sensor freshness record stored by the platform storage HAL.
 *
 * Includes both monotonic (last_boot, last_sequence) state and a bounded history
 * of seen boot identifiers so non-monotonic/random boot IDs can also be guarded
 * against boot-epoch replay.
 */
typedef struct {
    uint32_t magic;
    uint32_t version;
    uint32_t device_id;
    uint8_t  synthetic;
    uint8_t  reserved[3];
    uint32_t last_boot;
    uint32_t last_sequence;
    uint32_t last_challenge;
    uint64_t record_generation;
    uint64_t controller_epoch;
    uint8_t  last_frame_hash[TS_AUTH_DIGEST_SIZE];
    uint32_t boot_history[TS_BOOT_HISTORY_CAP];
    uint16_t boot_history_count;
    uint16_t boot_history_head;
    uint32_t crc32;
} ts_freshness_record_t;

/**
 * @brief Secure random-number generator interface.
 *
 * Return 0 on success, < 0 on entropy/hardware failure.
 */
typedef struct {
    int (*get_bytes)(void *ctx, uint8_t *out, size_t len);
    void *ctx;
} ts_random_if_t;

/**
 * @brief Monotonic millisecond timer interface for challenge expiration.
 *
 * Return 0 on success, < 0 on timer hardware failure.
 */
typedef struct {
    int (*now_ms)(void *ctx, uint64_t *out_ms);
    void *ctx;
} ts_timer_if_t;

/**
 * @brief Persistent freshness & controller epoch storage interface.
 *
 * Return 0 on success, < 0 on I/O, flash wearout, or rollback/integrity error.
 * `load_freshness` sets `*out_found = 0` (and returns 0) when no record exists yet.
 */
typedef struct {
    int (*load_freshness)(void *ctx,
                          uint32_t device_id,
                          uint8_t synthetic,
                          ts_freshness_record_t *out_rec,
                          int *out_found);
    int (*save_freshness)(void *ctx, const ts_freshness_record_t *rec);
    int (*load_controller_epoch)(void *ctx, uint64_t *out_epoch, int *out_found);
    int (*increment_controller_epoch)(void *ctx, uint64_t *out_new_epoch);
    void *ctx;
} ts_storage_if_t;

/**
 * @brief Secure key provider interface.
 *
 * Ownership: `get_key` writes a temporary copy into caller-provided `out_key[32]`,
 * which the caller must zeroize immediately after HMAC computation.
 * Return 0 on success, -2 if unknown sensor, < 0 on provider/access failure.
 */
typedef struct {
    int (*get_key)(void *ctx,
                   uint32_t device_id,
                   uint8_t out_key[TS_KEY_SIZE_BYTES],
                   uint32_t *out_key_version,
                   int *out_revoked);
    int (*set_key)(void *ctx,
                   uint32_t device_id,
                   const uint8_t key[TS_KEY_SIZE_BYTES],
                   uint32_t key_version);
    int (*revoke_key)(void *ctx, uint32_t device_id);
    void *ctx;
} ts_key_provider_if_t;

/**
 * @brief Combined platform abstraction bundle injected into the authentication engine.
 */
typedef struct {
    ts_crypto_if_t       crypto;
    ts_random_if_t       random;
    ts_timer_if_t        timer;
    ts_storage_if_t      storage;
    ts_key_provider_if_t key_provider;
} ts_auth_platform_t;

/**
 * @brief Compute deterministic IEEE CRC-32 over a freshness record (excluding crc32 field).
 *
 * @param rec Freshness record.
 * @return 32-bit CRC.
 */
uint32_t ts_freshness_record_crc32(const ts_freshness_record_t *rec);

#ifdef __cplusplus
}
#endif

#endif /* THERMOSEAL_AUTH_PLATFORM_IF_H */
