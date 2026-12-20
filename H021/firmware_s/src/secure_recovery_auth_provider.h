#ifndef THERMOSEAL_SECURE_RECOVERY_AUTH_PROVIDER_H
#define THERMOSEAL_SECURE_RECOVERY_AUTH_PROVIDER_H

#include "secure_recovery_consume.h"
#include "secure_hmac_sha256.h"
#include <stdbool.h>
#include <stdint.h>

/* Supplied by external build-time key provider object (outside Git). */
bool thermoseal_key_get_rec(uint8_t out[THERMOSEAL_SHA256_BYTES]);

#endif
