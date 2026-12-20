#ifndef THERMOSEAL_SECURE_HMAC_SHA256_H
#define THERMOSEAL_SECURE_HMAC_SHA256_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define THERMOSEAL_SHA256_BYTES (32U)

void thermoseal_sha256(
    const uint8_t * data,
    size_t length,
    uint8_t out_digest[THERMOSEAL_SHA256_BYTES]);

void thermoseal_hmac_sha256(
    const uint8_t * key,
    size_t key_length,
    const uint8_t * data,
    size_t data_length,
    uint8_t out_mac[THERMOSEAL_SHA256_BYTES]);

bool thermoseal_ct_equal(
    const uint8_t * a,
    const uint8_t * b,
    size_t length);

#endif
