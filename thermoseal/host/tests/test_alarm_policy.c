/*
 * Host dry-run for the proposed alarm policy, driven through the same public
 * entry points the Secure application will use (fault_monitor.h).
 *
 * Every row below is a synthetic/host scenario: synthetic temperatures and a
 * synthetic millisecond clock. Nothing here is a board measurement.
 *
 * Output: one CSV row per observation on stdout, plus a final PASS/FAIL line
 * and a non-zero exit status on failure. See docs/ALARM_POLICY_DRY_RUN.md and
 * host/run_alarm_policy_dry_run.py for the scenario table and evidence capture.
 */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "fault_monitor.h"

#define DT_MS 250u

/* --- fixture plumbing ---------------------------------------------------- */

typedef struct {
    uint32_t faults;
    int severity;
    int sample_received;
    int timestamp_valid;
    int reference_present;
} seen;

static uint32_t g_row_count;
static int g_failures;
static int g_emit_rows;
static const char *g_case = "";

static void emit(uint32_t t_ms, const char *event, const ts_fd_result *r,
                 int latched, const char *expect, int ok)
{
    ++g_row_count;
    if (g_emit_rows) {
        printf("%s,%u,%s,%u,%d,%d,%d,%u,%d,%d,%u,%s,%s\n",
               g_case, (unsigned)t_ms, event,
               (unsigned)r->fault_flags,
               (int)r->severity,
               (int)r->temperature_mC,
               (int)r->rate_mC_per_s,
               (unsigned)r->reference_present,
               (int)r->sample_received,
               (int)r->timestamp_valid,
               (unsigned)latched,
               expect,
               ok ? "PASS" : "FAIL");
    }
    if (!ok) {
        ++g_failures;
        fprintf(stderr, "FAIL %s t=%u event=%s flags=0x%02x latched=%d expected %s\n",
                g_case, (unsigned)t_ms, event, (unsigned)r->fault_flags, latched, expect);
    }
}

static int has(const ts_fd_result *r, uint32_t bit) { return (r->fault_flags & bit) != 0u; }

/* --- case 1: healthy stream and intentional idle ------------------------- */

static void case_healthy_and_idle(ts_fm *m)
{
    ts_fd_result r;
    int latched = 0;
    uint32_t t;
    uint32_t i;
    g_case = "healthy_stream_and_intentional_idle";

    /* 12 s of a slowly wandering stream, no excitation. */
    for (i = 0, t = 0; t <= 12000u; t += DT_MS, ++i) {
        int32_t temp = 25000 + (int32_t)((t / 1000u) * 15u);
        (void)ts_fm_on_sample(m, temp, t, 0, 0, &r, &latched);
        emit(t, "sample", &r, latched, "no_fault", r.fault_flags == 0u);
    }

    /* Intentional 40 s pause between probes: no samples, heartbeat only,
     * temperature held steady. Declared with ts_fm_pause(), so the planned
     * gap must not be reported as a missing-sample timeout. */
    (void)ts_fm_pause(m, 12000u);
    for (t = 12000u + DT_MS; t <= 52000u; t += DT_MS) {
        (void)ts_fm_tick(m, t, &r, &latched);
        emit(t, "idle_tick", &r, latched, "no_fault", r.fault_flags == 0u);
    }
    (void)ts_fm_resume(m, 52000u);

    /* Resume with a probe: still steady before excitation, still no fault. */
    ts_fm_excitation_begin(m, 52000u);
    for (t = 52000u; t <= 54000u; t += DT_MS) {
        (void)ts_fm_on_sample(m, 25000, t, 0, 0, &r, &latched);
        emit(t, "resume", &r, latched, "no_fault_before_excitation",
             r.fault_flags == 0u);
    }

    /* Excitation window with genuine movement: no stuck either. */
    for (t = 54250u, i = 1; t <= 60250u; t += DT_MS, ++i) {
        int32_t temp = 25000 + (int32_t)(i * 40u);
        (void)ts_fm_on_sample(m, temp, t, 0, 0, &r, &latched);
        emit(t, "excited", &r, latched, "no_fault", r.fault_flags == 0u);
    }
    ts_fm_excitation_end(m);

    emit(t, "summary", &r, latched, "alarm_clear",
         latched == 0 && m->alarm.alarm_events == 0u);
}

/* --- case 2: missing samples and recovery -------------------------------- */

