#include "fault_detection.h"

#include <limits.h>
#include <stddef.h>
#include <string.h>

/* Wrap-safe elapsed time for a forward-moving 32-bit millisecond clock.
 * Callers must guarantee that intervals between observations are shorter than
 * 2^31 ms; the configuration validator enforces that bound for every window.
 */
static uint32_t elapsed_ms(uint32_t now, uint32_t then)
{
    return (uint32_t)(now - then);
}

/* Nonzero when `now` is at or after `then` on a wrapping 32-bit timeline,
 * assuming the true interval is shorter than 2^31 ms. A negative signed
 * difference means the timestamp moved backwards (replay, clock glitch, or a
 * non-monotonic caller) and must not be interpreted as a huge forward gap. */
static int time_forward(uint32_t now, uint32_t then)
{
    return (int32_t)(now - then) >= 0;
}

static int32_t abs_i32_sat(int32_t value)
{
    if (value == INT32_MIN) return INT32_MAX;
    return value < 0 ? -value : value;
}

static uint64_t abs_i64(int64_t value)
{
    return (uint64_t)(value < 0 ? -value : value);
}

static int32_t rate_mC_per_s(int32_t delta_mC, uint32_t dt_ms)
{
    int64_t scaled;
    if (dt_ms == 0u) return 0;
    scaled = ((int64_t)delta_mC * 1000) / (int64_t)dt_ms;
    if (scaled > INT32_MAX) return INT32_MAX;
    if (scaled < INT32_MIN) return INT32_MIN;
    return (int32_t)scaled;
}

static int32_t clamp_i32(int64_t value)
{
    if (value > INT32_MAX) return INT32_MAX;
    if (value < INT32_MIN) return INT32_MIN;
    return (int32_t)value;
}

static void add_fault(ts_fd_result *r, uint32_t fault, ts_fd_severity severity)
{
    r->fault_flags |= fault;
    if (severity > r->severity) r->severity = severity;
}

static void clear_result(ts_fd_result *r)
{
    if (r != NULL) {
        (void)memset(r, 0, sizeof(*r));
    }
}

void ts_fd_config_default(ts_fd_config *c)
{
    if (c == NULL) return;
    c->version = TS_FD_CONFIG_VERSION;
    c->min_temp_mC = 0;
    c->max_temp_mC = 100000;
    c->max_rate_mC_per_s = 5000;
    c->expected_sample_interval_ms = 250;
    c->stuck_delta_mC = 20;
    c->stuck_timeout_ms = 15000;
    c->sample_timeout_ms = 2000;
    c->drift_delta_mC = 1000;
    c->drift_duration_ms = 30000;
    c->intermittent_window_ms = 10000;
    c->intermittent_event_limit = 3;
    c->reserved = 0;
}

static int config_valid(const ts_fd_config *c)
{
    return c != NULL &&
        c->version == TS_FD_CONFIG_VERSION &&
        c->min_temp_mC < c->max_temp_mC &&
        c->max_rate_mC_per_s > 0u &&
        c->expected_sample_interval_ms > 0u &&
        c->expected_sample_interval_ms <= INT32_MAX &&
        c->stuck_delta_mC >= 0 &&
        c->stuck_timeout_ms > 0u &&
        c->sample_timeout_ms > 0u &&
        c->drift_delta_mC >= 0 &&
        c->drift_duration_ms > 0u &&
        c->intermittent_window_ms > 0u &&
        c->intermittent_event_limit > 0u &&
        c->stuck_timeout_ms <= INT32_MAX &&
        c->sample_timeout_ms <= INT32_MAX &&
        c->sample_timeout_ms >= c->expected_sample_interval_ms &&
        c->drift_duration_ms <= INT32_MAX &&
        c->intermittent_window_ms <= INT32_MAX;
}

int ts_fd_init(ts_fd_state *s, const ts_fd_config *c)
{
    if (s == NULL || !config_valid(c)) return 0;
    (void)memset(s, 0, sizeof(*s));
    s->config = *c;
    return 1;
}

void ts_fd_reset(ts_fd_state *s)
{
    ts_fd_config saved;
    if (s == NULL) return;
    saved = s->config;
    (void)memset(s, 0, sizeof(*s));
    s->config = saved;
}

