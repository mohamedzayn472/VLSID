#include "h017_diag.h"
#include "demo_p3.h"
#include "demo_r1_timing.h"
#include "hal_data.h"
#include "vector_data.h"
#include "r_adc.h"
#include "r_dac.h"
#include "r_gpt.h"
#include <arm_cmse.h>
#include <string.h>

/* ============================================================================
 * H-017 Secure Diagnostic Acquisition (Independent of TSW1 Auth/Data Flash)
 * Lifecycle:
 *   1. thermoseal_h017_configure_nsc(): rejects if busy, opens DAC0/ADC0/GPT1/GPT0,
 *      writes initial DAC level, populates pre-run metadata. Timer stays STOPPED.
 *   2. Non-Secure exports @H017_META_START + CSV header.
 *   3. thermoseal_h017_arm_nsc(): starts GPT1 + GPT0 (50 pairs/s).
 *   4. On completion, abort, or any failure: h017_disarm_and_close_internal()
 *      stops timers, sets DAC0 to H017_DAC_SAFE_IDLE_CODE (0 V), closes all
 *      peripherals, and returns state to H017_STATE_IDLE.
 * ============================================================================ */

#define H017_DAC_SAFE_IDLE_CODE (0U)

typedef enum {
    H017_STATE_IDLE       = 0,
    H017_STATE_CONFIGURED = 1,
    H017_STATE_ARMED      = 2
} h017_acq_state_t;

static h017_diag_ctx_t g_h017;
static volatile h017_acq_state_t g_h017_state = H017_STATE_IDLE;
static uint8_t g_dac_open  = 0U;
static uint8_t g_adc_open  = 0U;
static uint8_t g_gpt1_open = 0U;
static uint8_t g_gpt0_open = 0U;

static adc_instance_ctrl_t g_h017_adc_ctrl;
static const adc_extended_cfg_t g_h017_adc_ext = {
    .add_average_count   = ADC_ADD_OFF,
    .clearing            = ADC_CLEAR_AFTER_READ_ON,
    .trigger             = ADC_START_SOURCE_DISABLED, /* GPT0 ISR starts scans in software. */
    .trigger_group_b     = ADC_START_SOURCE_DISABLED,
    .double_trigger_mode = ADC_DOUBLE_TRIGGER_DISABLED,
    .adc_vref_control    = ADC_VREF_CONTROL_VREFH,
    .enable_adbuf        = 0,
    .window_a_irq        = FSP_INVALID_VECTOR,
    .window_a_ipl        = BSP_IRQ_DISABLED,
    .window_b_irq        = FSP_INVALID_VECTOR,
    .window_b_ipl        = BSP_IRQ_DISABLED,
};


void h017_adc0_scan_end_cb(adc_callback_args_t *p_args);
void h017_gpt0_cycle_end_cb(timer_callback_args_t *p_args);

static const adc_cfg_t g_h017_adc_cfg = {
    .unit             = 0,
    .mode             = ADC_MODE_SINGLE_SCAN,
    .resolution       = ADC_RESOLUTION_12_BIT,
    .alignment        = (adc_alignment_t)ADC_ALIGNMENT_RIGHT,
    .trigger          = ADC_TRIGGER_SOFTWARE,
    .p_callback       = h017_adc0_scan_end_cb,
    .p_context        = &g_h017,
    .p_extend         = &g_h017_adc_ext,
    .scan_end_irq     = VECTOR_NUMBER_ADC0_SCAN_END,
    .scan_end_ipl     = (2),
    .scan_end_b_irq   = FSP_INVALID_VECTOR,
    .scan_end_b_ipl   = BSP_IRQ_DISABLED,
};
static const adc_channel_cfg_t g_h017_adc_ch_cfg = {
    .scan_mask           = ADC_MASK_CHANNEL_0 | ADC_MASK_CHANNEL_1,
    .scan_mask_group_b   = 0U,
    .priority_group_a    = ADC_GROUP_A_PRIORITY_OFF,
    .add_mask            = 0U,
    .sample_hold_mask    = 0U,
    .sample_hold_states  = 24U,
    .p_window_cfg        = NULL,
};

