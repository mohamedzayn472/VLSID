#include "mock_platform.h"
#include "../firmware/hmac_sha256.h"
#include <string.h>

static int mock_hmac_sha256(void *ctx,
                            const uint8_t *key, size_t key_len,
                            const uint8_t *data, size_t data_len,
                            uint8_t out_tag[TS_AUTH_TAG_SIZE]) {
    ts_mock_crypto_ctx_t *m = (ts_mock_crypto_ctx_t *)ctx;
    if (!m || m->fail_hmac || !key || !data || !out_tag) {
        return -1;
    }
    ts_hmac_sha256(key, key_len, data, data_len, out_tag);
    return 0;
}

static int mock_sha256(void *ctx,
                       const uint8_t *data, size_t data_len,
                       uint8_t out_hash[TS_AUTH_DIGEST_SIZE]) {
    ts_mock_crypto_ctx_t *m = (ts_mock_crypto_ctx_t *)ctx;
    if (!m || m->fail_sha256 || !out_hash) {
        return -1;
    }
    ts_sha256(data, data_len, out_hash);
    return 0;
}

static int mock_ct_equal(void *ctx,
                         const uint8_t *a, const uint8_t *b, size_t len) {
    ts_mock_crypto_ctx_t *m = (ts_mock_crypto_ctx_t *)ctx;
    if (!m || m->fail_ct_equal) {
        return -1;
    }
    return ts_ct_equal(a, b, len);
}

void ts_mock_crypto_init(ts_crypto_if_t *iface, ts_mock_crypto_ctx_t *ctx) {
    if (!iface || !ctx) {
        return;
    }
    memset(ctx, 0, sizeof *ctx);
    iface->hmac_sha256 = mock_hmac_sha256;
    iface->sha256 = mock_sha256;
    iface->ct_equal = mock_ct_equal;
    iface->zeroize = ts_crypto_zeroize;
    iface->ctx = ctx;
}