/* Roll the event-count window forward when it has fully elapsed. Evaluated on
 * every observation so a long quiet period starts a fresh window rather than
 * silently extending the previous one. */
static void expire_event_window(ts_fd_state *s, uint32_t now)
{
    if (s->event_window_active &&
        time_forward(now, s->event_window_start_ms) &&
        elapsed_ms(now, s->event_window_start_ms) >= s->config.intermittent_window_ms) {
        s->intermittent_events = 0u;
        s->event_window_active = 0u;
    }
}

/* Record one distinct fault episode. Opens the window on the first episode. */
static void note_episode(ts_fd_state *s, uint32_t now)
{
    expire_event_window(s, now);
    if (!s->event_window_active) {
        s->event_window_start_ms = now;
        s->intermittent_events = 0u;
        s->event_window_active = 1u;
    }
    if (s->intermittent_events < UINT16_MAX) ++s->intermittent_events;
}

/* Count rising edges in the sample-path fault set. This is the only place that
 * updates previous_event_flags, so a timeout tick can no longer clobber the
 * last-seen sample faults (the "tick flag-state overwrite" defect). */
static void count_intermit_event(ts_fd_state *s, uint32_t now, uint32_t flags)
{
    uint32_t new_events;
    expire_event_window(s, now);
    new_events = flags & ~s->previous_event_flags;
    s->previous_event_flags = flags;
    if (new_events == TS_FD_FAULT_NONE) return;
    note_episode(s, now);
}

