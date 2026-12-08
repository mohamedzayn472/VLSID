#include "mock_platform.h"
#include <string.h>

static uint64_t next_u64(ts_mock_random_ctx_t *m) {
    uint64_t x = m->state;
    x ^= x >> 12;
    x ^= x << 25;
    x ^= x >> 27;
    m->state = x;
    return x * 0x2545F4914F6CDD1DULL;
}

static int mock_get_bytes(void *ctx, uint8_t *out, size_t len) {
    ts_mock_random_ctx_t *m = (ts_mock_random_ctx_t *)ctx;
    if (!m || !out || len == 0u || m->fail_get_bytes) {
        return -1;
    }
    m->call_count += 1u;
    if (m->force_zero_bytes) {
        memset(out, 0, len);
        return 0;
    }
    size_t i = 0u;
    while (i < len) {
        uint64_t r = next_u64(m);
        for (size_t b = 0u; b < 8u && i < len; ++b, ++i) {
            out[i] = (uint8_t)(r >> (8u * b));
        }
    }
    return 0;
}

void ts_mock_random_init(ts_random_if_t *iface, ts_mock_random_ctx_t *ctx, uint64_t seed) {
    if (!iface || !ctx) {
        return;
    }
    memset(ctx, 0, sizeof *ctx);
    ctx->state = (seed != 0ULL) ? seed : 0x9E3779B97F4A7C15ULL;
    iface->get_bytes = mock_get_bytes;
    iface->ctx = ctx;
}
