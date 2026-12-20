#ifndef THERMOSEAL_WINDOW_H
#define THERMOSEAL_WINDOW_H
#include <stddef.h>
#include <stdint.h>

#define TS_MAX_SAMPLES 96u
#define TS_SAMPLE_SIZE 6u
#define TS_HEADER_SIZE 40u
#define TS_MAX_PAYLOAD (TS_HEADER_SIZE + TS_SAMPLE_SIZE * TS_MAX_SAMPLES)
enum ts_flags {
    TS_PROBE = 1, TS_POOR_FIT = 2, TS_DRIFT = 4, TS_DROPOUT = 8,
    TS_ID_MISMATCH = 16, TS_UNENROLLED = 32, TS_SYNTHETIC = 64
};

typedef struct {
    uint16_t command, excitation, adc;
} ts_sample;

/* TSW2: command is authenticated separately from the measured divider. */
static inline int ts_sample_valid(ts_sample s) {
    return s.command <= 4095U && s.excitation < 4095U &&
           s.adc > 0U && s.adc < s.excitation;
}
/* Caller must validate the sample before evaluating the ratio. */
static inline float ts_resistance_ohm(ts_sample s, float series) {
    return series * (float)s.adc / (float)(s.excitation - s.adc);
}

typedef struct {
    uint32_t device, boot, sequence, challenge, interval_us;
    uint32_t baseline_mohm, gain_mohm_per_mw, tau_ms;
    uint16_t count;
    uint8_t flags;
    ts_sample samples[TS_MAX_SAMPLES];
} ts_window;

typedef struct {
    double resistor_ohm, reference_v, rms_limit_ohm, min_excursion_ohm;
} ts_fit_config;

typedef struct {
    double center[3], spread[3], distance_limit, allowance, alarm_limit;
} ts_enrollment;

typedef struct {
    double positive, negative;
    uint32_t dropouts;
} ts_health;

/* Analyze a fresh probe. The caller supplies the origin, counts and samples.
   The reference model assumes equilibrium before the first excitation. */
void ts_analyze(ts_window *w, const ts_fit_config *config,
                const ts_enrollment *enrollment, ts_health *health);
size_t ts_encode(const ts_window *w, uint8_t *out, size_t capacity);
#endif
