#include "mock_platform.h"
#include <string.h>

static int find_slot(const ts_mock_storage_ctx_t *m, uint32_t device_id, uint8_t synthetic) {
    for (size_t i = 0u; i < TS_MOCK_MAX_RECORDS; ++i) {
        if (m->record_used[i] &&
            m->records[i].device_id == device_id &&
            m->records[i].synthetic == synthetic) {
            return (int)i;
        }
    }
    return -1;
}

static int mock_load_freshness(void *ctx,
                               uint32_t device_id,
                               uint8_t synthetic,
                               ts_freshness_record_t *out_rec,
                               int *out_found) {
    ts_mock_storage_ctx_t *m = (ts_mock_storage_ctx_t *)ctx;
    if (!m || !out_rec || !out_found || m->fail_load_freshness) {
        return -1;
    }
    int idx = find_slot(m, device_id, synthetic);
    if (idx < 0) {
        memset(out_rec, 0, sizeof *out_rec);
        *out_found = 0;
        return 0;
    }
    *out_rec = m->records[idx];
    *out_found = 1;
    return 0;
}

static int mock_save_freshness(void *ctx, const ts_freshness_record_t *rec) {
    ts_mock_storage_ctx_t *m = (ts_mock_storage_ctx_t *)ctx;
    if (!m || !rec || m->fail_save_freshness) {
        return -1;
    }
    int idx = find_slot(m, rec->device_id, rec->synthetic);
    if (idx >= 0) {
        if (m->enforce_generation_monotonic &&
            rec->record_generation <= m->records[idx].record_generation) {
            return -1;
        }
        m->records[idx] = *rec;
        return 0;
    }
    for (size_t i = 0u; i < TS_MOCK_MAX_RECORDS; ++i) {
        if (!m->record_used[i]) {
            m->record_used[i] = 1u;
            m->records[i] = *rec;
            return 0;
        }
    }
    return -1;
}

static int mock_load_controller_epoch(void *ctx, uint64_t *out_epoch, int *out_found) {
    ts_mock_storage_ctx_t *m = (ts_mock_storage_ctx_t *)ctx;
    if (!m || !out_epoch || !out_found || m->fail_epoch) {
        return -1;
    }
    *out_found = m->has_epoch;
    *out_epoch = m->has_epoch ? m->controller_epoch : 0u;
    return 0;
}

static int mock_increment_controller_epoch(void *ctx, uint64_t *out_new_epoch) {
    ts_mock_storage_ctx_t *m = (ts_mock_storage_ctx_t *)ctx;
    if (!m || !out_new_epoch || m->fail_epoch || m->controller_epoch == UINT64_MAX) {
        return -1;
    }
    m->controller_epoch += 1u;
    m->has_epoch = 1;
    *out_new_epoch = m->controller_epoch;
    return 0;
}

void ts_mock_storage_init(ts_storage_if_t *iface, ts_mock_storage_ctx_t *ctx) {
    if (!iface || !ctx) {
        return;
    }
    memset(ctx, 0, sizeof *ctx);
    ctx->enforce_generation_monotonic = 1;
    iface->load_freshness = mock_load_freshness;
    iface->save_freshness = mock_save_freshness;
    iface->load_controller_epoch = mock_load_controller_epoch;
    iface->increment_controller_epoch = mock_increment_controller_epoch;
    iface->ctx = ctx;
}
