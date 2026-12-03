/* Exercise the proposed Secure callbacks with a virtual clock and LED. */
#include <assert.h>
#include <stdio.h>
#include "../../firmware/secure_app_fault_monitor_wiring.c"

static uint32_t now;
static int led;
uint32_t ts_board_now_ms(void) { return now; }
void ts_board_alarm_set(int active) { led = active; }

int main(void)
{
    ts_app_fault_monitor_init();
    assert(led && !ts_fm_latched(&s_monitor));
    ts_app_capture_alarm(0);
    assert(!led);
    ts_app_fault_monitor_on_sample(25000);
    now = 3000;
    ts_app_fault_monitor_tick();
    assert(led && ts_fm_latched(&s_monitor));
    ts_app_capture_alarm(1); /* Capture still demands alarm, e.g. unenrolled. */
    for (unsigned i = 0; i < 3; ++i) {
        now += 250;
        ts_app_fault_monitor_on_sample(25000);
    }
    ts_app_fault_monitor_tick();
    ts_app_fault_monitor_clear();
    assert(!ts_fm_latched(&s_monitor) && led);
    printf("synthetic first-boot capture demand=%d, detector latch=%d, LED1 demand=%d after clear\n",
           s_capture_alarm, ts_fm_latched(&s_monitor), led);
    ts_app_capture_alarm(0);
    assert(!led);
    return 0;
}
