#include "alarm_policy.h"

#include <stddef.h>
#include <string.h>

/* PROPOSED policy - not approved. The application owns this decision; the
 * detector only reports facts about the measurement stream. */

static void bump(uint32_t *counter)
{
    if (*counter != UINT32_MAX) ++*counter;
}

void ts_alarm_config_default(ts_alarm_config *c)
{
    if (c == NULL) return;
    c->clear_after_samples = 3u;
}

static int config_valid(const ts_alarm_config *c)
{
    return c != NULL &&
        c->clear_after_samples > 0u &&
        c->clear_after_samples <= 100000u;
}

int ts_alarm_init(ts_alarm_state *s, const ts_alarm_config *c)
{
    if (s == NULL || !config_valid(c)) return 0;
    (void)memset(s, 0, sizeof(*s));
    s->config = *c;
    s->latch = TS_ALARM_CLEAR;
    s->last_clean_sample = 1u; /* before any sample, "clean" is vacuously true */
    s->config_valid = 1u;
    return 1;
}

void ts_alarm_reset(ts_alarm_state *s)
{
    ts_alarm_config saved;
    int valid;
    if (s == NULL) return;
    saved = s->config;
    valid = s->config_valid;
    (void)memset(s, 0, sizeof(*s));
    s->config = saved;
    s->config_valid = (uint8_t)valid;
    s->latch = TS_ALARM_CLEAR;
    s->last_clean_sample = 1u;
}

/* A clean sample is one the detector accepted (arrived, monotonic timestamp)
 * and which carries neither a critical source nor a warning source. Only a
 * clean sample may advance the recovery counter. */
static int is_clean_sample(const ts_fd_result *r)
{
    return r->sample_received && r->timestamp_valid &&
           (r->fault_flags & (TS_ALARM_CRITICAL_SOURCES | TS_ALARM_WARNING_SOURCES)) == 0u;
}

int ts_alarm_observe(ts_alarm_state *s, const ts_fd_result *r, uint32_t now_ms)
{
    uint32_t critical;
    uint32_t warning;
    int valid_sample;
    int clean_sample;

    if (s == NULL || r == NULL || !s->config_valid) return 0;

    s->last_flags = r->fault_flags;
    s->last_severity = r->severity;
    if (r->reference_present) s->reference_supplied = 1u;

    critical = r->fault_flags & TS_ALARM_CRITICAL_SOURCES;
    warning = r->fault_flags & TS_ALARM_WARNING_SOURCES;

    /* A valid sample is one the detector actually accepted: it arrived and its
     * timestamp was monotonic. A tick (including a timeout) never is. */
    valid_sample = r->sample_received && r->timestamp_valid;
    clean_sample = is_clean_sample(r);
    /* A quiet periodic tick is not a new recovery observation. */
    if (r->sample_received || critical || warning) {
        s->last_clean_sample = (uint8_t)(clean_sample != 0);
    }

    /* Warnings are detected and recorded, but they never touch the latch and
     * they never advance the recovery counter. */
    if (warning != 0u) {
        bump(&s->warning_events);
        if (s->latch == TS_ALARM_LATCHED) bump(&s->warnings_while_latched);
    }
    if ((r->fault_flags & TS_FD_FAULT_RATE) != 0u) bump(&s->rate_events);
    if ((r->fault_flags & TS_FD_FAULT_DRIFT) != 0u) bump(&s->drift_events);
    if ((r->fault_flags & TS_FD_FAULT_INTERMITTENT) != 0u) bump(&s->intermittent_events);
    if ((r->fault_flags & TS_FD_FAULT_TIMEOUT) != 0u) bump(&s->timeout_events);

    if (critical != 0u) {
        if (s->latch == TS_ALARM_CLEAR) {
            s->latch = TS_ALARM_LATCHED;
            s->latch_since_ms = now_ms;
            s->alarm_from_tick = (uint8_t)(r->sample_received == 0u);
            bump(&s->alarm_events);
        }
        s->cause |= critical;
        /* Any critical result, latched or not, restarts the healthy run. */
        s->healthy_run = 0u;
    } else if (clean_sample) {
        /* Only a clean accepted sample advances recovery. */
        bump(&s->healthy_run);
    } else if (warning != 0u || (valid_sample && !clean_sample)) {
        /* A warning-bearing sample is not a recovery step: it breaks the run. */
        s->healthy_run = 0u;
    }

    /* A missing-sample episode means the "consecutive samples" premise is gone. */
    if ((r->fault_flags & TS_FD_FAULT_TIMEOUT) != 0u) s->healthy_run = 0u;

    if (s->clear_requested && s->latch == TS_ALARM_LATCHED && clean_sample &&
        s->healthy_run >= s->config.clear_after_samples) {
        s->latch = TS_ALARM_CLEAR;
        s->cause = 0u;
        s->cleared_since_ms = now_ms;
        s->clear_requested = 0u;
        s->alarm_from_tick = 0u;
    }

    return (s->latch == TS_ALARM_LATCHED) ? 1 : 0;
}

int ts_alarm_request_clear(ts_alarm_state *s, uint32_t now_ms)
{
    if (s == NULL || !s->config_valid) return 0;
    s->clear_requested = 1u;

    /* The caller is asking now; judge against the most recent result. A denied
     * request is consumed so a stale request cannot fire later. */
    if (s->latch == TS_ALARM_LATCHED &&
        s->last_clean_sample &&
        s->healthy_run >= s->config.clear_after_samples) {
        s->latch = TS_ALARM_CLEAR;
        s->cause = 0u;
        s->cleared_since_ms = now_ms;
        s->clear_requested = 0u;
        s->alarm_from_tick = 0u;
    } else {
        s->clear_requested = 0u;
    }
    return (s->latch == TS_ALARM_LATCHED) ? 1 : 0;
}

ts_alarm_warning_state ts_alarm_rate_state(const ts_alarm_state *s)
{
    if (s == NULL || !s->config_valid) return TS_ALARM_WARNING_DISABLED;
    return s->rate_events > 0u ? TS_ALARM_WARNING_DETECTED
                               : TS_ALARM_WARNING_NOT_DETECTED;
}

ts_alarm_warning_state ts_alarm_drift_state(const ts_alarm_state *s)
{
    if (s == NULL || !s->config_valid) return TS_ALARM_WARNING_DISABLED;
    /* Drift cannot be evaluated without an independent reference. Without one,
     * report DISABLED even if the flag is somehow set: it would be meaningless. */
    if (!s->reference_supplied) return TS_ALARM_WARNING_DISABLED;
    return s->drift_events > 0u ? TS_ALARM_WARNING_DETECTED
                                : TS_ALARM_WARNING_NOT_DETECTED;
}

ts_alarm_warning_state ts_alarm_intermittent_state(const ts_alarm_state *s)
{
    if (s == NULL || !s->config_valid) return TS_ALARM_WARNING_DISABLED;
    return s->intermittent_events > 0u ? TS_ALARM_WARNING_DETECTED
                                       : TS_ALARM_WARNING_NOT_DETECTED;
}

const char *ts_alarm_warning_state_name(ts_alarm_warning_state state)
{
    switch (state) {
    case TS_ALARM_WARNING_DISABLED:     return "DISABLED";
    case TS_ALARM_WARNING_NOT_DETECTED: return "NOT_DETECTED";
    case TS_ALARM_WARNING_DETECTED:     return "DETECTED";
    default:                            return "UNKNOWN";
    }
}
