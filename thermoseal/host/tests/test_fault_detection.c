#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "fault_detection.h"

static ts_fd_state make_state(ts_fd_config *cfg)
{
    ts_fd_state s;
    ts_fd_config_default(cfg);
    assert(ts_fd_init(&s, cfg) == 1);
    return s;
}

static void test_range(void)
{
    ts_fd_config c; ts_fd_state s = make_state(&c); ts_fd_result r;
    assert(ts_fd_process(&s, -1, 0, 0, 0, 0, &r));
    assert((r.fault_flags & TS_FD_FAULT_RANGE_LOW) != 0u);
    assert(r.severity == TS_FD_SEVERITY_CRITICAL);
    assert(ts_fd_process(&s, 100001, 100, 0, 0, 0, &r));
    assert((r.fault_flags & TS_FD_FAULT_RANGE_HIGH) != 0u);
}

static void test_rate(void)
{
    ts_fd_config c; ts_fd_state s = make_state(&c); ts_fd_result r;
    assert(ts_fd_process(&s, 25000, 0, 0, 0, 0, &r));
    assert(ts_fd_process(&s, 40000, 1000, 0, 0, 0, &r));
    assert((r.fault_flags & TS_FD_FAULT_RATE) != 0u);
    assert(r.severity == TS_FD_SEVERITY_WARNING);
    assert(r.rate_mC_per_s == 15000);
}

static void test_stuck_only_when_expected(void)
{
    ts_fd_config c; ts_fd_state s = make_state(&c); ts_fd_result r;
    assert(ts_fd_process(&s, 25000, 0, 0, 0, 0, &r));
    assert(ts_fd_process(&s, 25000, 16000, 0, 0, 0, &r));
    assert((r.fault_flags & TS_FD_FAULT_STUCK) == 0u);
    assert(ts_fd_process(&s, 25000, 31000, 1, 0, 0, &r));
    assert((r.fault_flags & TS_FD_FAULT_STUCK) != 0u);
    assert(r.severity == TS_FD_SEVERITY_CRITICAL);
}

static void test_timeout(void)
{
    ts_fd_config c; ts_fd_state s = make_state(&c); ts_fd_result r;
    assert(ts_fd_process(&s, 25000, 100, 0, 0, 0, &r));
    assert(ts_fd_tick(&s, 2099, &r));
    assert((r.fault_flags & TS_FD_FAULT_TIMEOUT) == 0u);
    assert(ts_fd_tick(&s, 2100, &r));
    assert((r.fault_flags & TS_FD_FAULT_TIMEOUT) != 0u);
    assert(r.severity == TS_FD_SEVERITY_CRITICAL);
    assert(ts_fd_tick(&s, 2200, &r));
    assert((r.fault_flags & TS_FD_FAULT_TIMEOUT) == 0u); /* one event per episode */
}

static void test_drift_requires_reference(void)
{
    ts_fd_config c; ts_fd_state s = make_state(&c); ts_fd_result r;
    assert(ts_fd_process(&s, 30000, 0, 0, 0, 25000, &r));
    assert(ts_fd_process(&s, 30000, 30000, 0, 0, 0, &r));
    assert((r.fault_flags & TS_FD_FAULT_DRIFT) == 0u);
    assert(ts_fd_process(&s, 30000, 30000, 0, 1, 25000, &r));
    assert((r.fault_flags & TS_FD_FAULT_DRIFT) == 0u);
    assert(ts_fd_process(&s, 30000, 60000, 0, 1, 25000, &r));
    assert((r.fault_flags & TS_FD_FAULT_DRIFT) != 0u);
}

static void test_intermittent(void)
{
    ts_fd_config c; ts_fd_state s = make_state(&c); ts_fd_result r;
    /* Episode rule: one episode per DISTINCT RISING EDGE in the primary fault
     * flag set (range/rate/stuck/drift), plus one per timeout tick. A continuing
     * fault does not re-count. Default intermittent_event_limit is 3, so three
     * rising edges inside the 10 s window raise the flag.
     *
     * Temperatures stay near the range boundary (0 C) and move by only 150 mC
     * per 100 ms (1500 mC/s), below the 5000 mC/s rate limit, so each edge is a
     * genuine range-low re-entry and NOT an incidental rate episode. A 25 C jump
     * here would add rate rising edges and inflate the count (the earlier bug). */
    assert(ts_fd_process(&s, -100, 0, 0, 0, 0, &r));    /* range-low edge 1 */
    assert((r.fault_flags & TS_FD_FAULT_RANGE_LOW) != 0u);
    assert(s.intermittent_events == 1u);
    assert((r.fault_flags & TS_FD_FAULT_INTERMITTENT) == 0u);

    assert(ts_fd_process(&s, 50, 100, 0, 0, 0, &r));    /* in-range, no rate */
    assert(r.fault_flags == 0u);
    assert(s.intermittent_events == 1u);                /* continuous: no recount */

    assert(ts_fd_process(&s, -100, 200, 0, 0, 0, &r));  /* range-low edge 2 */
    assert((r.fault_flags & TS_FD_FAULT_RATE) == 0u);   /* no incidental rate */
    assert(s.intermittent_events == 2u);
    assert((r.fault_flags & TS_FD_FAULT_INTERMITTENT) == 0u);

    assert(ts_fd_process(&s, 50, 300, 0, 0, 0, &r));    /* in-range */
    assert(s.intermittent_events == 2u);

    assert(ts_fd_process(&s, -100, 400, 0, 0, 0, &r));  /* range-low edge 3 */
    assert(s.intermittent_events == 3u);
    assert((r.fault_flags & TS_FD_FAULT_INTERMITTENT) != 0u);

    /* 11.6 s after the first episode: the window has expired, so the counter is
     * back to zero (this in-range sample raises no new episode). */
    assert(ts_fd_process(&s, 50, 12000, 0, 0, 0, &r));
    assert(s.intermittent_events == 0u);
    assert((r.fault_flags & TS_FD_FAULT_INTERMITTENT) == 0u);
}

