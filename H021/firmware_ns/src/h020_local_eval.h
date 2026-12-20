#ifndef H020_LOCAL_EVAL_H
#define H020_LOCAL_EVAL_H

#include <stdint.h>
#include <stddef.h>
#include "volatile_wire.h"

#define H020_R_SERIES_OHM       4720U
#define H020_DEFAULT_AMBIENT_MC 25000
#define H020_TAIL_WINDOW        16U
#define H020_WARN_DELTA_MC      3000
#define H020_ALARM_DELTA_MC     8000
#define H020_MOISTURE_WARN_MRH  75000U

enum {
    H020_VERDICT_NORMAL = 0,
    H020_VERDICT_MOISTURE_WARN = 1,
    H020_VERDICT_THERMAL_WARN = 2,
    H020_VERDICT_ALARM = 3,
    H020_VERDICT_SENSOR_FAULT = 4
};

typedef struct {
    uint32_t r_ntc_ohm;
    int32_t  ntc_mc;
    int32_t  ambient_mc;
    int32_t  delta_mc;
    uint16_t valid_samples;
    uint16_t flags;
    uint8_t  verdict;
} h020_eval_result;

/* 17-point LUT (34 B): R25 = 5000 ohm, Beta = 3950 K, 0 C .. 80 C (5000 mC step). */
static const uint16_t g_h020_ntc_lut[17] = {
    16810U, 12962U, 10087U, 7919U, 6268U, 5000U, 4019U, 3253U, 2651U, 2174U, 1794U, 1489U, 1243U, 1043U, 880U, 746U, 635U
};

static inline int32_t h020_r_to_temp_mc(uint32_t r_ohm) {
    if (r_ohm >= g_h020_ntc_lut[0]) {
        return 0;
    }
    for (unsigned i = 0U; i < 16U; i++) {
        uint32_t r_hi = g_h020_ntc_lut[i];
        uint32_t r_lo = g_h020_ntc_lut[i + 1U];
        if (r_ohm >= r_lo) {
            uint32_t span = r_hi - r_lo;
            int32_t t0 = (int32_t)(i * 5000U);
            return t0 + ((int32_t)(r_hi - r_ohm) * 5000) / (int32_t)(span ? span : 1U);
        }
    }
    return 80000;
}

static inline uint16_t h020_u16_le(const uint8_t *p) {
    return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
}

static inline int h020_eval_samples_body(const uint8_t *samples,
                                         uint16_t count,
                                         uint16_t alarm_flags,
                                         int env_valid, int32_t ambient_mc, uint32_t rh_mrh,
                                         h020_eval_result *out) {
    unsigned start = (count > H020_TAIL_WINDOW) ? (unsigned)(count - H020_TAIL_WINDOW) : 0U;
    uint32_t a0_sum = 0U, a1_sum = 0U;
    uint16_t valid = 0U;
    for (unsigned i = start; i < (unsigned)count; i++) {
        const uint8_t *sp = samples + i * 6U;
        uint16_t a0 = h020_u16_le(sp + 2U);
        uint16_t a1 = h020_u16_le(sp + 4U);
        if (a0 < 4095U && a1 > 0U && a1 < a0) {
            a0_sum += a0;
            a1_sum += a1;
            valid++;
        }
    }
    out->flags = alarm_flags;
    out->valid_samples = valid;
    out->ambient_mc = env_valid ? ambient_mc : H020_DEFAULT_AMBIENT_MC;
    if (valid == 0U || a0_sum <= a1_sum) {
        out->r_ntc_ohm = 0U;
        out->ntc_mc = 0;
        out->delta_mc = 0;
        out->verdict = H020_VERDICT_SENSOR_FAULT;
        return -2;
    }
    uint32_t denom = a0_sum - a1_sum;
    out->r_ntc_ohm = ((uint32_t)H020_R_SERIES_OHM * a1_sum + (denom / 2U)) / denom;
    out->ntc_mc = h020_r_to_temp_mc(out->r_ntc_ohm);
    out->delta_mc = out->ntc_mc - out->ambient_mc;
    int32_t abs_d = (out->delta_mc < 0) ? -out->delta_mc : out->delta_mc;
    if (alarm_flags != 0U || abs_d >= H020_ALARM_DELTA_MC) {
        out->verdict = H020_VERDICT_ALARM;
    } else if (abs_d >= H020_WARN_DELTA_MC) {
        out->verdict = H020_VERDICT_THERMAL_WARN;
    } else if (env_valid && rh_mrh >= H020_MOISTURE_WARN_MRH) {
        out->verdict = H020_VERDICT_MOISTURE_WARN;
    } else {
        out->verdict = H020_VERDICT_NORMAL;
    }
    return 0;
}

static inline int h020_eval_tsu1_body(const uint8_t *tsu1,
                                      int env_valid, int32_t ambient_mc, uint32_t rh_mrh,
                                      h020_eval_result *out) {
    uint16_t count = h020_u16_le(tsu1 + 16U);
    uint16_t flags = h020_u16_le(tsu1 + 18U);
    return h020_eval_samples_body(tsu1 + TSU_HEADER, count, flags, env_valid, ambient_mc, rh_mrh, out);
}

static inline int h020_eval_tsu1(const uint8_t *tsu1, size_t len,
                                 int env_valid, int32_t ambient_mc, uint32_t rh_mrh,
                                 h020_eval_result *out) {
    if (!tsu1 || !out || len < TSU_HEADER ||
        tsu1[0] != 'T' || tsu1[1] != 'S' || tsu1[2] != 'U' || tsu1[3] != '1') {
        return -1;
    }
    uint16_t count = h020_u16_le(tsu1 + 16U);
    if (count == 0U || len < (size_t)TSU_HEADER + (size_t)count * 6U) {
        return -1;
    }
    return h020_eval_tsu1_body(tsu1, env_valid, ambient_mc, rh_mrh, out);
}

#endif