static dac_instance_ctrl_t g_h017_dac_ctrl;
static const dac_extended_cfg_t g_h017_dac_ext = {
    .enable_charge_pump = false,
    .data_format        = DAC_DATA_FORMAT_FLUSH_RIGHT,
};
static const dac_cfg_t g_h017_dac_cfg = {
    .channel            = 0,
    .ad_da_synchronized = false,
    .p_extend           = &g_h017_dac_ext,
};

static gpt_instance_ctrl_t g_h017_gpt0_ctrl;
static const gpt_extended_cfg_t g_h017_gpt_ext = {
    .gtioca = { .output_enabled = false, .stop_level = GPT_PIN_LEVEL_LOW },
    .gtiocb = { .output_enabled = false, .stop_level = GPT_PIN_LEVEL_LOW },
    .start_source        = (gpt_source_t)0,
    .stop_source         = (gpt_source_t)0,
    .clear_source        = (gpt_source_t)0,
    .count_up_source     = (gpt_source_t)0,
    .count_down_source   = (gpt_source_t)0,
    .capture_a_source    = (gpt_source_t)0,
    .capture_b_source    = (gpt_source_t)0,
    .capture_a_ipl       = BSP_IRQ_DISABLED,
    .capture_b_ipl       = BSP_IRQ_DISABLED,
    .capture_a_irq       = FSP_INVALID_VECTOR,
    .capture_b_irq       = FSP_INVALID_VECTOR,
    .compare_match_value = { 0U, 0U },
    .compare_match_status = 0U,
    .capture_filter_gtioca = GPT_CAPTURE_FILTER_NONE,
    .capture_filter_gtiocb = GPT_CAPTURE_FILTER_NONE,
    .p_pwm_cfg           = NULL,
    .gtior_setting.gtior = 0U,
};
static const timer_cfg_t g_h017_gpt0_cfg = {
    .mode                = TIMER_MODE_PERIODIC,
    .period_counts       = 31250U, /* 20,000 us at PCLKD = 100 MHz divided by 64 */
    .duty_cycle_counts   = 0U,
    .source_div          = TIMER_SOURCE_DIV_64,
    .channel             = 0,
    .p_callback          = h017_gpt0_cycle_end_cb,
    .p_context           = &g_h017,
    .p_extend            = &g_h017_gpt_ext,
    .cycle_end_ipl       = (1),
    .cycle_end_irq       = VECTOR_NUMBER_GPT0_COUNTER_OVERFLOW,
};

static gpt_instance_ctrl_t g_h017_gpt1_ctrl;
static const timer_cfg_t g_h017_gpt1_cfg = {
    .mode                = TIMER_MODE_PERIODIC,
    .period_counts       = 65536U, /* Full 16-bit GPT1 cycle */
    .duty_cycle_counts   = 0U,
    .source_div          = TIMER_SOURCE_DIV_1024,
    .channel             = 1,
    .p_callback          = NULL,
    .p_context           = NULL,
    .p_extend            = &g_h017_gpt_ext,
    .cycle_end_ipl       = BSP_IRQ_DISABLED,
    .cycle_end_irq       = FSP_INVALID_VECTOR,
};

static uint16_t g_ts_last_raw = 0U;
static uint64_t g_ts_accum_ticks = 0ULL;
static uint64_t g_last_tick_us;
static volatile demo_p3_t g_p3;
static volatile uint32_t g_p3_errors;
static uint8_t g_restore_pending, g_before0, g_before1;
/* Any uncertain cleanup blocks further excitation until reviewed reset. */
volatile uint32_t g_demo_cleanup_latched;
static void cleanup_failure(void) {
    ++g_p3_errors;
    g_demo_cleanup_latched = 1U;
}

