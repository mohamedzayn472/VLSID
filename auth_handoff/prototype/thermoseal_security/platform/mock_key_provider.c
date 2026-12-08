#include "mock_platform.h"
#include "../firmware/hmac_sha256.h"
#include <string.h>

static int find_key_slot(const ts_mock_key_provider_ctx_t *m, uint32_t device_id) {
    for (size_t i = 0u; i < TS_MOCK_MAX_SENSORS; ++i) {
        if (m->slots[i].in_use && m->slots[i].device_id == device_id) {
            return (int)i;
        }
    }
    return -1;
}

static int mock_get_key(void *ctx,
                        uint32_t device_id,
                        uint8_t out_key[TS_KEY_SIZE_BYTES],
                        uint32_t *out_key_version,
                        int *out_revoked) {
    ts_mock_key_provider_ctx_t *m = (ts_mock_key_provider_ctx_t *)ctx;
    if (!m || !out_key || !out_key_version || !out_revoked || m->fail_get_key) {
        return -1;
    }
    int idx = find_key_slot(m, device_id);
    if (idx < 0) {
        return -2;
    }
    memcpy(out_key, m->slots[idx].key, TS_KEY_SIZE_BYTES);
    *out_key_version = m->slots[idx].key_version;
    *out_revoked = m->slots[idx].revoked;
    return 0;
}

static int mock_set_key(void *ctx,
                        uint32_t device_id,
                        const uint8_t key[TS_KEY_SIZE_BYTES],
                        uint32_t key_version) {
    ts_mock_key_provider_ctx_t *m = (ts_mock_key_provider_ctx_t *)ctx;
    if (!m || !key || device_id == 0u || key_version == 0u) {
        return -1;
    }
    int idx = find_key_slot(m, device_id);
    if (idx >= 0) {
        memcpy(m->slots[idx].key, key, TS_KEY_SIZE_BYTES);
        m->slots[idx].key_version = key_version;
        m->slots[idx].revoked = 0;
        return 0;
    }
    for (size_t i = 0u; i < TS_MOCK_MAX_SENSORS; ++i) {
        if (!m->slots[i].in_use) {
            m->slots[i].in_use = 1;
            m->slots[i].device_id = device_id;
            memcpy(m->slots[i].key, key, TS_KEY_SIZE_BYTES);
            m->slots[i].key_version = key_version;
            m->slots[i].revoked = 0;
            return 0;
        }
    }
    return -1;
}

static int mock_revoke_key(void *ctx, uint32_t device_id) {
    ts_mock_key_provider_ctx_t *m = (ts_mock_key_provider_ctx_t *)ctx;
    if (!m || device_id == 0u) {
        return -1;
    }
    int idx = find_key_slot(m, device_id);
    if (idx < 0) {
        return -2;
    }
    m->slots[idx].revoked = 1;
    ts_crypto_zeroize(m->slots[idx].key, TS_KEY_SIZE_BYTES);
    return 0;
}

void ts_mock_key_provider_init(ts_key_provider_if_t *iface, ts_mock_key_provider_ctx_t *ctx) {
    if (!iface || !ctx) {
        return;
    }
    memset(ctx, 0, sizeof *ctx);
    iface->get_key = mock_get_key;
    iface->set_key = mock_set_key;
    iface->revoke_key = mock_revoke_key;
    iface->ctx = ctx;
}

void ts_mock_key_provider_scrub(ts_mock_key_provider_ctx_t *ctx) {
    if (!ctx) {
        return;
    }
    ts_crypto_zeroize(ctx, sizeof *ctx);
}