static void case_missing_samples(ts_fm *m)
{
    ts_fd_result r;
    int latched = 0;
    uint32_t t;
    uint32_t first_timeout_ms = 0;
    uint32_t second_timeout_ms = 0;
    int timeouts;

    g_case = "missing_samples_and_recovery";

    (void)ts_fm_on_sample(m, 25000, 0, 0, 0, &r, &latched);
    emit(0, "sample", &r, latched, "no_fault", r.fault_flags == 0u);

    /* No sample for 8 s. The tick path must emit exactly one TIMEOUT. */
    for (t = DT_MS; t <= 8000u; t += DT_MS) {
        (void)ts_fm_tick(m, t, &r, &latched);
        if (has(&r, TS_FD_FAULT_TIMEOUT) && first_timeout_ms == 0u) first_timeout_ms = t;
        if (has(&r, TS_FD_FAULT_TIMEOUT)) {
            emit(t, "timeout", &r, latched, "critical_latch",
                 has(&r, TS_FD_FAULT_TIMEOUT) && latched == 1);
        } else {
            emit(t, "tick", &r, latched, "no_fault_or_wait",
                 !has(&r, TS_FD_FAULT_TIMEOUT));
        }
    }
    if (first_timeout_ms == 0u) { ++g_failures; fprintf(stderr, "FAIL no timeout\n"); }
    /* Timeout must arrive at age == sample_timeout_ms (2000 ms default). */
    emit(first_timeout_ms, "timeout_first", &r, latched, "timeout_at_2000ms",
         first_timeout_ms == 2000u);
    emit(8000, "latch_held", &r, 1, "alarm_latched_through_episode", latched == 1);

    /* Next valid sample rearms timeout reporting but does NOT clear the latch. */
    (void)ts_fm_on_sample(m, 25000, 8250u, 0, 0, &r, &latched);
    emit(8250, "rearmed", &r, latched, "timeout_rearmed_latch_held",
         !has(&r, TS_FD_FAULT_TIMEOUT) && latched == 1);

    /* A steady, non-excited stream keeps the latch until an operator clears it. */
    for (t = 8500u; t <= 11000u; t += DT_MS) {
        (void)ts_fm_on_sample(m, 25000, t, 0, 0, &r, &latched);
    }
    emit(11000, "steady_latched", &r, latched, "no_stuck_latch_still_held",
         latched == 1 && !has(&r, TS_FD_FAULT_STUCK));

    /* Operator clear after the hysteresis run. */
    (void)ts_fm_request_clear(m, 11000u, &latched);
    emit(11000, "operator_clear", &r, latched, "alarm_cleared", latched == 0);

    /* Second missing-sample episode: one more timeout, fresh latch. */
    for (t = 11250u; t <= 14000u; t += DT_MS) {
        (void)ts_fm_tick(m, t, &r, &latched);
        if (has(&r, TS_FD_FAULT_TIMEOUT)) {
            if (second_timeout_ms == 0u) second_timeout_ms = t;
            emit(t, "timeout_second", &r, latched, "critical_latch",
                 latched == 1);
        }
    }
    timeouts = (int)m->alarm.timeout_events;
    emit(14000, "two_timeouts", &r, latched, "exactly_two_timeouts",
         timeouts == 2 && second_timeout_ms != 0u);
    if (m->alarm.alarm_events != 2u) {
        ++g_failures;
        fprintf(stderr, "FAIL alarm_events=%u expected 2\n",
                (unsigned)m->alarm.alarm_events);
    }
}

/* --- case 3: steady temperature ----------------------------------------- */

static void case_steady_temperature(ts_fm *m)
{
    ts_fd_result r;
    int latched = 0;
    uint32_t t;
    uint32_t i;
    g_case = "steady_temperature";

    /* Idle (no excitation) at a constant 30 C for 30 s: no stuck fault. */
    for (t = 0; t <= 30000u; t += DT_MS) {
        (void)ts_fm_on_sample(m, 30000, t, 0, 0, &r, &latched);
        emit(t, "idle_steady", &r, latched, "no_stuck",
             !has(&r, TS_FD_FAULT_STUCK) && r.fault_flags == 0u);
    }

    /* Excitation asserted, temperature still flat: stuck after the timeout. */
    ts_fm_excitation_begin(m, 30250u);
    for (t = 30250u, i = 0; t <= 49000u; t += DT_MS, ++i) {
        int threshold = (t == 30250u + 15000u);
        int stuck_expected = (t >= 30250u + 15000u);
        (void)ts_fm_on_sample(m, 30000, t, 0, 0, &r, &latched);
        if (threshold) {
            emit(t, "stuck_threshold", &r, latched, "stuck_critical_latch",
                 has(&r, TS_FD_FAULT_STUCK) && latched == 1);
        } else if (!stuck_expected) {
            emit(t, "expected_still_flat", &r, latched, "no_stuck_yet",
                 !has(&r, TS_FD_FAULT_STUCK));
        } else {
            emit(t, "expected_still_flat", &r, latched, "stuck_persists",
                 has(&r, TS_FD_FAULT_STUCK) && latched == 1);
        }
    }

    /* Release excitation: stuck evaluation stops, and the latch remains until
     * the operator clears it and the hysteresis run completes. */
    ts_fm_excitation_end(m);
    for (t = 49250u; t <= 54000u; t += DT_MS) {
        (void)ts_fm_on_sample(m, 30000, t, 0, 0, &r, &latched);
    }
    emit(54000, "released", &r, latched, "no_stuck_latch_held",
         !has(&r, TS_FD_FAULT_STUCK) && latched == 1);
    (void)ts_fm_request_clear(m, 54000u, &latched);
    emit(54000, "operator_clear", &r, latched, "alarm_cleared", latched == 0);
}

