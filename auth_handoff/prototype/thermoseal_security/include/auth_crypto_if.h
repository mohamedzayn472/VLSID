#ifndef THERMOSEAL_AUTH_CRYPTO_IF_H
#define THERMOSEAL_AUTH_CRYPTO_IF_H

/**
 * @file auth_crypto_if.h
 * @brief Hardware/software cryptographic abstraction interface for ThermoSeal.
 */

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define TS_AUTH_DIGEST_SIZE 32u
#define TS_AUTH_TAG_SIZE    32u

/**
 * @brief Cryptographic backend vtable.
 *
 * Ownership: Caller owns `ctx` lifetime. All output buffers are caller-provided.
 * Return convention: `hmac_sha256` and `sha256` return 0 on success, < 0 on error.
 * `ct_equal` returns 1 if equal, 0 if unequal, < 0 on internal error.
 */
typedef struct {
    int (*hmac_sha256)(void *ctx,
                       const uint8_t *key, size_t key_len,
                       const uint8_t *data, size_t data_len,
                       uint8_t out_tag[TS_AUTH_TAG_SIZE]);
    int (*sha256)(void *ctx,
                  const uint8_t *data, size_t data_len,
                  uint8_t out_hash[TS_AUTH_DIGEST_SIZE]);
    int (*ct_equal)(void *ctx,
                    const uint8_t *a, const uint8_t *b, size_t len);
    void (*zeroize)(void *ptr, size_t len);
    void *ctx;
} ts_crypto_if_t;

#ifdef __cplusplus
}
#endif

#endif /* THERMOSEAL_AUTH_CRYPTO_IF_H */
