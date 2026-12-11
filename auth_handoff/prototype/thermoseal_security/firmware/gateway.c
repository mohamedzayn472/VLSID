#include "gateway.h"
#include "hmac_sha256.h"
#include <string.h>

#if defined(__ARM_FEATURE_CMSE) && (__ARM_FEATURE_CMSE == 3U)
#include <arm_cmse.h>
static int default_cmse_ns_check(const void *ptr, size_t len, int write_access) {
    int flags = CMSE_NONSECURE | (write_access ? CMSE_MPU_READWRITE : CMSE_MPU_READ);
    return cmse_check_address_range((void *)ptr, len, flags) != NULL;
}
#endif

static int range_valid(const ts_gateway *gw, const void *ptr, size_t len, int write_access) {
    if (!gw || !gw->ns_check || !ptr || len == 0) return 0;
    uintptr_t addr = (uintptr_t)ptr;
    if (len > UINTPTR_MAX - addr) return 0;
    return gw->ns_check(ptr, len, write_access) != 0;
}

ts_gw_status ts_gw_init(ts_gateway *gw, uint32_t device, const ts_platform *io,
                        const ts_fit_config *config, const ts_enrollment *enrollment,
                        ts_ns_range_ok_fn ns_check) {
    if (!gw) return TS_GW_ERR_STATE;
    ts_crypto_zeroize(gw, sizeof *gw);
    if (!io || !config) return TS_GW_ERR_STATE;
#if defined(__ARM_FEATURE_CMSE) && (__ARM_FEATURE_CMSE == 3U)
    gw->ns_check = ns_check ? ns_check : default_cmse_ns_check;
#else
    if (!ns_check) return TS_GW_ERR_STATE;
    gw->ns_check = ns_check;
#endif
    gw->config = *config;
    if (enrollment) {
        gw->enrollment = *enrollment;
        gw->has_enrollment = 1;
    }
    if (!ts_start(&gw->capture, device, io)) {
        ts_crypto_zeroize(gw, sizeof *gw);
        return TS_GW_ERR_STATE;
    }
    return TS_GW_OK;
}

static ts_gw_status gw_run_probe_internal(ts_gateway *gw,
                                          int use_explicit_challenge,
                                          uint32_t challenge,
                                          uint32_t interval_us,
                                          uint16_t count) {
    if (!gw || !gw->capture.ready) return TS_GW_ERR_STATE;
    if (gw->busy) return TS_GW_ERR_BUSY;
    gw->busy = 1;
    gw->last_len = 0;
    ts_crypto_zeroize(gw->last_frame, sizeof gw->last_frame);
    const ts_enrollment *enr = gw->has_enrollment ? &gw->enrollment : NULL;
    size_t n = use_explicit_challenge
               ? ts_probe_challenge(&gw->capture, challenge, interval_us, count,
                                    &gw->config, enr, gw->last_frame, sizeof gw->last_frame)
               : ts_probe(&gw->capture, interval_us, count, &gw->config, enr,
                          gw->last_frame, sizeof gw->last_frame);
    gw->busy = 0;
    if (n == 0) {
        ts_crypto_zeroize(gw->last_frame, sizeof gw->last_frame);
        gw->last_len = 0;
        return TS_GW_ERR_CAPTURE;
    }
    gw->last_len = n;
    return TS_GW_OK;
}

ts_gw_status ts_gw_run_probe(ts_gateway *gw, uint32_t interval_us, uint16_t count) {
    return gw_run_probe_internal(gw, 0, 0u, interval_us, count);
}

ts_gw_status ts_gw_run_probe_challenge(ts_gateway *gw, uint32_t challenge,
                                       uint32_t interval_us, uint16_t count) {
    return gw_run_probe_internal(gw, 1, challenge, interval_us, count);
}

ts_gw_status ts_gw_copy_frame(ts_gateway *gw, uint8_t *ns_out, size_t capacity,
                              size_t *ns_out_len) {
    if (!gw || !gw->capture.ready || !gw->ns_check) return TS_GW_ERR_STATE;
    if (gw->busy) return TS_GW_ERR_BUSY;
    if (((uintptr_t)ns_out_len % sizeof *ns_out_len) != 0 ||
        !range_valid(gw, ns_out_len, sizeof *ns_out_len, 1)) {
        return TS_GW_ERR_BAD_PTR;
    }
    *ns_out_len = 0;
    if (!range_valid(gw, ns_out, capacity, 1)) {
        return TS_GW_ERR_BAD_PTR;
    }
    if (gw->last_len == 0) {
        return TS_GW_ERR_NO_FRAME;
    }
    if (capacity < gw->last_len) {
        return TS_GW_ERR_CAPACITY;
    }
    memcpy(ns_out, gw->last_frame, gw->last_len);
    *ns_out_len = gw->last_len;
    ts_crypto_zeroize(gw->last_frame, sizeof gw->last_frame);
    gw->last_len = 0;
    return TS_GW_OK;
}

size_t ts_gw_pending_length(const ts_gateway *gw) {
    if (!gw || !gw->capture.ready) return 0;
    return gw->last_len;
}
