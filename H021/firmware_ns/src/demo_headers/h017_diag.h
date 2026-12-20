#ifndef THERMOSEAL_H017_DIAG_H
#define THERMOSEAL_H017_DIAG_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define H017_RING_CAP          (32U)
#define H017_MAX_SCHED_STEPS   (8U)
#define H017_MAX_DAC_EVENTS    (8U)
#define H017_ID_STR_LEN        (24U)
#define H017_PERIOD_US         (20000U) /* 50 pairs/s */

/* PROVISIONAL phase values until teammate's analyzer source is available */
typedef enum {
    H017_PHASE_BASELINE_LOW = 0,
    H017_PHASE_STEP_HIGH    = 1,
    H017_PHASE_STEP_LOW     = 2,
    H017_PHASE_COOLDOWN     = 3,
    H017_PHASE_RETURN_LOW   = 4
} h017_phase_t;

/* PROVISIONAL status values until teammate's analyzer source is available */
typedef enum {
    H017_STATUS_OK              = 0,
    H017_STATUS_TRANSITION      = 1, /* First scan after a DAC step change */
    H017_STATUS_DAC_WRITE_FAIL  = 2, /* DAC write failed ahead of this scan */
    H017_STATUS_INCOMPLETE_SCAN = 3,
    H017_STATUS_OVERRUN         = 4
} h017_status_t;

typedef enum {
    H017_TICK_IDLE      = 0,
    H017_TICK_START_ADC = 1, /* Metadata ready -> caller may start ADC scan */
    H017_TICK_DONE      = 2  /* All expected scans accounted for -> stop timer */
} h017_tick_action_t;

typedef struct {
    uint32_t start_sample_index;
    uint16_t dac_code;
    uint8_t  phase_id;
    uint8_t  reserved;
} h017_schedule_step_t;

typedef struct {
    char     run_id[H017_ID_STR_LEN];
    char     sensor_id[H017_ID_STR_LEN];
    char     lot_id[H017_ID_STR_LEN];
    char     socket_id[H017_ID_STR_LEN];
    uint32_t cycle_id;
    uint32_t start_sample_index;
    uint32_t expected_sample_count;
    uint32_t period_us;
    uint32_t step_count;
    h017_schedule_step_t steps[H017_MAX_SCHED_STEPS];
} h017_run_cfg_t;

typedef struct {
    uint32_t sample_index;
    uint64_t timestamp_us;
    uint16_t dac_code;
    uint16_t adc_excitation;
    uint16_t adc_thermistor;
    uint8_t  phase_id;
    uint8_t  status_id;
} h017_sample_t;

typedef struct {
    uint32_t sample_index;
    uint64_t timestamp_us;
    uint16_t dac_code;
    uint8_t  phase_id;
    uint8_t  reserved;
} h017_dac_event_t;

typedef struct {
    char     run_id[H017_ID_STR_LEN];
    char     sensor_id[H017_ID_STR_LEN];
    char     lot_id[H017_ID_STR_LEN];
    char     socket_id[H017_ID_STR_LEN];
    uint32_t cycle_id;
    uint32_t start_sample_index;
    uint32_t expected_sample_count;
    uint32_t period_us;
    uint8_t  adc_bits;
    uint8_t  provisional_schema;
    uint16_t adc_vref_nominal_mv;
    uint16_t adc_count_min;
    uint16_t adc_count_max;
    uint32_t planned_step_count;
    h017_schedule_step_t planned_steps[H017_MAX_SCHED_STEPS];
    uint32_t applied_dac_count;
    h017_dac_event_t applied_dac[H017_MAX_DAC_EVENTS];
    uint32_t scheduled_scans;
    uint32_t emitted_pair_count;
    uint32_t incomplete_scans;
    uint32_t buffer_overruns;
    uint32_t dac_write_failures;
    uint8_t  run_complete;
    uint8_t  reserved[3];
} h017_run_meta_t;

typedef struct {
    h017_run_cfg_t  cfg;
    h017_run_meta_t meta;
    h017_sample_t   ring[H017_RING_CAP];
    volatile uint32_t head;
    volatile uint32_t tail;
    uint32_t next_sample_index;
    uint32_t pending_sample_index;
    uint64_t pending_timestamp_us;
    uint16_t current_dac_code;
    uint16_t pending_dac_code;
    uint8_t  current_phase_id;
    uint8_t  pending_phase_id;
    uint8_t  next_sample_status;
    uint8_t  pending_status_id;
    uint8_t  dac_staged_for_index;
    uint8_t  scan_pending;
    uint8_t  active;
} h017_diag_ctx_t;

typedef int (*h017_dac_write_fn)(void *ctx, uint16_t dac_code);

int h017_diag_init(h017_diag_ctx_t *ctx, const h017_run_cfg_t *cfg,
                   h017_dac_write_fn dac_fn, void *dac_ctx);

/* 1. Assigns scheduled sample_index and timestamp_us BEFORE ADC scan starts.
 * 2. Returns H017_TICK_START_ADC when ready for software R_ADC_ScanStart(),
 *    or H017_TICK_DONE when all expected scans are accounted for. */
h017_tick_action_t h017_on_timer_tick(h017_diag_ctx_t *ctx, uint64_t now_us,
                                      h017_dac_write_fn dac_fn, void *dac_ctx);

/* Called when ADC0 two-channel scan completes (AN000=exc, AN001=therm).
 * Stages any DAC change for the NEXT scan ahead of its trigger.
 * Returns 1 if this was the final expected scan (caller should stop timer), else 0. */
int h017_on_adc_scan_end(h017_diag_ctx_t *ctx, uint16_t adc_exc, uint16_t adc_therm,
                         uint64_t now_us, h017_dac_write_fn dac_fn, void *dac_ctx);

int h017_pop_sample(h017_diag_ctx_t *ctx, h017_sample_t *out);
void h017_finish_run(h017_diag_ctx_t *ctx, uint8_t completed_cleanly);

const char *h017_phase_str(uint8_t phase_id);
const char *h017_status_str(uint8_t status_id);

size_t h017_format_csv_header(char *buf, size_t cap);
size_t h017_format_csv_row(const h017_run_meta_t *meta, const h017_sample_t *s, char *buf, size_t cap);
size_t h017_format_meta_start_json(const h017_run_meta_t *meta, char *buf, size_t cap);
size_t h017_format_meta_end_json(const h017_run_meta_t *meta, uint32_t uart_tx_errors,
                                 uint32_t uart_tx_timeouts, char *buf, size_t cap);

#ifdef __cplusplus
}
#endif

#endif /* THERMOSEAL_H017_DIAG_H */
