#include "window.h"
#include <math.h>

static uint32_t scaled(double value) {
    return (uint32_t)(value * 1000.0 + 0.5);
}

static int positive(double x) {
    return isfinite(x) && x > 0;
}

static void assess(ts_window *w, const ts_enrollment *e, ts_health *health) {
    if (!e || !positive(e->distance_limit) || !positive(e->alarm_limit) ||
        !isfinite(e->allowance) || e->allowance < 0) return;
    const double features[] = {w->baseline_mohm / 1000.0,
        w->gain_mohm_per_mw / 1000.0, w->tau_ms / 1000.0};
    double distance2 = 0, baseline_z = 0;
    for (size_t i = 0; i < 3; ++i) {
        if (!positive(e->spread[i]) || !isfinite(e->center[i])) return;
        double z = (features[i] - e->center[i]) / e->spread[i];
        distance2 += z * z;
        if (i == 0) baseline_z = z;
    }
    w->flags &= (uint8_t)~TS_UNENROLLED;
    if (distance2 > e->distance_limit * e->distance_limit) {
        w->flags |= TS_ID_MISMATCH;
        /* Preserve the enrolled sensor's drift history across a rejected window. */
        return;
    }
    health->positive = fmax(0, health->positive + baseline_z - e->allowance);
    health->negative = fmax(0, health->negative - baseline_z - e->allowance);
    if (fmax(health->positive, health->negative) >= e->alarm_limit) w->flags |= TS_DRIFT;
}

void ts_analyze(ts_window *w, const ts_fit_config *c, const ts_enrollment *e, ts_health *health) {
    if (!w) return;
    w->flags = (w->flags & TS_SYNTHETIC) | TS_PROBE | TS_UNENROLLED | TS_POOR_FIT;
    w->baseline_mohm = w->gain_mohm_per_mw = w->tau_ms = 0;
    if (!c || !health || w->count < 4 || w->count > TS_MAX_SAMPLES ||
        !w->interval_us || !positive(c->reference_v) || !positive(c->resistor_ohm) ||
        !positive(c->rms_limit_ohm) || !positive(c->min_excursion_ohm)) return;
    double resistance[TS_MAX_SAMPLES], power[TS_MAX_SAMPLES];
    for (unsigned i = 0; i < w->count; ++i) {
        ts_sample s = w->samples[i];
        if (!s.adc || s.drive > 4095 || s.adc >= s.drive) {
            w->flags |= TS_DROPOUT;
            if (health->dropouts < UINT32_MAX) ++health->dropouts;
            return;
        }
        resistance[i] = c->resistor_ohm * s.adc / (s.drive - s.adc);
        double volts = s.adc * c->reference_v / 4095.0;
        power[i] = 1000.0 * volts * volts / resistance[i];
    }
    /* For each candidate tau, fit R = baseline - gain * filtered power.
       Online covariance keeps the small signal separate from the DC offset. */
    double best = HUGE_VAL, best_base = 0, best_gain = 0, best_tau = 0, excursion = 0;
    double dt = w->interval_us / 1000000.0;
    for (unsigned k = 0; k < 33; ++k) {
        double tau = dt * pow(2.0, k / 4.0 - 1.0);
        double alpha = -expm1(-dt / tau);
        double x = 0, mean_x = 0, mean_y = 0, xx = 0, xy = 0, yy = 0, xmax = 0;
        for (unsigned i = 0; i < w->count; ++i) {
            double dx = x - mean_x, dy = resistance[i] - mean_y;
            mean_x += dx / (i + 1); mean_y += dy / (i + 1);
            xx += dx * (x - mean_x); xy += dx * (resistance[i] - mean_y);
            yy += dy * (resistance[i] - mean_y);
            xmax = fmax(xmax, x);
            x += alpha * (power[i] - x);
        }
        if (xx <= 0 || xy >= 0) continue;
        double gain = -xy / xx;
        double rms = sqrt(fmax(0, yy + gain * xy) / w->count);
        if (rms < best) {
            best = rms; best_gain = gain; best_base = mean_y + gain * mean_x;
            best_tau = tau; excursion = gain * xmax;
        }
    }
    if (best > c->rms_limit_ohm || excursion < c->min_excursion_ohm ||
        !positive(best_base) || !positive(best_gain) || !positive(best_tau) ||
        fmax(fmax(best_base, best_gain), best_tau) > 4294967.0) return;
    w->baseline_mohm = scaled(best_base);
    w->gain_mohm_per_mw = scaled(best_gain);
    w->tau_ms = scaled(best_tau);
    w->flags &= (uint8_t)~TS_POOR_FIT;
    assess(w, e, health);
}

static void put16(uint8_t *p, uint16_t value) {
    p[0] = (uint8_t)value; p[1] = (uint8_t)(value >> 8);
}

static void put32(uint8_t *p, uint32_t value) {
    put16(p, (uint16_t)value); put16(p + 2, (uint16_t)(value >> 16));
}

size_t ts_encode(const ts_window *w, uint8_t *out, size_t capacity) {
    if (!w || !out || !w->count || w->count > TS_MAX_SAMPLES || !w->interval_us) return 0;
    size_t length = TS_HEADER_SIZE + 4u * w->count;
    if (capacity < length || (w->flags & 0x80u)) return 0;
    for (unsigned i = 0; i < w->count; ++i)
        if (w->samples[i].drive > 4095 || w->samples[i].adc > 4095) return 0;
    out[0] = 'T'; out[1] = 'S'; out[2] = 'W'; out[3] = '1';
    out[4] = 1; out[5] = w->flags; put16(out + 6, w->count);
    put32(out + 8, w->device); put32(out + 12, w->boot);
    put32(out + 16, w->sequence); put32(out + 20, w->challenge);
    put32(out + 24, w->interval_us); put32(out + 28, w->baseline_mohm);
    put32(out + 32, w->gain_mohm_per_mw); put32(out + 36, w->tau_ms);
    for (unsigned i = 0; i < w->count; ++i) {
        put16(out + TS_HEADER_SIZE + 4u*i, w->samples[i].drive);
        put16(out + TS_HEADER_SIZE + 4u*i + 2, w->samples[i].adc);
    }
    return length;
}