int ts_fd_process(ts_fd_state *s, int32_t temp, uint32_t now,
                  int excitation_expected, int reference_valid,
                  int32_t reference, ts_fd_result *r)
{
    uint32_t flags = TS_FD_FAULT_NONE;
    uint32_t delay = 0u;
    int32_t rate = 0;
    int32_t ref_error = 0;
    int ref_present = reference_valid ? 1 : 0;
    int monotonic;

    if (s == NULL || r == NULL || !config_valid(&s->config)) return 0;
    clear_result(r);
    r->temperature_mC = temp;
    r->sample_received = 1u;
    r->reference_present = (uint8_t)ref_present;
    r->timestamp_valid = 1u;

    /* Instantaneous plausibility is always evaluated, independent of timing. */
    if (temp < s->config.min_temp_mC) flags |= TS_FD_FAULT_RANGE_LOW;
    if (temp > s->config.max_temp_mC) flags |= TS_FD_FAULT_RANGE_HIGH;

    /* Magnitude of the reference error is instantaneous; the persistence test
     * that makes it a drift fault needs a trustworthy clock. */
    if (ref_present) {
        ref_error = clamp_i32((int64_t)temp - (int64_t)reference);
    }

    /* A backward or replayed timestamp invalidates every duration-based check.
     * Evaluate the instantaneous checks above, report timestamp_valid = 0, and
     * leave temporal history untouched so the next legitimate sample resumes
     * from a clean baseline instead of a poisoned one. */
    monotonic = !s->have_sample || time_forward(now, s->last_sample_ms);
    if (!monotonic) {
        r->timestamp_valid = 0u;
        r->reference_error_mC = ref_error;
        if ((flags & (TS_FD_FAULT_RANGE_LOW | TS_FD_FAULT_RANGE_HIGH)) != 0u)
            add_fault(r, flags & (TS_FD_FAULT_RANGE_LOW | TS_FD_FAULT_RANGE_HIGH),
                      TS_FD_SEVERITY_CRITICAL);
        return 1;
    }

    if (s->have_sample) {
        uint32_t dt = elapsed_ms(now, s->last_sample_ms);
        if (dt > 0u) {
            int64_t delta = (int64_t)temp - (int64_t)s->last_temp_mC;
            int64_t magnitude = delta < 0 ? -delta : delta;
            rate = rate_mC_per_s(clamp_i32(delta), dt);
            if ((uint64_t)magnitude * 1000u >
                (uint64_t)s->config.max_rate_mC_per_s * dt) {
                flags |= TS_FD_FAULT_RATE;
            }
        }

        if (!s->have_change) {
            s->stuck_anchor_mC = s->last_temp_mC;
            s->last_change_ms = s->last_sample_ms;
            s->have_change = 1u;
        }
        if (abs_i64((int64_t)temp - (int64_t)s->stuck_anchor_mC) >
            (uint64_t)s->config.stuck_delta_mC) {
            s->stuck_anchor_mC = temp;
            s->last_change_ms = now;
        } else if (excitation_expected &&
                   elapsed_ms(now, s->last_change_ms) >= s->config.stuck_timeout_ms) {
            flags |= TS_FD_FAULT_STUCK;
            delay = elapsed_ms(now, s->last_change_ms);
        }
    } else {
        s->stuck_anchor_mC = temp;
        s->last_change_ms = now;
        s->have_change = 1u;
    }

    if (ref_present) {
        if (abs_i32_sat(ref_error) > s->config.drift_delta_mC) {
            if (!s->drift_active) {
                s->drift_active = 1u;
                s->drift_start_ms = now;
            }
            if (time_forward(now, s->drift_start_ms) &&
                elapsed_ms(now, s->drift_start_ms) >= s->config.drift_duration_ms) {
                flags |= TS_FD_FAULT_DRIFT;
                if (elapsed_ms(now, s->drift_start_ms) > delay)
                    delay = elapsed_ms(now, s->drift_start_ms);
            }
        } else {
            s->drift_active = 0u;
        }
    } else {
        s->drift_active = 0u;
    }

    count_intermit_event(s, now, flags);
    if (s->intermittent_events >= s->config.intermittent_event_limit) {
        flags |= TS_FD_FAULT_INTERMITTENT;
        delay = elapsed_ms(now, s->event_window_start_ms);
    }

    if ((flags & (TS_FD_FAULT_RANGE_LOW | TS_FD_FAULT_RANGE_HIGH |
                  TS_FD_FAULT_STUCK)) != 0u)
        add_fault(r, flags & (TS_FD_FAULT_RANGE_LOW | TS_FD_FAULT_RANGE_HIGH |
                              TS_FD_FAULT_STUCK), TS_FD_SEVERITY_CRITICAL);
    if ((flags & TS_FD_FAULT_RATE) != 0u)
        add_fault(r, TS_FD_FAULT_RATE, TS_FD_SEVERITY_WARNING);
    if ((flags & TS_FD_FAULT_DRIFT) != 0u)
        add_fault(r, TS_FD_FAULT_DRIFT, TS_FD_SEVERITY_WARNING);
    if ((flags & TS_FD_FAULT_INTERMITTENT) != 0u)
        add_fault(r, TS_FD_FAULT_INTERMITTENT, TS_FD_SEVERITY_WARNING);

    s->last_temp_mC = temp;
    s->last_sample_ms = now;
    s->have_sample = 1u;
    s->timeout_reported = 0u;
    r->rate_mC_per_s = rate;
    r->reference_error_mC = ref_error;
    r->detection_delay_ms = delay;
    return 1;
}

int ts_fd_tick(ts_fd_state *s, uint32_t now, ts_fd_result *r)
{
    uint32_t age;
    if (s == NULL || r == NULL || !config_valid(&s->config)) return 0;
    clear_result(r);
    r->timestamp_valid = 1u;
    if (!s->have_sample) return 1;

    /* If the clock has moved backwards relative to the last sample, do not
     * manufacture a timeout from a wrapped/negative gap. */
    if (!time_forward(now, s->last_sample_ms)) {
        r->timestamp_valid = 0u;
        return 1;
    }

    age = elapsed_ms(now, s->last_sample_ms);
    if (age >= s->config.sample_timeout_ms && !s->timeout_reported) {
        /* A timeout is its own distinct episode and participates in the
         * intermittent count, but it must not touch previous_event_flags. */
        note_episode(s, now);
        r->fault_flags = TS_FD_FAULT_TIMEOUT;
        if (s->intermittent_events >= s->config.intermittent_event_limit)
            r->fault_flags |= TS_FD_FAULT_INTERMITTENT;
        r->severity = TS_FD_SEVERITY_CRITICAL;
        r->detection_delay_ms = age;
        r->temperature_mC = s->last_temp_mC;
        s->timeout_reported = 1u;
    }
    return 1;
}
