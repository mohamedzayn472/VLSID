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
}

int ts_alarm_observe(ts_alarm_state *s, const ts_fd_result *r, uint32_t now_ms)
{
    uint32_t critical;
    uint32_t warning;
    int valid_sample;

    if (s == NULL || r == NULL || !s->config_valid) return 0;

    s->last_flags = r->fault_flags;
    s->last_severity = r->severity;

    critical = r->fault_flags & TS_ALARM_CRITICAL_SOURCES;
    warning = r->fault_flags & TS_ALARM_WARNING_SOURCES;

    /* A valid sample is one the detector actually accepted: it arrived and its
     * timestamp was monotonic. A tick (including a timeout) never is. */
    valid_sample = r->sample_received && r->timestamp_valid;

    if (warning != 0u) {
        bump(&s->warning_events);
        if (s->latch == TS_ALARM_LATCHED) bump(&s->warnings_while_latched);
    }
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
    } else if (valid_sample && s->latch == TS_ALARM_LATCHED) {
        /* Hysteresis only matters while waiting out a latch. */
        bump(&s->healthy_run);
    } else if (valid_sample) {
        s->healthy_run = 0u;
    }

    /* A missing-sample episode means the "consecutive samples" premise is gone. */
    if ((r->fault_flags & TS_FD_FAULT_TIMEOUT) != 0u) s->healthy_run = 0u;

    if (s->clear_requested && s->latch == TS_ALARM_LATCHED && critical == 0u &&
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

    /* The caller is asking now; judge against the most recent result. */
    if (s->latch == TS_ALARM_LATCHED &&
        (s->last_flags & TS_ALARM_CRITICAL_SOURCES) == 0u &&
        s->healthy_run >= s->config.clear_after_samples) {
        s->latch = TS_ALARM_CLEAR;
        s->cause = 0u;
        s->cleared_since_ms = now_ms;
        s->clear_requested = 0u;
        s->alarm_from_tick = 0u;
    }
    return (s->latch == TS_ALARM_LATCHED) ? 1 : 0;
}
