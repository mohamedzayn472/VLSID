#ifndef THERMOSEAL_HMAC_SHA256_H
#define THERMOSEAL_HMAC_SHA256_H

#include <stddef.h>
#include <stdint.h>

#define TS_SHA256_SIZE 32u

/* Scrub sensitive memory in a way the compiler cannot optimize away. */
void ts_crypto_zeroize(void *ptr, size_t len);

/* Compute FIPS 180-4 SHA-256 over data[0..len-1]. */
void ts_sha256(const uint8_t *data, size_t len, uint8_t out[TS_SHA256_SIZE]);

/* Compute RFC 2104 HMAC-SHA-256 with key[0..key_len-1] over data[0..len-1]. */
void ts_hmac_sha256(const uint8_t *key, size_t key_len,
                    const uint8_t *data, size_t len,
                    uint8_t out[TS_SHA256_SIZE]);

/* Constant-time byte comparison. Returns 1 if equal, 0 otherwise. */
int ts_ct_equal(const uint8_t *a, const uint8_t *b, size_t len);

#endif