static int demo_p3_configure(void) {
    R_ADC0_Type *reg = g_h017_adc_ctrl.p_reg;
    g_before0 = reg->ADSSTR[0]; g_before1 = reg->ADSSTR[1];
    g_restore_pending = 1U;
    const uint32_t clock = R_FSP_SystemClockHzGet(FSP_PRIV_CLOCK_PCLKC);
    if (clock != 50000000U || reg->ADANSA[0] != 3U) return 0;
    adc_sample_state_t st = {.reg_id = ADC_SAMPLE_STATE_CHANNEL_0, .num_states = 255U};
    if (R_ADC_SampleStateCountSet(&g_h017_adc_ctrl, &st) != FSP_SUCCESS) return 0;
    st.reg_id = ADC_SAMPLE_STATE_CHANNEL_1;
    if (R_ADC_SampleStateCountSet(&g_h017_adc_ctrl, &st) != FSP_SUCCESS) return 0;
    return reg->ADSSTR[0] == 255U && reg->ADSSTR[1] == 255U && reg->ADANSA[0] == 3U;
}

static void demo_p3_restore(void) {
    if (!g_restore_pending) return;
    R_ADC0_Type *reg = g_h017_adc_ctrl.p_reg;
    if (R_ADC_ScanStop(&g_h017_adc_ctrl) != FSP_SUCCESS) { cleanup_failure(); return; }
    reg->ADSSTR[0] = g_before0; reg->ADSSTR[1] = g_before1; reg->ADANSA[0] = 3U;
    if (reg->ADSSTR[0] != g_before0 || reg->ADSSTR[1] != g_before1 || reg->ADANSA[0] != 3U) cleanup_failure();
    g_restore_pending = 0U;
}


static uint64_t h017_read_timestamp_us(void) {
    timer_status_t st;
    if (R_GPT_StatusGet(&g_h017_gpt1_ctrl, &st) != FSP_SUCCESS) {
        ++g_p3_errors;
        return demo_r1_ticks_us(g_ts_accum_ticks);
    }
    /* GPT1 at /1024 wraps after 671.089 ms. Longer stalls can still alias. */
    uint16_t now = (uint16_t)st.counter;
    uint16_t delta = demo_r1_tick_delta(now, g_ts_last_raw);
    g_ts_last_raw = now;
    g_ts_accum_ticks += (uint64_t)delta;
    return demo_r1_ticks_us(g_ts_accum_ticks);
}

static int h017_dac_write_cb(void *ctx, uint16_t dac_code) {
    (void)ctx;
    if (!g_dac_open) return -1;
    if (R_DAC_Write(&g_h017_dac_ctrl, dac_code) != FSP_SUCCESS) return -1;
    return g_h017_dac_ctrl.p_reg->DADR[0] == dac_code ? 0 : -1;
}

static void h017_stop_timers_and_safe_dac(uint8_t completed_cleanly) {
    g_h017_state = H017_STATE_IDLE; /* ignore late callbacks before stopping */
    if (g_gpt0_open && R_GPT_Stop(&g_h017_gpt0_ctrl) != FSP_SUCCESS) cleanup_failure();
    if (g_gpt1_open && R_GPT_Stop(&g_h017_gpt1_ctrl) != FSP_SUCCESS) cleanup_failure();
    if (g_dac_open && h017_dac_write_cb(NULL, H017_DAC_SAFE_IDLE_CODE) != 0) cleanup_failure();
    h017_finish_run(&g_h017, (uint8_t)(completed_cleanly && !g_p3_errors));
}

