/* Compile-only check for the proposed Secure wiring (secure_app_fault_monitor_wiring.c).
 *
 * This TU exists to make the wiring a build-tested artefact: it must compile
 * with -Wall -Wextra -Werror on the host AND with -mcmse for Cortex-M33. It is
 * not linked and it is not a board test.
 */
#include <stdint.h>

#include "../firmware/secure_app_fault_monitor_wiring.c"

void ts_app_fault_monitor_init(void);
void ts_app_fault_monitor_on_sample(int32_t temp_mC);
void ts_app_fault_monitor_tick(void);
void ts_app_fault_monitor_clear(void);
void ts_app_fault_monitor_excitation_begin(void);
void ts_app_fault_monitor_excitation_end(void);
void ts_app_fault_monitor_pause(void);
void ts_app_fault_monitor_resume(void);

/* Board stubs so this TU is self-contained; never linked into an image. */
static uint32_t s_fake_now;
uint32_t ts_board_now_ms(void) { return s_fake_now; }
void ts_board_alarm_set(int active) { (void)active; }

int main(void)
{
    ts_app_fault_monitor_init();
    ts_app_fault_monitor_excitation_begin();
    ts_app_fault_monitor_on_sample(25000);
    s_fake_now = 250u;
    ts_app_fault_monitor_tick();
    ts_app_fault_monitor_excitation_end();
    ts_app_fault_monitor_pause();
    s_fake_now = 5000u;
    ts_app_fault_monitor_tick();
    ts_app_fault_monitor_resume();
    ts_app_fault_monitor_on_sample(25100);
    ts_app_fault_monitor_clear();
    return 0;
}
