#ifndef THERMOSEAL_DEMO_LOGIC_H
#define THERMOSEAL_DEMO_LOGIC_H

#include "alarm_policy.h"
#include "h017_diag.h"
#include "window.h"

#define DEMO_SAMPLE_COUNT 96U
#define DEMO_SAMPLE_PERIOD_US 500000U
#define DEMO_TICKS_PER_SAMPLE (DEMO_SAMPLE_PERIOD_US / H017_PERIOD_US)
#define DEMO_PAIR_COUNT (DEMO_SAMPLE_COUNT * DEMO_TICKS_PER_SAMPLE)

int demo_prepare_probe(uint32_t challenge, h017_run_cfg_t *cfg);
void demo_observe_pair(ts_alarm_state *alarm, const h017_sample_t *pair, uint32_t now_ms);
int demo_alarm_demand(const ts_alarm_state *alarm, int capture_alarm);

#endif
