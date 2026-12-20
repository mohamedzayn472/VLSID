#include "window.h"
#include "window_f32_lut.h"
#include <math.h>

static uint32_t scaled_f(float value) {
    return (uint32_t)(value * 1000.0f + 0.5f);
}

static int pos_f(float x) {
    return isfinite(x) && x > 0.0f;
}

static float max_f(float a, float b) {
    return (a > b) ? a : b;
}

static void assess_f32(ts_window *w, const ts_enrollment *e, ts_health *health) {
    if (!e || !pos_f((float)e->distance_limit) || !pos_f((float)e->alarm_limit) ||
        !isfinite((float)e->allowance) || e->allowance < 0.0) {
        return;
    }
    const float features[3] = {
        (float)w->baseline_mohm * 0.001f,
        (float)w->gain_mohm_per_mw * 0.001f,
        (float)w->tau_ms * 0.001f
    };
    float distance2 = 0.0f, baseline_z = 0.0f;
    for (size_t i = 0; i < 3U; ++i) {
        float sp = (float)e->spread[i];
        float ct = (float)e->center[i];
        if (!pos_f(sp) || !isfinite(ct)) return;
        float z = (features[i] - ct) / sp;
        distance2 += z * z;
        if (i == 0U) baseline_z = z;
    }
    w->flags &= (uint8_t)~TS_UNENROLLED;
    float dlim = (float)e->distance_limit;
    if (distance2 > dlim * dlim) {
        w->flags |= TS_ID_MISMATCH;
        return;
    }
    float pos = max_f(0.0f, (float)health->positive + baseline_z - (float)e->allowance);
    float neg = max_f(0.0f, (float)health->negative - baseline_z - (float)e->allowance);
    health->positive = (double)pos;
    health->negative = (double)neg;
    if (max_f(pos, neg) >= (float)e->alarm_limit) {
        w->flags |= TS_DRIFT;
    }
}

void ts_analyze(ts_window *w, const ts_fit_config *c, const ts_enrollment *e, ts_health *health) {
    if (!w) return;
    w->flags = (w->flags & TS_SYNTHETIC) | TS_PROBE | TS_UNENROLLED | TS_POOR_FIT;
    w->baseline_mohm = w->gain_mohm_per_mw = w->tau_ms = 0U;
    if (!c || !health || w->count < 4U || w->count > TS_MAX_SAMPLES || !w->interval_us) return;
    float ref_v = (float)c->reference_v;
    float r_series = (float)c->resistor_ohm;
    float rms_lim = (float)c->rms_limit_ohm;
    float min_exc = (float)c->min_excursion_ohm;
    if (!pos_f(ref_v) || !pos_f(r_series) || !pos_f(rms_lim) || !pos_f(min_exc)) return;

    for (unsigned i = 0U; i < w->count; ++i) {
        ts_sample s = w->samples[i];
        if (!ts_sample_valid(s)) {
            w->flags |= TS_DROPOUT;
            if (health->dropouts < UINT32_MAX) ++health->dropouts;
            return;
        }
    }

    float best = 1e30f, best_base = 0.0f, best_gain = 0.0f, best_tau = 0.0f, excursion = 0.0f;
    float dt = (float)w->interval_us * 1e-6f;
    float v_scale = ref_v / 4095.0f;

    for (unsigned k = 0U; k < 33U; ++k) {
        float tau = dt * K_TAU_RATIO[k];
        float alpha = K_ALPHA[k];
        float x = 0.0f, mean_x = 0.0f, mean_y = 0.0f, xx = 0.0f, xy = 0.0f, yy = 0.0f, xmax = 0.0f;
        for (unsigned i = 0U; i < w->count; ++i) {
            ts_sample s = w->samples[i];
            float r_i = ts_resistance_ohm(s, r_series);
            float volts = (float)s.adc * v_scale;
            float p_i = 1000.0f * volts * volts / r_i;

            float dx = x - mean_x;
            float dy = r_i - mean_y;
            float inv_n = 1.0f / (float)(i + 1U);
            mean_x += dx * inv_n;
            mean_y += dy * inv_n;
            xx += dx * (x - mean_x);
            xy += dx * (r_i - mean_y);
            yy += dy * (r_i - mean_y);
            xmax = max_f(xmax, x);
            x += alpha * (p_i - x);
        }
        if (xx <= 0.0f || xy >= 0.0f) continue;
        float gain = -xy / xx;
        float var = max_f(0.0f, yy + gain * xy) / (float)w->count;
        float rms = sqrtf(var);
        if (rms < best) {
            best = rms;
            best_gain = gain;
            best_base = mean_y + gain * mean_x;
            best_tau = tau;
            excursion = gain * xmax;
        }
    }
    if (best > rms_lim || excursion < min_exc ||
        !pos_f(best_base) || !pos_f(best_gain) || !pos_f(best_tau) ||
        max_f(max_f(best_base, best_gain), best_tau) > 4294967.0f) {
        return;
    }
    w->baseline_mohm = scaled_f(best_base);
    w->gain_mohm_per_mw = scaled_f(best_gain);
    w->tau_ms = scaled_f(best_tau);
    w->flags &= (uint8_t)~TS_POOR_FIT;
    assess_f32(w, e, health);
}

static void put16(uint8_t *p, uint16_t value) {
    p[0] = (uint8_t)value; p[1] = (uint8_t)(value >> 8);
}

static void put32(uint8_t *p, uint32_t value) {
    put16(p, (uint16_t)value); put16(p + 2, (uint16_t)(value >> 16));
}

size_t ts_encode(const ts_window *w, uint8_t *out, size_t capacity) {
    if (!w || !out || !w->count || w->count > TS_MAX_SAMPLES || !w->interval_us) return 0;
    size_t length = TS_HEADER_SIZE + TS_SAMPLE_SIZE * w->count;
    if (capacity < length || (w->flags & 0x80U)) return 0;
    for (unsigned i = 0U; i < w->count; ++i)
        if (w->samples[i].command > 4095U || w->samples[i].excitation > 4095U || w->samples[i].adc > 4095U) return 0;
    out[0] = 'T'; out[1] = 'S'; out[2] = 'W'; out[3] = '2';
    out[4] = 2U; out[5] = w->flags; put16(out + 6, w->count);
    put32(out + 8, w->device); put32(out + 12, w->boot);
    put32(out + 16, w->sequence); put32(out + 20, w->challenge);
    put32(out + 24, w->interval_us); put32(out + 28, w->baseline_mohm);
    put32(out + 32, w->gain_mohm_per_mw); put32(out + 36, w->tau_ms);
    for (unsigned i = 0U; i < w->count; ++i) {
        put16(out + TS_HEADER_SIZE + TS_SAMPLE_SIZE * i, w->samples[i].command);
        put16(out + TS_HEADER_SIZE + TS_SAMPLE_SIZE * i + 2U, w->samples[i].excitation);
        put16(out + TS_HEADER_SIZE + TS_SAMPLE_SIZE * i + 4U, w->samples[i].adc);
    }
    return length;
}
