#include "key_manager.h"
#include <string.h>

static const uint8_t PUBLIC_FIXTURE_KEY[TS_KEY_SIZE_BYTES] = {
    0x00u, 0x01u, 0x02u, 0x03u, 0x04u, 0x05u, 0x06u, 0x07u,
    0x08u, 0x09u, 0x0au, 0x0bu, 0x0cu, 0x0du, 0x0eu, 0x0fu,
    0x10u, 0x11u, 0x12u, 0x13u, 0x14u, 0x15u, 0x16u, 0x17u,
    0x18u, 0x19u, 0x1au, 0x1bu, 0x1cu, 0x1du, 0x1eu, 0x1fu
};

static void fallback_zeroize(void *ptr, size_t len) {
    if (!ptr) {
        return;
    }
    volatile uint8_t *p = (volatile uint8_t *)ptr;
    while (len--) {
        *p++ = 0u;
    }
}

static int is_all_zero_ct(const uint8_t *buf, size_t len) {
    uint8_t acc = 0u;
    for (size_t i = 0u; i < len; ++i) {
        acc |= buf[i];
    }
    return acc == 0u;
}

int ts_km_is_public_fixture_key(const uint8_t key[TS_KEY_SIZE_BYTES]) {
    if (!key) {
        return 0;
    }
    uint8_t diff = 0u;
    for (size_t i = 0u; i < TS_KEY_SIZE_BYTES; ++i) {
        diff |= (uint8_t)(key[i] ^ PUBLIC_FIXTURE_KEY[i]);
    }
    return diff == 0u;
}

void ts_km_scrub_key(const ts_key_manager_t *km, void *key, size_t len) {
    if (!key || len == 0u) {
        return;
    }
    if (km && km->crypto && km->crypto->zeroize) {
        km->crypto->zeroize(key, len);
    } else {
        fallback_zeroize(key, len);
    }
}

ts_auth_err_t ts_km_init(ts_key_manager_t *km,
                         const ts_key_provider_if_t *provider,
                         const ts_crypto_if_t *crypto,
                         uint8_t allow_synthetic_fixture_key) {
    if (!km || !provider || !provider->get_key || !crypto || !crypto->zeroize) {
        return TS_AUTH_ERR_INVALID_ARG;
    }
    km->provider = provider;
    km->crypto = crypto;
    km->allow_synthetic_fixture_key = (uint8_t)(allow_synthetic_fixture_key != 0u ? 1u : 0u);
    return TS_AUTH_OK;
}

ts_auth_err_t ts_km_get_sensor_key(const ts_key_manager_t *km,
                                   uint32_t device_id,
                                   uint8_t is_synthetic_frame,
                                   uint8_t out_key[TS_KEY_SIZE_BYTES],
                                   uint32_t *out_key_version) {
    if (!km || !km->provider || !km->provider->get_key || !out_key) {
        return TS_AUTH_ERR_INVALID_ARG;
    }
    if (device_id == 0u) {
        ts_km_scrub_key(km, out_key, TS_KEY_SIZE_BYTES);
        return TS_AUTH_ERR_INVALID_SENSOR_ID;
    }

    uint32_t key_ver = 0u;
    int revoked = 0;
    int rc = km->provider->get_key(km->provider->ctx, device_id, out_key, &key_ver, &revoked);
    if (rc == -2) {
        ts_km_scrub_key(km, out_key, TS_KEY_SIZE_BYTES);
        return TS_AUTH_ERR_UNKNOWN_SENSOR;
    }
    if (rc != 0 || revoked != 0 || key_ver == 0u || is_all_zero_ct(out_key, TS_KEY_SIZE_BYTES)) {
        ts_km_scrub_key(km, out_key, TS_KEY_SIZE_BYTES);
        return TS_AUTH_ERR_KEY_INVALID;
    }

    if (ts_km_is_public_fixture_key(out_key)) {
        if (!km->allow_synthetic_fixture_key || !is_synthetic_frame) {
            ts_km_scrub_key(km, out_key, TS_KEY_SIZE_BYTES);
            return TS_AUTH_ERR_KEY_INVALID;
        }
    }

    if (out_key_version) {
        *out_key_version = key_ver;
    }
    return TS_AUTH_OK;
}

ts_auth_err_t ts_km_validate_sensor(const ts_key_manager_t *km, uint32_t device_id) {
    if (!km) {
        return TS_AUTH_ERR_INVALID_ARG;
    }
    uint8_t tmp_key[TS_KEY_SIZE_BYTES];
    ts_auth_err_t err = ts_km_get_sensor_key(
        km, device_id, km->allow_synthetic_fixture_key, tmp_key, NULL);
    ts_km_scrub_key(km, tmp_key, sizeof tmp_key);
    return err;
}

ts_auth_err_t ts_km_provision_key(const ts_key_manager_t *km,
                                  uint32_t device_id,
                                  const uint8_t *key,
                                  size_t key_len,
                                  uint32_t key_version) {
    if (!km || !km->provider || !key || key_len != TS_KEY_SIZE_BYTES || key_version == 0u) {
        return TS_AUTH_ERR_INVALID_ARG;
    }
    if (device_id == 0u) {
        return TS_AUTH_ERR_INVALID_SENSOR_ID;
    }
    if (!km->provider->set_key) {
        return TS_AUTH_ERR_INTERNAL;
    }
    if (is_all_zero_ct(key, TS_KEY_SIZE_BYTES)) {
        return TS_AUTH_ERR_KEY_INVALID;
    }
    if (!km->allow_synthetic_fixture_key && ts_km_is_public_fixture_key(key)) {
        return TS_AUTH_ERR_KEY_INVALID;
    }
    int rc = km->provider->set_key(km->provider->ctx, device_id, key, key_version);
    return (rc == 0) ? TS_AUTH_OK : TS_AUTH_ERR_KEY_INVALID;
}

ts_auth_err_t ts_km_revoke_key(const ts_key_manager_t *km, uint32_t device_id) {
    if (!km || !km->provider) {
        return TS_AUTH_ERR_INVALID_ARG;
    }
    if (device_id == 0u) {
        return TS_AUTH_ERR_INVALID_SENSOR_ID;
    }
    if (!km->provider->revoke_key) {
        return TS_AUTH_ERR_INTERNAL;
    }
    int rc = km->provider->revoke_key(km->provider->ctx, device_id);
    if (rc == -2) {
        return TS_AUTH_ERR_UNKNOWN_SENSOR;
    }
    return (rc == 0) ? TS_AUTH_OK : TS_AUTH_ERR_KEY_INVALID;
}