static void h017_disarm_and_close_internal(uint8_t completed_cleanly) {
    uint32_t primask = __get_PRIMASK();
    __disable_irq();
    g_h017_state = H017_STATE_IDLE;
    if (g_h017.active || !completed_cleanly) h017_stop_timers_and_safe_dac(completed_cleanly);
    __set_PRIMASK(primask);
    if (g_gpt0_open) {
        if (R_GPT_Close(&g_h017_gpt0_ctrl) != FSP_SUCCESS) cleanup_failure();
        else g_gpt0_open = 0U;
    }
    if (g_gpt1_open) {
        if (R_GPT_Close(&g_h017_gpt1_ctrl) != FSP_SUCCESS) cleanup_failure();
        else g_gpt1_open = 0U;
    }
    if (g_adc_open) {
        demo_p3_restore();
        if (R_ADC_Close(&g_h017_adc_ctrl) != FSP_SUCCESS) cleanup_failure();
        else g_adc_open = 0U;
    }
    if (g_dac_open) {
        if (R_DAC_Stop(&g_h017_dac_ctrl) != FSP_SUCCESS ||
            g_h017_dac_ctrl.p_reg->DACR_b.DAOE0 != 0U) cleanup_failure();
        if (R_DAC_Close(&g_h017_dac_ctrl) != FSP_SUCCESS) cleanup_failure();
        else g_dac_open = 0U;
    }
    g_h017_state = H017_STATE_IDLE;
}

/* Fixed P3; no debugger-selected mode or 1500-pair-only accumulator. */
static void p3_abort(void) {
    ++g_p3_errors;
    g_h017_state = H017_STATE_IDLE;
    g_p3.busy = 0U;
    h017_stop_timers_and_safe_dac(0U);
    if (g_adc_open && R_ADC_ScanStop(&g_h017_adc_ctrl) != FSP_SUCCESS) cleanup_failure();
}

static void p3_start(void) {
    uint16_t mask = demo_p3_mask(&g_p3);
    g_h017_adc_ctrl.p_reg->ADANSA[0] = mask;
    if (g_h017_adc_ctrl.p_reg->ADANSA[0] != mask ||
        R_ADC_ScanStart(&g_h017_adc_ctrl) != FSP_SUCCESS) { p3_abort(); return; }
    ++g_p3.starts;
}

void h017_gpt0_cycle_end_cb(timer_callback_args_t *p_args) {
    (void)p_args;
    if (g_h017_state != H017_STATE_ARMED) return;
    uint64_t now_us = h017_read_timestamp_us();
    uint64_t elapsed = now_us - g_last_tick_us;
    /* Provisional gross timing guard, not a measured latency qualification. */
    if (g_p3_errors || g_p3.busy || g_h017.scan_pending || !demo_r1_tick_ok(elapsed)) {
        p3_abort(); return;
    }
    g_last_tick_us = now_us;
    h017_tick_action_t act = h017_on_timer_tick(&g_h017, now_us, h017_dac_write_cb, NULL);
    if (act == H017_TICK_START_ADC) {
        if (g_h017.meta.dac_write_failures || !demo_p3_begin(&g_p3)) { p3_abort(); return; }
        p3_start();
    } else if (act == H017_TICK_DONE) {
        h017_stop_timers_and_safe_dac(1U);
    }
}

void h017_adc0_scan_end_cb(adc_callback_args_t *p_args) {
    /* GPT0 has higher priority. Serialize stage transitions against its ISR. */
    uint32_t primask = __get_PRIMASK();
    __disable_irq();
    if (g_h017_state == H017_STATE_ARMED) {
        uint16_t value = 0U, a0 = 0U, a1 = 0U;
        if (!p_args || p_args->event != ADC_EVENT_SCAN_COMPLETE || !g_p3.busy ||
            R_ADC_Read(&g_h017_adc_ctrl, g_p3.stage < 2U ? ADC_CHANNEL_0 : ADC_CHANNEL_1,
                       &value) != FSP_SUCCESS) {
            p3_abort();
        } else {
            int result = demo_p3_accept(&g_p3, value, &a0, &a1);
            if (result < 0) p3_abort();
            else if (result == 0) p3_start();
            else {
                uint64_t now_us = h017_read_timestamp_us();
                if (g_p3_errors || !demo_r1_pair_ok(now_us - g_last_tick_us)) p3_abort();
                else {
                    int done = h017_on_adc_scan_end(&g_h017, a0, a1, now_us, h017_dac_write_cb, NULL);
                    if (g_h017.meta.buffer_overruns || g_h017.meta.dac_write_failures) p3_abort();
                    else if (done) h017_stop_timers_and_safe_dac(1U);
                }
            }
        }
    }
    __set_PRIMASK(primask);
}

