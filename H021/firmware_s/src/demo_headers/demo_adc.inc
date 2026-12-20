/* Included in the isolated H-017 acquisition translation unit. */
#include "demo_logic.h"

int32_t demo_adc_start(const h017_run_cfg_t *cfg);
int32_t demo_adc_next(h017_sample_t *pair);
int demo_adc_finish(unsigned rows);

int32_t demo_adc_start(const h017_run_cfg_t *cfg)
{
    int32_t status = demo_h017_configure(cfg);
    return status ? status : demo_h017_arm();
}

int32_t demo_adc_next(h017_sample_t *pair)
{
    if (g_p3_errors) return -1;
    if (h017_pop_sample(&g_h017, pair)) return 1;
    return g_h017.meta.run_complete ? -1 : 0;
}

int demo_adc_finish(unsigned rows)
{
    const int clean = g_h017.meta.run_complete && rows == DEMO_PAIR_COUNT &&
                      g_h017.meta.scheduled_scans == DEMO_PAIR_COUNT &&
                      g_h017.meta.emitted_pair_count == DEMO_PAIR_COUNT &&
                      g_h017.meta.incomplete_scans == 0U &&
                      g_h017.meta.buffer_overruns == 0U &&
                      g_h017.meta.dac_write_failures == 0U &&
                      g_p3_errors == 0U && !g_p3.busy &&
                      g_p3.pairs == DEMO_PAIR_COUNT && g_p3.starts == 4U * DEMO_PAIR_COUNT;
    h017_disarm_and_close_internal((uint8_t)clean);
    return clean && g_p3_errors == 0U;
}
