#include "mock_platform.h"
#include <string.h>

static int mock_now_ms(void *ctx, uint64_t *out_ms) {
    ts_mock_timer_ctx_t *m = (ts_mock_timer_ctx_t *)ctx;
    if (!m || !out_ms || m->fail_now_ms) {
        return -1;
    }
    *out_ms = m->current_ms;
    return 0;
}

void ts_mock_timer_init(ts_timer_if_t *iface, ts_mock_timer_ctx_t *ctx, uint64_t initial_ms) {
    if (!iface || !ctx) {
        return;
    }
    memset(ctx, 0, sizeof *ctx);
    ctx->current_ms = initial_ms;
    iface->now_ms = mock_now_ms;
    iface->ctx = ctx;
}

void ts_mock_timer_advance(ts_mock_timer_ctx_t *ctx, uint64_t delta_ms) {
    if (!ctx) {
        return;
    }
    ctx->current_ms += delta_ms;
}