static int32_t demo_h017_configure(const h017_run_cfg_t *cfg) {
    if (g_h017_state != H017_STATE_IDLE) {
        return -10; /* BUSY: reject second start while configured or armed */
    }

    if (g_demo_cleanup_latched || g_dac_open || g_adc_open || g_gpt0_open || g_gpt1_open) return -14;
    if (R_FSP_SystemClockHzGet(FSP_PRIV_CLOCK_PCLKD) != 100000000U) return -15;
    g_ts_last_raw = 0U;
    g_ts_accum_ticks = 0ULL;
    g_last_tick_us = 0ULL;
    g_p3 = (demo_p3_t){0};
    g_p3_errors = 0U;
    g_restore_pending = 0U;

    if (R_DAC_Open(&g_h017_dac_ctrl, &g_h017_dac_cfg) != FSP_SUCCESS) {
        return -2;
    }
    g_dac_open = 1U;
    if (h017_dac_write_cb(NULL, H017_DAC_SAFE_IDLE_CODE) != 0 ||
        R_DAC_Start(&g_h017_dac_ctrl) != FSP_SUCCESS) {
        h017_disarm_and_close_internal(0U);
        return -2;
    }
    if (h017_diag_init(&g_h017, cfg, h017_dac_write_cb, NULL) != 0) {
        h017_disarm_and_close_internal(0U);
        return -3;
    }
    if (R_ADC_Open(&g_h017_adc_ctrl, &g_h017_adc_cfg) != FSP_SUCCESS) {
        h017_disarm_and_close_internal(0U);
        return -5;
    }
    g_adc_open = 1U;
    if (R_ADC_ScanCfg(&g_h017_adc_ctrl, &g_h017_adc_ch_cfg) != FSP_SUCCESS) {
        h017_disarm_and_close_internal(0U);
        return -5;
    }
    if (!demo_p3_configure()) {
        ++g_p3_errors;
        h017_disarm_and_close_internal(0U);
        return -13;
    }
    if (R_GPT_Open(&g_h017_gpt1_ctrl, &g_h017_gpt1_cfg) != FSP_SUCCESS) {
        h017_disarm_and_close_internal(0U);
        return -6;
    }
    g_gpt1_open = 1U;
    if (R_GPT_Open(&g_h017_gpt0_ctrl, &g_h017_gpt0_cfg) != FSP_SUCCESS) {
        h017_disarm_and_close_internal(0U);
        return -6;
    }
    g_gpt0_open = 1U;

    g_h017_state = H017_STATE_CONFIGURED;
    return 0;
}

static int32_t demo_h017_arm(void) {
    if (g_h017_state != H017_STATE_CONFIGURED) {
        return -11;
    }
    g_h017_state = H017_STATE_ARMED;
    if (R_GPT_Start(&g_h017_gpt1_ctrl) != FSP_SUCCESS ||
        R_GPT_Start(&g_h017_gpt0_ctrl) != FSP_SUCCESS) {
        h017_disarm_and_close_internal(0U);
        return -12;
    }
    return 0;
}

#include "demo_adc.inc"

/* Fault path: RAM latch only, no reset/retained logging/flash. Best effort DAC idle. */
extern volatile uint32_t g_r2_fault_latched;
void HardFault_Handler(void);
void SecureFault_Handler(void);
static void r2_fault_stop(void) {
 __disable_irq();g_r2_fault_latched=1U;g_h017_state=H017_STATE_IDLE;
 if(g_dac_open && g_h017_dac_ctrl.p_reg) {
   g_h017_dac_ctrl.p_reg->DADR[0]=0U;
   g_h017_dac_ctrl.p_reg->DACR_b.DAOE0=0U;
 }
 (void)R_IOPORT_PinWrite(&g_ioport_ctrl,BSP_IO_PORT_01_PIN_04,BSP_IO_LEVEL_HIGH);
 __DSB();for(;;){__NOP();}
}
void HardFault_Handler(void){r2_fault_stop();}
void SecureFault_Handler(void){r2_fault_stop();}
