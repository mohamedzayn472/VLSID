#ifndef THERMOSEAL_FAULT_MONITOR_H
#define THERMOSEAL_FAULT_MONITOR_H

#include <stdint.h>
#include "fault_detection.h"
#include "alarm_policy.h"

/*
 * PROPOSED Secure-application adapter: the single place that owns ts_fd_state
 * and the alarm policy, and the only code the Secure scheduler needs to touch.
 *
 * STATUS: PROPOSED - NOT APPROVED - NOT WIRED INTO capture.c OR gateway.c.
 *
 * Call order expected from the Secure application:
 *   boot:      ts_fm_init(&monitor, NULL);            (or a calibrated config)
 *   per sample ts_fm_on_sample(&monitor, temp_mC, now_ms,
 *                              excitation_expected, ref_valid, ref_mC, &result,
 *                              &latched);
 *   periodic   ts_fm_tick(&monitor, now_ms, &result, &latched);
 *   operator   ts_fm_request_clear(&monitor, now_ms, &latched);
 *
 * Both ts_fd_process() and ts_fd_tick() are given the same monotonic
 * millisecond clock; the adapter never derives a second time base.
 *
 * Excitation windows: ts_fm_excitation_begin() must be called when a probe's
 * thermal response window opens and ts_fm_excitation_end() when it closes.
 * Beginning a window clears temporal history so a long intentional pause with a
 * steady temperature cannot present as a stuck sensor on re-entry. Between
 * windows, excitation_expected is 0 and stuck-at is not evaluated at all.
 *
 * Planned pauses: while the application deliberately stops sampling between
 * probes it must call ts_fm_pause(), and ts_fm_resume() before sampling again.
 * A paused monitor ignores ts_fm_tick(), so a planned gap is not reported as a
 * missing-sample timeout. A sample that nevertheless arrives while paused is
 * rejected by ts_fm_on_sample() and never reaches the detector. Resuming clears
 * temporal history. An UNPLANNED gap during active sampling must NOT be paused:
 * that is exactly the timeout case.
 */

typedef struct {
    ts_fd_config fd;
    ts_alarm_config alarm;
} ts_fm_config;

typedef struct {
    ts_fd_state fd;
    ts_alarm_state alarm;
    ts_fd_config fd_config;
    ts_alarm_config alarm_config;
    uint32_t excitation_begin_ms;
    uint32_t samples_seen;
    uint32_t ticks_seen;
    uint32_t paused_ticks;
    uint32_t paused_samples_rejected;
    uint8_t excitation_expected;
    uint8_t monitoring_started;
    uint8_t paused;
    uint8_t initialized;
} ts_fm;

/* Load starter defaults, validate, and initialise both the detector and the
 * alarm policy. A NULL config selects ts_fd_config_default() and
 * ts_alarm_config_default(). Returns 1 on success. */
int ts_fm_init(ts_fm *monitor, const ts_fm_config *config);

/* Begin monitoring. Monitoring starts on the first accepted sample, not on
 * this call: before then ts_fd_tick() has no sample age to watch. */
int ts_fm_start_monitoring(ts_fm *monitor, uint32_t now_ms);

/* Open an excitation window. Re-anchors stuck detection for a fresh window.
 * Returns 1 on success. */
int ts_fm_excitation_begin(ts_fm *monitor, uint32_t now_ms);

/* Close the excitation window. Stuck-at stops being evaluated. */
void ts_fm_excitation_end(ts_fm *monitor);

/* Declare a planned sampling pause (between probes). Ticks are ignored while
 * paused, so the gap is not a timeout. A sample submitted while paused is
 * rejected by ts_fm_on_sample(): it does not reach the detector, does not
 * restart monitoring and does not change the alarm. Rejected samples are
 * counted in paused_samples_rejected. */
int ts_fm_pause(ts_fm *monitor, uint32_t now_ms);

/* End a planned pause and clear temporal history so the next sample starts
 * from a clean baseline. Idempotent. */
int ts_fm_resume(ts_fm *monitor, uint32_t now_ms);

/* Deliver one acquired sample expressed in signed milli-degrees Celsius.
 * Fills result (may be NULL) and latched (may be NULL). Returns the detector
 * return value: 1 when the sample was evaluated, 0 on a bad argument/state. */
int ts_fm_on_sample(ts_fm *monitor, int32_t temperature_mC, uint32_t now_ms,
                    int reference_valid, int32_t reference_mC,
                    ts_fd_result *result, int *latched);

/* Periodic heartbeat. Call even when no sample arrived. Fills result/latched. */
int ts_fm_tick(ts_fm *monitor, uint32_t now_ms,
               ts_fd_result *result, int *latched);

/* Operator-initiated clear request, subject to the proposed hysteresis. */
int ts_fm_request_clear(ts_fm *monitor, uint32_t now_ms, int *latched);

/* Current latch state without running the detector (1 = latched). */
int ts_fm_latched(const ts_fm *monitor);

#endif
