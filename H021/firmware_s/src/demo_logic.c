#include "demo_logic.h"
#include <string.h>

#define DEMO_LOW_CODE 1200U
#define DEMO_HIGH_CODE 3200U
/* Provisional electrical continuity guard, subject to buffered bench review. */
#define DEMO_MIN_DROP_CODES 16U

int demo_prepare_probe(uint32_t challenge, h017_run_cfg_t *cfg)
{
    if (challenge == 0U || !cfg) return 0;
    memset(cfg, 0, sizeof(*cfg));
    cfg->expected_sample_count = DEMO_PAIR_COUNT;
    cfg->period_us = H017_PERIOD_US;
    cfg->step_count = 5U;
    cfg->steps[0] = (h017_schedule_step_t){0U, DEMO_LOW_CODE, H017_PHASE_BASELINE_LOW, 0U};
    const uint32_t offsets[] = {8U, 32U, 48U, 72U};
    for (uint32_t i = 0; i < 4U; ++i)
    {
        const uint32_t index = (offsets[i] + ((challenge >> (8U * i)) & 7U)) * DEMO_TICKS_PER_SAMPLE;
        const int high = (i % 2U == 0U);
        cfg->steps[i + 1U] = (h017_schedule_step_t){
            index, high ? DEMO_HIGH_CODE : DEMO_LOW_CODE,
            high ? H017_PHASE_STEP_HIGH : H017_PHASE_STEP_LOW, 0U
        };
    }
    return 1;
}

void demo_observe_pair(ts_alarm_state *alarm, const h017_sample_t *pair, uint32_t now_ms)
{
    ts_fd_result result = {0};
    if (!pair)
    {
        result.fault_flags = TS_FD_FAULT_TIMEOUT;
    }
    else
    {
        result.sample_received = 1U;
        result.timestamp_valid = 1U;
        if (pair->adc_excitation <= DEMO_MIN_DROP_CODES || pair->adc_thermistor == 0U)
            result.fault_flags = TS_FD_FAULT_RANGE_LOW;
        else if (pair->adc_excitation >= 4095U || (uint32_t)pair->adc_excitation <= (uint32_t)pair->adc_thermistor + DEMO_MIN_DROP_CODES)
            result.fault_flags = TS_FD_FAULT_RANGE_HIGH;
    }
    result.severity = result.fault_flags ? TS_FD_SEVERITY_CRITICAL : TS_FD_SEVERITY_NONE;
    (void)ts_alarm_observe(alarm, &result, now_ms);
}

int demo_alarm_demand(const ts_alarm_state *alarm, int capture_alarm)
{
    return !alarm || !alarm->config_valid || alarm->latch == TS_ALARM_LATCHED || capture_alarm;
}
