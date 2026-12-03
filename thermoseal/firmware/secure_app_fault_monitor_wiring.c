/*
 * PROPOSED Secure-application wiring for the fault detector + alarm policy.
 *
 * NOT APPROVED. NOT INTEGRATED. This file is not part of any RA6E2 project and
 * is compiled only by host/tests/check_fault_monitor_build.c to prove that the
 * proposed call sites are consistent, warning-free C11 and that they also build
 * for Cortex-M33 with CMSE enabled.
 *
 * What the real Secure scheduler must do:
 *   1. Call ts_fm_init() once at boot, with calibrated values once they exist.
 *   2. On every acquired sample, convert the ADC reading to signed milli-degrees
 *      Celsius and call ts_fm_on_sample() with the same monotonic millisecond
 *      counter that the periodic task uses.
 *   3. Call ts_fm_tick() from the periodic task even when no sample arrived.
 *   4. Wrap each probe's thermal response window in ts_fm_excitation_begin()/
 *      ts_fm_excitation_end(), and wrap the known gap between probes in
 *      ts_fm_pause()/ts_fm_resume().
 *   5. Map `latched` onto Secure LED1 under the approved latch policy.
 *
 * The detector result, the alarm state and the authentication verdict stay
 * separate. Nothing in this file touches TSW1 v1, capture.c, gateway.c or
 * hmac_sha256.c.
 */
#include <stdint.h>

#include "fault_monitor.h"

#if defined(__ARM_FEATURE_CMSE) && (__ARM_FEATURE_CMSE == 3U)
#include <arm_cmse.h>
#endif

/* One monitor for the whole Secure application. */
static ts_fm s_monitor;

/* Defined by the board layer; declared here so the wiring is complete. */
extern uint32_t ts_board_now_ms(void);
extern void ts_board_alarm_set(int active);

/* Serialize these hooks in the Secure application task. Bind io.alarm to
 * ts_app_capture_alarm. Capture starts fail-safe until it reports success. */
static int s_capture_alarm = 1;

static void update_alarm_output(void)
{
    ts_board_alarm_set(s_capture_alarm || ts_fm_latched(&s_monitor));
}

void ts_app_capture_alarm(int active)
{
    s_capture_alarm = active != 0;
    update_alarm_output();
}

void ts_app_fault_monitor_init(void)
{
    ts_fm_config cfg;
    ts_fd_config_default(&cfg.fd);
    ts_alarm_config_default(&cfg.alarm);
    /* Calibrate after the first real trace. Reference drift stays disabled by
     * passing reference_valid = 0 until an independent reference exists. */
    (void)ts_fm_init(&s_monitor, &cfg);
    ts_app_capture_alarm(1);
}

void ts_app_fault_monitor_excitation_begin(void)
{
    (void)ts_fm_excitation_begin(&s_monitor, ts_board_now_ms());
}

void ts_app_fault_monitor_excitation_end(void)
{
    ts_fm_excitation_end(&s_monitor);
}

void ts_app_fault_monitor_pause(void)
{
    (void)ts_fm_pause(&s_monitor, ts_board_now_ms());
}

void ts_app_fault_monitor_resume(void)
{
    (void)ts_fm_resume(&s_monitor, ts_board_now_ms());
}

/* Called once per converted sample. `temp_mC` is the signed milli-degree
 * Celsius value; `now_ms` is the one monotonic counter. */
void ts_app_fault_monitor_on_sample(int32_t temp_mC)
{
    ts_fd_result result;

    (void)ts_fm_on_sample(&s_monitor, temp_mC, ts_board_now_ms(), 0, 0,
                          &result, 0);
    update_alarm_output();
}

/* Called from the periodic task whether or not a sample arrived. */
void ts_app_fault_monitor_tick(void)
{
    ts_fd_result result;

    (void)ts_fm_tick(&s_monitor, ts_board_now_ms(), &result, 0);
    update_alarm_output();
}

/* Secure local operator clear. */
void ts_app_fault_monitor_clear(void)
{
    (void)ts_fm_request_clear(&s_monitor, ts_board_now_ms(), 0);
    update_alarm_output();
}
