#include "sensor_lifecycle.h"
#include "hmac_sha256.h"
#include <string.h>

/* Active lifecycle context bound during one-time sensor_lifecycle_init() so
 * ts_platform callbacks can access committed boot_id and active key without
 * performing any Flash I/O during repeated captures. */
static sensor_lifecycle_t *g_active_lc = NULL;
static sensor_lifecycle_hw_t g_active_hw;

static int lc_reserve_boot_cb(uint32_t *out_boot) {
    if (!g_active_lc || !g_active_lc->auth.signing_enabled || g_active_lc->auth.boot_id == 0U) {
        return 0;
    }
    *out_boot = g_active_lc->auth.boot_id;
    return 1;
}

static int lc_acquire_cb(uint32_t challenge, uint32_t interval_us, ts_sample *samples, uint16_t count) {
    if (!g_active_hw.acquire) return 0;
    return g_active_hw.acquire(challenge, interval_us, samples, count);
}

static int lc_tag_cb(const uint8_t *payload, size_t len, uint8_t tag[TS_TAG_SIZE]) {
    if (!g_active_lc || !g_active_lc->auth.signing_enabled) return 0;
    ts_hmac_sha256(g_active_lc->auth.key, 32U, payload, len, tag);
    return 1;
}

static void lc_alarm_cb(int active) {
    if (g_active_hw.alarm) {
        g_active_hw.alarm(active);
    }
}

ts_gw_status sensor_lifecycle_init(sensor_lifecycle_t *lc,
                                   const sensor_flash_hal_t *hal,
                                   int allow_blank_genesis,
                                   int allow_public_fixture_key,
                                   const sensor_lifecycle_hw_t *hw,
                                   const ts_fit_config *fit,
                                   const ts_enrollment *enroll,
                                   ts_ns_range_ok_fn ns_check,
                                   sensor_store_err_t *out_store_err) {
    if (!lc || !hal || !hw || !fit) {
        if (out_store_err) *out_store_err = SENSOR_STORE_ERR_INVALID_ARG;
        return TS_GW_ERR_STATE;
    }
    ts_crypto_zeroize(lc, sizeof(*lc));
    g_active_lc = NULL;
    memset(&g_active_hw, 0, sizeof(g_active_hw));

    sensor_store_err_t err = sensor_startup_prepare(hal, allow_blank_genesis,
                                                    allow_public_fixture_key, &lc->auth);
    if (out_store_err) *out_store_err = err;
    if (err != SENSOR_STORE_OK || !lc->auth.signing_enabled) {
        sensor_auth_scrub(&lc->auth);
        return TS_GW_ERR_STATE;
    }

    g_active_lc = lc;
    g_active_hw = *hw;

    ts_platform io = {
        lc_reserve_boot_cb,
        NULL,
        lc_acquire_cb,
        lc_tag_cb,
        lc_alarm_cb
    };
    ts_gw_status st = ts_gw_init(&lc->gw, lc->auth.device_id, &io, fit, enroll, ns_check);
    if (st != TS_GW_OK) {
        sensor_lifecycle_scrub(lc);
        return st;
    }
    lc->initialized = 1;
    return TS_GW_OK;
}

ts_gw_status sensor_lifecycle_capture(sensor_lifecycle_t *lc,
                                      uint32_t challenge,
                                      uint32_t interval_us,
                                      uint16_t count,
                                      uint8_t *ns_out,
                                      size_t ns_cap,
                                      size_t *ns_out_len) {
    if (!lc || !lc->initialized || !lc->auth.signing_enabled || g_active_lc != lc) {
        return TS_GW_ERR_STATE;
    }
    ts_gw_status st = ts_gw_run_probe_challenge(&lc->gw, challenge, interval_us, count);
    if (st != TS_GW_OK) {
        return st;
    }
    return ts_gw_copy_frame(&lc->gw, ns_out, ns_cap, ns_out_len);
}

void sensor_lifecycle_scrub(sensor_lifecycle_t *lc) {
    if (g_active_lc == lc) {
        g_active_lc = NULL;
        memset(&g_active_hw, 0, sizeof(g_active_hw));
    }
    if (lc) {
        sensor_auth_scrub(&lc->auth);
        ts_crypto_zeroize(&lc->gw, sizeof(lc->gw));
        lc->initialized = 0;
    }
}
