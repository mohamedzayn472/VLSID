#include "fault_monitor.h"

#include <stddef.h>
#include <string.h>

/* PROPOSED Secure-application adapter. Not approved, not wired into
 * capture.c/gateway.c, and it never asserts an alarm pin itself: the caller
 * maps `latched` onto the Secure LED1 policy. */

int ts_fm_init(ts_fm *m, const ts_fm_config *config)
{
    ts_fd_config fd;
    ts_alarm_config alarm;

    if (m == NULL) return 0;
    (void)memset(m, 0, sizeof(*m));

    if (config != NULL) {
        fd = config->fd;
        alarm = config->alarm;
    } else {
        ts_fd_config_default(&fd);
        ts_alarm_config_default(&alarm);
    }

    if (!ts_fd_init(&m->fd, &fd)) return 0;
    if (!ts_alarm_init(&m->alarm, &alarm)) return 0;

    m->fd_config = fd;
    m->alarm_config = alarm;
    m->initialized = 1u;
    return 1;
}

int ts_fm_start_monitoring(ts_fm *m, uint32_t now_ms)
{
    (void)now_ms;
    if (m == NULL || !m->initialized) return 0;
    m->monitoring_started = 1u;
    return 1;
}

int ts_fm_excitation_begin(ts_fm *m, uint32_t now_ms)
{
    if (m == NULL || !m->initialized) return 0;
    if (m->excitation_expected) return 1; /* already open: idempotent */

    /* A new window is a new thermal experiment. Clearing temporal history
     * stops an intentional idle gap (steady temperature, no excitation) from
     * looking like a stuck sensor once excitation is asserted again. */
    ts_fd_reset(&m->fd);
    m->excitation_expected = 1u;
    m->excitation_begin_ms = now_ms;
    return 1;
}

void ts_fm_excitation_end(ts_fm *m)
{
    if (m == NULL || !m->initialized) return;
    m->excitation_expected = 0u;
}

int ts_fm_pause(ts_fm *m, uint32_t now_ms)
{
    (void)now_ms;
    if (m == NULL || !m->initialized) return 0;
    if (m->paused) return 1; /* idempotent */
    m->paused = 1u;
    m->excitation_expected = 0u;
    /* Re-anchor on resume so the gap cannot age into a stuck/timeout episode. */
    ts_fd_reset(&m->fd);
    return 1;
}

int ts_fm_resume(ts_fm *m, uint32_t now_ms)
{
    (void)now_ms;
    if (m == NULL || !m->initialized) return 0;
    m->paused = 0u;
    ts_fd_reset(&m->fd);
    return 1;
}

int ts_fm_on_sample(ts_fm *m, int32_t temperature_mC, uint32_t now_ms,
                    int reference_valid, int32_t reference_mC,
                    ts_fd_result *result, int *latched)
{
    ts_fd_result local;
    int ok;

    if (m == NULL || !m->initialized) return 0;
    if (result == NULL) result = &local;

    if (m->paused) {
        /* Enforced pause contract: a sample must not arrive while a planned
         * pause is declared. It is deliberately NOT processed: it must not run
         * the detector, must not restart monitoring, must not create a stuck
         * fault, must not create a timeout, and must not advance alarm
         * recovery. The transport or scheduler that delivered it is in error. */
        ++m->paused_samples_rejected;
        (void)memset(result, 0, sizeof(*result));
        result->temperature_mC = temperature_mC;
        result->timestamp_valid = 1u;
        result->sample_received = 0u;
        if (latched != NULL) *latched = ts_fm_latched(m);
        return 0;
    }

    /* A sample delivered during an unplanned gap is a legitimate recovery from
     * a missing-sample episode; the detector rearms its own timeout on it. */
    ok = ts_fd_process(&m->fd, temperature_mC, now_ms,
                       (int)m->excitation_expected, reference_valid,
                       reference_mC, result);
    if (!ok) {
        if (latched != NULL) *latched = ts_fm_latched(m);
        return 0;
    }

    ++m->samples_seen;
    /* Monitoring starts with the first sample the detector accepts. */
    m->monitoring_started = 1u;

    if (latched != NULL) *latched = ts_alarm_observe(&m->alarm, result, now_ms);
    else (void)ts_alarm_observe(&m->alarm, result, now_ms);
    return 1;
}

int ts_fm_tick(ts_fm *m, uint32_t now_ms, ts_fd_result *result, int *latched)
{
    ts_fd_result local;
    int ok;

    if (m == NULL || !m->initialized) return 0;
    if (result == NULL) result = &local;

    if (m->paused) {
        /* Planned pause: no sample is expected, so the detector clock is not
         * consulted and no timeout is evaluated. The alarm state is held. */
        ++m->paused_ticks;
        (void)memset(result, 0, sizeof(*result));
        result->timestamp_valid = 1u;
        if (latched != NULL) *latched = ts_fm_latched(m);
        return 1;
    }

    ok = ts_fd_tick(&m->fd, now_ms, result);
    if (!ok) {
        if (latched != NULL) *latched = ts_fm_latched(m);
        return 0;
    }

    ++m->ticks_seen;
    if (latched != NULL) *latched = ts_alarm_observe(&m->alarm, result, now_ms);
    else (void)ts_alarm_observe(&m->alarm, result, now_ms);
    return 1;
}

int ts_fm_request_clear(ts_fm *m, uint32_t now_ms, int *latched)
{
    int now_latched;
    if (m == NULL || !m->initialized) return 0;
    now_latched = ts_alarm_request_clear(&m->alarm, now_ms);
    if (latched != NULL) *latched = now_latched;
    return now_latched;
}

int ts_fm_latched(const ts_fm *m)
{
    if (m == NULL || !m->initialized) return 0;
    return (m->alarm.latch == TS_ALARM_LATCHED) ? 1 : 0;
}
