#ifndef THERMOSEAL_KEY_MANAGER_H
#define THERMOSEAL_KEY_MANAGER_H

/**
 * @file key_manager.h
 * @brief Sensor key lookup, validation, provisioning, rotation, and zeroization.
 */

#include "auth_errors.h"
#include "auth_platform_if.h"
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/**
 * @brief Key manager handle bound to a platform key provider and crypto zeroizer.
 */
typedef struct {
    const ts_key_provider_if_t *provider;
    const ts_crypto_if_t       *crypto;
    uint8_t                     allow_synthetic_fixture_key;
} ts_key_manager_t;

/**
 * @brief Initialize a key manager instance.
 *
 * @param km                          Caller-owned key manager handle.
 * @param provider                    Platform key provider (must implement get_key).
 * @param crypto                      Crypto interface (must implement zeroize).
 * @param allow_synthetic_fixture_key 0 in production (rejects 0x00..0x1f), 1 in synthetic test mode.
 * @return TS_AUTH_OK or TS_AUTH_ERR_INVALID_ARG.
 */
ts_auth_err_t ts_km_init(ts_key_manager_t *km,
                         const ts_key_provider_if_t *provider,
                         const ts_crypto_if_t *crypto,
                         uint8_t allow_synthetic_fixture_key);

/**
 * @brief Validate that a sensor exists and has an active, non-revoked, valid key
 *        without retaining the key bytes in caller memory.
 *
 * @param km        Initialized key manager.
 * @param device_id Target sensor ID (must be non-zero).
 * @return TS_AUTH_OK, TS_AUTH_ERR_UNKNOWN_SENSOR, TS_AUTH_ERR_KEY_INVALID, or error.
 */
ts_auth_err_t ts_km_validate_sensor(const ts_key_manager_t *km, uint32_t device_id);

/**
 * @brief Retrieve a sensor's 32-byte authentication key into caller-owned buffer.
 *        Caller MUST call ts_km_scrub_key() on `out_key` after use.
 *        Rejects all-zero keys, revoked keys, and (unless allow_synthetic_fixture_key != 0
 *        and is_synthetic_frame != 0) the public fixture key (0x00..0x1f).
 *
 * @param km                 Initialized key manager.
 * @param device_id          Target sensor ID (must be non-zero).
 * @param is_synthetic_frame 1 if verifying a TS_SYNTHETIC frame, 0 for physical/production.
 * @param out_key            Caller-provided 32-byte key buffer.
 * @param out_key_version    Optional output for key version (may be NULL).
 * @return TS_AUTH_OK or specific key/sensor error code.
 */
ts_auth_err_t ts_km_get_sensor_key(const ts_key_manager_t *km,
                                   uint32_t device_id,
                                   uint8_t is_synthetic_frame,
                                   uint8_t out_key[TS_KEY_SIZE_BYTES],
                                   uint32_t *out_key_version);

/**
 * @brief Provision or rotate a sensor key via the underlying provider.
 *        Rejects all-zero keys and (in production mode) the public fixture key.
 *
 * @param km          Initialized key manager.
 * @param device_id   Target sensor ID (must be non-zero).
 * @param key         32-byte key material.
 * @param key_len     Must equal TS_KEY_SIZE_BYTES (32).
 * @param key_version Monotonic key version (> 0).
 * @return TS_AUTH_OK or error code.
 */
ts_auth_err_t ts_km_provision_key(const ts_key_manager_t *km,
                                  uint32_t device_id,
                                  const uint8_t *key,
                                  size_t key_len,
                                  uint32_t key_version);

/**
 * @brief Revoke a sensor key so future authentication attempts fail.
 *
 * @param km        Initialized key manager.
 * @param device_id Target sensor ID.
 * @return TS_AUTH_OK or error code.
 */
ts_auth_err_t ts_km_revoke_key(const ts_key_manager_t *km, uint32_t device_id);

/**
 * @brief Check if a key matches the published VLSID synthetic fixture key (0x00..0x1f).
 *
 * @param key 32-byte key buffer.
 * @return 1 if equal to public fixture key, 0 otherwise.
 */
int ts_km_is_public_fixture_key(const uint8_t key[TS_KEY_SIZE_BYTES]);

/**
 * @brief Securely scrub a caller key buffer.
 *
 * @param km  Initialized key manager (or NULL to use fallback volatile zeroize).
 * @param key Buffer to scrub.
 * @param len Byte length to scrub.
 */
void ts_km_scrub_key(const ts_key_manager_t *km, void *key, size_t len);

#ifdef __cplusplus
}
#endif

#endif /* THERMOSEAL_KEY_MANAGER_H */