static void test_config_and_wraparound(void)
{
    ts_fd_config c; ts_fd_state s; ts_fd_result r;
    ts_fd_config_default(&c);
    c.min_temp_mC = c.max_temp_mC;
    assert(ts_fd_init(&s, &c) == 0);
    ts_fd_config_default(&c);
    assert(ts_fd_init(&s, &c) == 1);
    assert(ts_fd_process(&s, 25000, UINT32_MAX - 500u, 0, 0, 0, &r));
    assert(ts_fd_tick(&s, 1499u, &r));
    assert((r.fault_flags & TS_FD_FAULT_TIMEOUT) != 0u);
}

/* Regression: a non-monotonic (backward) timestamp must not be read as a huge
 * forward gap. It must be flagged, must not produce a rate/incidental fault,
 * and must leave temporal history intact so the next good sample is clean. */
static void test_non_monotonic_timestamp(void)
{
    ts_fd_config c; ts_fd_state s = make_state(&c); ts_fd_result r;

    assert(ts_fd_process(&s, 25000, 10000, 0, 0, 0, &r));
    assert(r.timestamp_valid == 1u);

    /* Rewind 6 s and jump temperature; old code computed dt = ~2^32 ms and
     * never triggered a rate fault, then poisoned downstream timers. */
    assert(ts_fd_process(&s, 40000, 4000, 0, 0, 0, &r));
    assert(r.timestamp_valid == 0u);
    assert((r.fault_flags & TS_FD_FAULT_RATE) == 0u);
    assert(r.rate_mC_per_s == 0);

    /* History must still reflect the 10000 ms / 25 C baseline afterwards. */
    assert(ts_fd_process(&s, 25000, 10250, 0, 0, 0, &r));
    assert(r.timestamp_valid == 1u);
    assert((r.fault_flags & TS_FD_FAULT_RATE) == 0u);

    /* A backward tick must not fabricate a timeout. */
    assert(ts_fd_process(&s, 25000, 50000, 0, 0, 0, &r));
    assert(ts_fd_tick(&s, 45000, &r));
    assert(r.timestamp_valid == 0u);
    assert((r.fault_flags & TS_FD_FAULT_TIMEOUT) == 0u);
}

/* Regression: reference_error_mC == 0 must be distinguishable from "no
 * reference". reference_present is the authoritative discriminator. */
static void test_reference_sentinel(void)
{
    ts_fd_config c; ts_fd_state s = make_state(&c); ts_fd_result r;

    /* Valid reference, zero error: present=1, error=0, no drift. */
    assert(ts_fd_process(&s, 25000, 0, 0, 1, 25000, &r));
    assert(r.reference_present == 1u);
    assert(r.reference_error_mC == 0);
    assert((r.fault_flags & TS_FD_FAULT_DRIFT) == 0u);

    /* Absent reference: present=0 even though temperature happens to equal the
     * numeric value that would produce a zero error. */
    assert(ts_fd_process(&s, 25000, 250, 0, 0, 25000, &r));
    assert(r.reference_present == 0u);
    assert((r.fault_flags & TS_FD_FAULT_DRIFT) == 0u);
}

/* Regression: the tick flag-state overwrite. A still-active sample-path fault
 * must continue to be counted across a timeout tick, rather than being lost
 * because the tick used to overwrite previous_event_flags with TIMEOUT. */
static void test_tick_does_not_clobber_sample_flags(void)
{
    ts_fd_config c; ts_fd_state s = make_state(&c); ts_fd_result r;

    /* Episode 1: out-of-range sample (range-low rising edge). */
    assert(ts_fd_process(&s, -100, 0, 0, 0, 0, &r));
    assert((r.fault_flags & TS_FD_FAULT_RANGE_LOW) != 0u);
    assert(s.intermittent_events == 1u);

    /* A timeout tick fires while that fault state is still "active". Under the
     * old overwrite defect, this reset previous_event_flags to TIMEOUT and the
     * next genuine out-of-range sample was no longer seen as a rising edge.
     * A timeout tick counts as its own episode here. */
    assert(ts_fd_tick(&s, 2500, &r));
    assert((r.fault_flags & TS_FD_FAULT_TIMEOUT) != 0u);
    assert(s.intermittent_events == 2u);

    /* In-range sample clears the fault (small move, no rate edge), then
     * out-of-range again in-window. That is a genuine third sample episode. */
    assert(ts_fd_process(&s, 50, 3000, 0, 0, 0, &r));
    assert((r.fault_flags & TS_FD_FAULT_RANGE_LOW) == 0u);
    assert(s.intermittent_events == 2u);
    assert(ts_fd_process(&s, -100, 3500, 0, 0, 0, &r));
    assert((r.fault_flags & TS_FD_FAULT_RANGE_LOW) != 0u);
    /* Third distinct episode reaches the limit. This assertion is what fails
     * if a tick ever clobbers the sample-path rising-edge state (it would read
     * as 2, not 3). */
    assert(s.intermittent_events == 3u);
    assert((r.fault_flags & TS_FD_FAULT_INTERMITTENT) != 0u);
}

int main(void)
{
    test_range();
    test_rate();
    test_stuck_only_when_expected();
    test_timeout();
    test_drift_requires_reference();
    test_intermittent();
    test_config_and_wraparound();
    test_non_monotonic_timestamp();
    test_reference_sentinel();
    test_tick_does_not_clobber_sample_flags();
    puts("PASS: ThermoSeal portable fault-detection unit tests");
    return 0;
}
