#ifndef THERMOSEAL_FAULT_DETECTION_H
#define THERMOSEAL_FAULT_DETECTION_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Portable C11 sensor monitor. Temperatures are signed milli-degrees Celsius.
 * Timestamps are monotonic milliseconds; wraparound is supported for intervals
 * shorter than 2^31 ms. No heap allocation, OS, FSP, or hardware dependencies.
 */

#define TS_FD_CONFIG_VERSION 1u

typedef enum {
    TS_FD_SEVERITY_NONE = 0,
    TS_FD_SEVERITY_WARNING = 1,
    TS_FD_SEVERITY_CRITICAL = 2
} ts_fd_severity;

typedef enum {
    TS_FD_FAULT_NONE        = 0u,
    TS_FD_FAULT_RANGE_LOW   = 1u << 0,
    TS_FD_FAULT_RANGE_HIGH  = 1u << 1,
    TS_FD_FAULT_RATE        = 1u << 2,
    TS_FD_FAULT_STUCK       = 1u << 3,
    TS_FD_FAULT_TIMEOUT     = 1u << 4,
    TS_FD_FAULT_DRIFT       = 1u << 5,
    TS_FD_FAULT_INTERMITTENT = 1u << 6
} ts_fd_fault;

typedef struct {
    uint32_t version;
    int32_t min_temp_mC;
    int32_t max_temp_mC;
    uint32_t max_rate_mC_per_s;
    uint32_t expected_sample_interval_ms;
    int32_t stuck_delta_mC;
    uint32_t stuck_timeout_ms;
    uint32_t sample_timeout_ms;
    int32_t drift_delta_mC;
    uint32_t drift_duration_ms;
    uint32_t intermittent_window_ms;
    uint16_t intermittent_event_limit;
    uint16_t reserved;
} ts_fd_config;

typedef struct {
    uint32_t fault_flags;
    ts_fd_severity severity;
    int32_t temperature_mC;
    int32_t rate_mC_per_s;
    /* Valid only when reference_present != 0. When reference_present == 0 the
     * stored value is 0 but carries no meaning; consumers must not read it as
     * "zero error". This removes the historical 0-sentinel ambiguity. */
    int32_t reference_error_mC;
    uint32_t detection_delay_ms;
    /* 1 when the result describes a sample supplied to ts_fd_process(); 0 for a
     * ts_fd_tick() event (including a timeout, where no new sample exists). */
    uint8_t sample_received;
    /* 1 when an independent reference was supplied and reference_error_mC is
     * meaningful for this result. */
    uint8_t reference_present;
    uint8_t timestamp_valid;
    uint8_t reserved;
} ts_fd_result;

typedef struct {
    ts_fd_config config;
    uint32_t last_sample_ms;
    uint32_t last_change_ms;
    uint32_t drift_start_ms;
    uint32_t event_window_start_ms;
    uint32_t previous_event_flags;
    int32_t last_temp_mC;
    int32_t stuck_anchor_mC;
    uint16_t intermittent_events;
    uint8_t have_sample;
    uint8_t have_change;
    uint8_t drift_active;
    uint8_t event_window_active;
    uint8_t timeout_reported;
    uint8_t reserved[3];
} ts_fd_state;

/* Conservative defaults for a nominal 0..100 C application. Tune to the
 * actual sensor, thermal plant, ADC conversion, and sampling schedule. */
void ts_fd_config_default(ts_fd_config *config);

/* Returns 1 for a valid configuration, 0 otherwise. */
int ts_fd_init(ts_fd_state *state, const ts_fd_config *config);

/* Process one validly received sample. reference_valid/reference_mC enable
 * cross-sensor drift detection. Drift is deliberately disabled without an
 * independent reference: a single sensor cannot distinguish slow sensor
 * bias from a real slow change in the measured environment.
 *
 * excitation_expected should be nonzero only when the application expects
 * measurable thermal movement (e.g. during an excitation/response window);
 * this avoids treating a naturally stable temperature as a stuck sensor.
 */
int ts_fd_process(ts_fd_state *state, int32_t temperature_mC,
                 uint32_t timestamp_ms, int excitation_expected,
                 int reference_valid, int32_t reference_mC,
                 ts_fd_result *result);

/* Call periodically even when no sample arrives. Emits a timeout event once
 * per missing-sample episode after sample_timeout_ms; a new sample rearms it. */
int ts_fd_tick(ts_fd_state *state, uint32_t now_ms, ts_fd_result *result);

/* Clear temporal history after an intentional sensor reinitialization. */
void ts_fd_reset(ts_fd_state *state);

#ifdef __cplusplus
}
#endif
#endif