/* --- case 4: range fault and warning ------------------------------------ */

static void case_range_and_warning(ts_fm *m)
{
    ts_fd_result r;
    int latched = 0;
    uint32_t t;
    g_case = "range_fault_and_warning";

    (void)ts_fm_on_sample(m, 25000, 0, 0, 0, &r, &latched);
    emit(0, "sample", &r, latched, "no_fault", r.fault_flags == 0u);

    /* Range-high (critical) latches. */
    (void)ts_fm_on_sample(m, 130000, 250u, 0, 0, &r, &latched);
    emit(250, "range_high", &r, latched, "critical_latch",
         has(&r, TS_FD_FAULT_RANGE_HIGH) && latched == 1);

    /* Come back into range at a physically plausible rate (4 C/s, below the
     * 5000 mC/s rate limit). While still above the maximum the range fault
     * correctly persists; once in range no NEW critical is raised and the latch
     * must stay set until an operator clear plus hysteresis. */
    for (t = 275u; t <= 26500u; t += DT_MS) {
        int32_t temp = 130000 - (int32_t)((t - 250u) * 4u); /* 4 C/s */
        (void)ts_fm_on_sample(m, temp, t, 0, 0, &r, &latched);
        if (temp > 100000) {
            emit(t, "recovery_ramp_high", &r, latched, "range_high_persists",
                 has(&r, TS_FD_FAULT_RANGE_HIGH) && latched == 1 &&
                 !has(&r, TS_FD_FAULT_RATE));
        } else {
            emit(t, "recovery_ramp_in_range", &r, latched,
                 "in_range_no_new_critical",
                 !has(&r, TS_FD_FAULT_RANGE_HIGH) && !has(&r, TS_FD_FAULT_RATE) &&
                 latched == 1);
        }
    }

    /* A rate warning while latched must not clear or re-set the latch. */
    {
        uint32_t alarms_before = m->alarm.alarm_events;
        uint32_t warnings_before = m->alarm.warnings_while_latched;
        (void)ts_fm_on_sample(m, 35000, 26750u, 0, 0, &r, &latched);
        emit(26750, "rate_warning_while_latched", &r, latched,
             "warning_leaves_latch_intact",
             has(&r, TS_FD_FAULT_RATE) && latched == 1 &&
             m->alarm.alarm_events == alarms_before &&
             m->alarm.warnings_while_latched == warnings_before + 1u);
    }

    /* Clear request while the last result is only a warning: allowed, because
     * range has cleared and the hysteresis run is satisfied. */
    for (t = 27000u; t <= 28000u; t += DT_MS) {
        (void)ts_fm_on_sample(m, 25000, t, 0, 0, &r, &latched);
    }
    (void)ts_fm_request_clear(m, 28000u, &latched);
    emit(28000, "operator_clear", &r, latched, "alarm_cleared", latched == 0);

    /* Warning while clear stays clear. */
    (void)ts_fm_on_sample(m, 40000, 28250u, 0, 0, &r, &latched);
    emit(28250, "rate_warning_while_clear", &r, latched,
         "warning_does_not_alarm",
         has(&r, TS_FD_FAULT_RATE) && latched == 0 && r.severity == TS_FD_SEVERITY_WARNING);
}

/* --- case 5: TSW1 freshness fixtures (verifier is separate) -------------- */
/* Handled by host/run_alarm_policy_dry_run.py so the C and PC records stay
 * distinct in the log. Nothing to do here. */

static void reset_monitor(ts_fm *m)
{
    (void)ts_fm_init(m, NULL);
}

int main(int argc, char **argv)
{
    ts_fm m;
    int i;

    /* CSV rows go to stdout only when asked, so the preflight log stays short:
     *   alarm-policy-check            -> one-line PASS/FAIL summary
     *   alarm-policy-check --csv      -> full per-observation evidence table
     */
    for (i = 1; i < argc; ++i) {
        if (strcmp(argv[i], "--csv") == 0) g_emit_rows = 1;
    }

    if (g_emit_rows) {
        printf("case,timestamp_ms,event,fault_flags,severity,temperature_mC,"
               "rate_mC_per_s,reference_present,sample_received,timestamp_valid,"
               "latched,expected,verdict\n");
    }

    reset_monitor(&m);
    case_healthy_and_idle(&m);
    reset_monitor(&m);
    case_missing_samples(&m);
    reset_monitor(&m);
    case_steady_temperature(&m);
    reset_monitor(&m);
    case_range_and_warning(&m);

    if (g_failures != 0) {
        printf("RESULT: FAIL (%d assertion(s), %u rows)\n", g_failures,
               (unsigned)g_row_count);
        return 1;
    }
    printf("RESULT: PASS (0 assertions, %u rows)\n", (unsigned)g_row_count);
    printf("PASS: proposed alarm policy dry run (host/synthetic)\n");
    return 0;
}
