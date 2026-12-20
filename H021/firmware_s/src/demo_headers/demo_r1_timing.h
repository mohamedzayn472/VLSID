#ifndef DEMO_R1_TIMING_H
#define DEMO_R1_TIMING_H
#include <stdint.h>
/* GPT1 /1024 at 100 MHz PCLKD; one tick = 10.24 us. */
static inline uint16_t demo_r1_tick_delta(uint16_t now, uint16_t last) { return (uint16_t)(now-last); }
static inline uint64_t demo_r1_ticks_us(uint64_t ticks) { return ticks*256ULL/25ULL; }
/* Proposed guards, subject to target timing validation; not qualified bounds. */
static inline int demo_r1_tick_ok(uint64_t elapsed_us) { return elapsed_us >= 18000ULL && elapsed_us <= 22000ULL; }
static inline int demo_r1_pair_ok(uint64_t elapsed_us) { return elapsed_us <= 5000ULL; }
#endif
