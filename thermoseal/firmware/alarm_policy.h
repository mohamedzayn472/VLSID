#ifndef THERMOSEAL_ALARM_POLICY_H
#define THERMOSEAL_ALARM_POLICY_H

#include <stdint.h>
#include "fault_detection.h"

/*
 * PROPOSED application-side alarm policy for the fault detector result.
 *
 * STATUS: PROPOSED - NOT APPROVED - NOT A CONTRACT.
 * This module is deliberately separate from the detector and from the
 * authentication layer. It owns only the alarm decision and the latch state.
 * It does not touch TSW1 v1, capture.c, gateway.c or hmac_sha256.c, and the
 * detector never calls it.
 *
 * Policy under review (see docs/ALARM_POLICY_PROPOSAL.md):
 *   - CRITICAL results (range, stuck, timeout) latch the Secure LED1 alarm.
 *   - WARNING results (rate, drift, intermittent) never latch and never
 *     clear a latch; while latched they are counted as warnings_while_latched.
 *   - A latch clears only on an explicit request, with hysteresis: the most
 *     recent result must carry no critical fault and the stream must have
 *     delivered clear_after_samples consecutive valid samples.
 *   - A timeout reported by ts_fd_tick() latches even though no new sample
 *     exists; the next valid sample rearms timeout detection, not the alarm.
 */

#define TS_ALARM_CRITICAL_SOURCES (TS_FD_FAULT_RANGE_LOW | TS_FD_FAULT_RANGE_HIGH | \
                                   TS_FD_FAULT_STUCK | TS_FD_FAULT_TIMEOUT)

#define TS_ALARM_WARNING_SOURCES  (TS_FD_FAULT_RATE | TS_FD_FAULT_DRIFT | \
                                   TS_FD_FAULT_INTERMITTENT)

typedef enum {
    TS_ALARM_CLEAR = 0,
    TS_ALARM_LATCHED = 1
} ts_alarm_latch;

typedef struct {
    uint32_t clear_after_samples; /* consecutive valid samples required for a clear */
} ts_alarm_config;

typedef struct {
    ts_alarm_config config;
    ts_alarm_latch latch;
    uint32_t cause;               /* sticky OR of critical sources since the latch set */
    uint32_t last_flags;
    ts_fd_severity last_severity;
    uint32_t alarm_events;        /* CLEAR -> LATCHED transitions */
    uint32_t timeout_events;      /* results carrying TS_FD_FAULT_TIMEOUT */
    uint32_t warning_events;      /* results carrying any warning source */
    uint32_t warnings_while_latched;
    uint32_t healthy_run;         /* consecutive valid samples without a critical fault */
    uint32_t latch_since_ms;
    uint32_t cleared_since_ms;
    uint8_t alarm_from_tick;      /* 1 when the latch came from a ts_fd_tick() event */
    uint8_t clear_requested;
    uint8_t config_valid;
    uint8_t reserved;
} ts_alarm_state;

/* Test settings only; calibration follows the first real trace. */
void ts_alarm_config_default(ts_alarm_config *config);

/* Returns 1 for a valid configuration, 0 otherwise. */
int ts_alarm_init(ts_alarm_state *state, const ts_alarm_config *config);

/* Apply one detector result. Returns the latch state after this result
 * (1 = latched). A NULL result or uninitialised state returns 0. */
int ts_alarm_observe(ts_alarm_state *state, const ts_fd_result *result,
                     uint32_t now_ms);

/* Request a clear. The latch actually clears only if the last result carried
 * no critical fault and the hysteresis count is satisfied; the request is
 * consumed either way so a denied request cannot linger. Returns 1 when the
 * latch is clear after this call. */
int ts_alarm_request_clear(ts_alarm_state *state, uint32_t now_ms);

/* Discard latch, counters and history; keeps the loaded configuration. */
void ts_alarm_reset(ts_alarm_state *state);

#endif
