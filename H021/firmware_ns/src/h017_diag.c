#include "h017_diag.h"
#include <stdio.h>
#include <string.h>

const char *h017_phase_str(uint8_t phase_id) {
    switch (phase_id) {
        case H017_PHASE_BASELINE_LOW: return "baseline_low";
        case H017_PHASE_STEP_HIGH:    return "step_high";
        case H017_PHASE_STEP_LOW:     return "step_low";
        case H017_PHASE_COOLDOWN:     return "cooldown";
        case H017_PHASE_RETURN_LOW:   return "return_low";
        default:                      return "unknown";
    }
}

const char *h017_status_str(uint8_t status_id) {
    switch (status_id) {
        case H017_STATUS_OK:              return "ok";
        case H017_STATUS_TRANSITION:      return "transition";
        case H017_STATUS_DAC_WRITE_FAIL:  return "dac_write_failed";
        case H017_STATUS_INCOMPLETE_SCAN: return "incomplete_scan";
        case H017_STATUS_OVERRUN:         return "overrun";
        default:                          return "unknown";
    }
}

static void record_dac_event(h017_diag_ctx_t *ctx, uint32_t sample_index,
                             uint64_t timestamp_us, uint16_t dac_code, uint8_t phase_id) {
    if (ctx->meta.applied_dac_count < H017_MAX_DAC_EVENTS) {
        h017_dac_event_t *ev = &ctx->meta.applied_dac[ctx->meta.applied_dac_count++];
        ev->sample_index = sample_index;
        ev->timestamp_us = timestamp_us;
        ev->dac_code     = dac_code;
        ev->phase_id     = phase_id;
    }
}

/* Stage any scheduled DAC transition ahead of target_idx.
 * Records into applied_dac[] ONLY if dac_fn() succeeds. */
static void stage_dac_for_index(h017_diag_ctx_t *ctx, uint32_t target_idx,
                                uint64_t now_us, h017_dac_write_fn dac_fn, void *dac_ctx) {
    if (ctx->dac_staged_for_index) return;
    ctx->dac_staged_for_index = 1U;
    ctx->next_sample_status = H017_STATUS_OK;

    for (uint32_t i = 0U; i < ctx->cfg.step_count; ++i) {
        if (ctx->cfg.steps[i].start_sample_index == target_idx) {
            uint16_t new_dac = ctx->cfg.steps[i].dac_code;
            uint8_t  new_ph  = ctx->cfg.steps[i].phase_id;
            if (dac_fn && dac_fn(dac_ctx, new_dac) != 0) {
                ctx->meta.dac_write_failures++;
                ctx->next_sample_status = H017_STATUS_DAC_WRITE_FAIL;
                return;
            }
            ctx->current_dac_code = new_dac;
            ctx->current_phase_id = new_ph;
            record_dac_event(ctx, target_idx, now_us, new_dac, new_ph);
            if (target_idx > ctx->cfg.start_sample_index) {
                ctx->next_sample_status = H017_STATUS_TRANSITION;
            }
            return;
        }
    }
}

int h017_diag_init(h017_diag_ctx_t *ctx, const h017_run_cfg_t *cfg,
                   h017_dac_write_fn dac_fn, void *dac_ctx) {
    if (!ctx || !cfg || cfg->expected_sample_count == 0U ||
        cfg->step_count == 0U || cfg->step_count > H017_MAX_SCHED_STEPS) {
        return -1;
    }
    memset(ctx, 0, sizeof(*ctx));
    ctx->cfg = *cfg;
    if (ctx->cfg.period_us == 0U) {
        ctx->cfg.period_us = H017_PERIOD_US;
    }

    memcpy(ctx->meta.run_id, ctx->cfg.run_id, H017_ID_STR_LEN);
    memcpy(ctx->meta.sensor_id, ctx->cfg.sensor_id, H017_ID_STR_LEN);
    memcpy(ctx->meta.lot_id, ctx->cfg.lot_id, H017_ID_STR_LEN);
    memcpy(ctx->meta.socket_id, ctx->cfg.socket_id, H017_ID_STR_LEN);
    ctx->meta.run_id[H017_ID_STR_LEN - 1U] = '\0';
    ctx->meta.sensor_id[H017_ID_STR_LEN - 1U] = '\0';
    ctx->meta.lot_id[H017_ID_STR_LEN - 1U] = '\0';
    ctx->meta.socket_id[H017_ID_STR_LEN - 1U] = '\0';

    ctx->meta.cycle_id              = ctx->cfg.cycle_id;
    ctx->meta.start_sample_index    = ctx->cfg.start_sample_index;
    ctx->meta.expected_sample_count = ctx->cfg.expected_sample_count;
    ctx->meta.period_us             = ctx->cfg.period_us;
    ctx->meta.adc_bits              = 12U;
    ctx->meta.provisional_schema    = 1U;
    ctx->meta.adc_vref_nominal_mv   = 3300U;
    ctx->meta.adc_count_min         = 0U;
    ctx->meta.adc_count_max         = 4095U;
    ctx->meta.planned_step_count    = ctx->cfg.step_count;
    memcpy(ctx->meta.planned_steps, ctx->cfg.steps, sizeof(ctx->cfg.steps));

    ctx->next_sample_index = ctx->cfg.start_sample_index;
    ctx->current_dac_code  = ctx->cfg.steps[0].dac_code;
    ctx->current_phase_id  = ctx->cfg.steps[0].phase_id;

    /* Stage initial DAC level ahead of the very first scan */
    stage_dac_for_index(ctx, ctx->next_sample_index, 0ULL, dac_fn, dac_ctx);
    if (ctx->next_sample_status == H017_STATUS_DAC_WRITE_FAIL) {
        return -2;
    }
    ctx->active = 1U;
    return 0;
}

h017_tick_action_t h017_on_timer_tick(h017_diag_ctx_t *ctx, uint64_t now_us,
                                      h017_dac_write_fn dac_fn, void *dac_ctx) {
    if (!ctx || !ctx->active) return H017_TICK_IDLE;

    if (ctx->scan_pending) {
        ctx->meta.incomplete_scans++;
        ctx->scan_pending = 0U;
    }

    /* Final scheduled scan already triggered; this guard tick ensures it had a full
     * 20,000 us window before stopping. */
    if (ctx->meta.scheduled_scans >= ctx->cfg.expected_sample_count) {
        ctx->active = 0U;
        return H017_TICK_DONE;
    }

    uint32_t idx = ctx->next_sample_index++;
    ctx->meta.scheduled_scans++;

    /* Fallback if prior scan was incomplete and didn't stage DAC for idx */
    stage_dac_for_index(ctx, idx, now_us, dac_fn, dac_ctx);

    ctx->pending_sample_index = idx;
    ctx->pending_timestamp_us = now_us;
    ctx->pending_dac_code     = ctx->current_dac_code;
    ctx->pending_phase_id     = ctx->current_phase_id;
    ctx->pending_status_id    = ctx->next_sample_status;
    ctx->dac_staged_for_index = 0U;
    ctx->scan_pending         = 1U;
    return H017_TICK_START_ADC;
}

int h017_on_adc_scan_end(h017_diag_ctx_t *ctx, uint16_t adc_exc, uint16_t adc_therm,
                         uint64_t now_us, h017_dac_write_fn dac_fn, void *dac_ctx) {
    if (!ctx || !ctx->scan_pending) return 0;
    ctx->scan_pending = 0U;

    uint32_t h = ctx->head;
    uint32_t next_h = (h + 1U) % H017_RING_CAP;
    if (next_h == ctx->tail) {
        ctx->meta.buffer_overruns++;
    } else {
        h017_sample_t *slot = &ctx->ring[h];
        slot->sample_index   = ctx->pending_sample_index;
        slot->timestamp_us   = ctx->pending_timestamp_us;
        slot->dac_code       = ctx->pending_dac_code;
        slot->adc_excitation = adc_exc;
        slot->adc_thermistor = adc_therm;
        slot->phase_id       = ctx->pending_phase_id;
        slot->status_id      = ctx->pending_status_id;
        ctx->head            = next_h;
    }

    if (ctx->meta.scheduled_scans >= ctx->cfg.expected_sample_count) {
        return 1; /* Final scheduled scan accounted for */
    }

    /* Stage next DAC level ahead of next_sample_index so it settles before next scan */
    stage_dac_for_index(ctx, ctx->next_sample_index, now_us, dac_fn, dac_ctx);
    return 0;
}

int h017_pop_sample(h017_diag_ctx_t *ctx, h017_sample_t *out) {
    if (!ctx || !out || ctx->tail == ctx->head) return 0;
    *out = ctx->ring[ctx->tail];
    ctx->tail = (ctx->tail + 1U) % H017_RING_CAP;
    ctx->meta.emitted_pair_count++;
    return 1;
}

void h017_finish_run(h017_diag_ctx_t *ctx, uint8_t completed_cleanly) {
    if (!ctx) return;
    if (ctx->scan_pending) {
        ctx->meta.incomplete_scans++;
        ctx->scan_pending = 0U;
    }
    ctx->active = 0U;
    ctx->meta.run_complete = completed_cleanly ? 1U : 0U;
}

size_t h017_format_csv_header(char *buf, size_t cap) {
    if (!buf || cap == 0U) return 0U;
    int n = snprintf(buf, cap,
        "run_id,sensor_id,lot_id,socket_id,cycle_id,sample_index,timestamp_us,phase,dac_code,adc_excitation,adc_thermistor,status\r\n");
    return (n > 0 && (size_t)n < cap) ? (size_t)n : 0U;
}

/* Render decimal before passing it to newlib-nano, which lacks %llu. */
static const char *h017_timestamp_text(uint64_t timestamp_us, char text[21]) {
    char *digit = text + 20;
    *digit = '\0';
    uint32_t high = (uint32_t)(timestamp_us >> 32);
    uint32_t low = (uint32_t)timestamp_us;
    do {
        /* Divide two 32-bit words by ten using 16-bit steps for the carries. */
        uint32_t upper = ((high % 10U) << 16) | (low >> 16);
        uint32_t lower = ((upper % 10U) << 16) | (low & 0xFFFFU);
        *--digit = (char)('0' + lower % 10U);
        low = ((upper / 10U) << 16) | (lower / 10U);
        high /= 10U;
    } while ((high | low) != 0U);
    return digit;
}

size_t h017_format_csv_row(const h017_run_meta_t *meta, const h017_sample_t *s, char *buf, size_t cap) {
    if (!meta || !s || !buf || cap == 0U) return 0U;
    char timestamp[21];
    int n = snprintf(buf, cap, "%s,%s,%s,%s,%lu,%lu,%s,%s,%u,%u,%u,%s\r\n",
        meta->run_id, meta->sensor_id, meta->lot_id, meta->socket_id,
        (unsigned long)meta->cycle_id,
        (unsigned long)s->sample_index,
        h017_timestamp_text(s->timestamp_us, timestamp),
        h017_phase_str(s->phase_id),
        (unsigned)s->dac_code,
        (unsigned)s->adc_excitation,
        (unsigned)s->adc_thermistor,
        h017_status_str(s->status_id));
    return (n > 0 && (size_t)n < cap) ? (size_t)n : 0U;
}

size_t h017_format_meta_start_json(const h017_run_meta_t *meta, char *buf, size_t cap) {
    if (!meta || !buf || cap == 0U) return 0U;
    size_t pos = 0U;
    int n = snprintf(buf + pos, cap - pos,
        "{\"provisional_phase_status_schema\":true,"
        "\"firmware_revision\":\"h017-diag-20261210-isolated\","
        "\"run_id\":\"%s\",\"sensor_id\":\"%s\",\"lot_id\":\"%s\",\"socket_id\":\"%s\","
        "\"cycle_id\":%lu,\"start_sample_index\":%lu,\"expected_sample_count\":%lu,\"period_us\":%lu,"
        "\"dac\":{\"peripheral\":\"DAC0\",\"pin\":\"P014\",\"connector\":\"PMOD2_10/J4_12\",\"bits\":12},"
        "\"adc\":{\"peripheral\":\"ADC0\",\"bits\":%u,\"vref_nominal_mv\":%u,"
        "\"vref_verification\":\"unverified_nominal_vrefh0_vcc\","
        "\"count_range\":[%u,%u],\"trigger\":\"SOFTWARE_FROM_GPT0_CYCLE_END_ISR\","
        "\"conversion_order\":[\"AN000\",\"AN001\"],"
        "\"channels\":{\"AN000\":\"P000_J6_1_exc_post_buffer\",\"AN001\":\"P001_J6_2_divider_midpoint\"},"
        "\"channel_skew_us\":\"unmeasured\"},"
        "\"planned_schedule\":[",
        meta->run_id, meta->sensor_id, meta->lot_id, meta->socket_id,
        (unsigned long)meta->cycle_id,
        (unsigned long)meta->start_sample_index,
        (unsigned long)meta->expected_sample_count,
        (unsigned long)meta->period_us,
        (unsigned)meta->adc_bits, (unsigned)meta->adc_vref_nominal_mv,
        (unsigned)meta->adc_count_min, (unsigned)meta->adc_count_max);
    if (n <= 0 || pos + (size_t)n >= cap) return 0U;
    pos += (size_t)n;

    for (uint32_t i = 0U; i < meta->planned_step_count; ++i) {
        n = snprintf(buf + pos, cap - pos, "%s{\"start_sample_index\":%lu,\"dac_code\":%u,\"phase\":\"%s\"}",
            (i == 0U) ? "" : ",",
            (unsigned long)meta->planned_steps[i].start_sample_index,
            (unsigned)meta->planned_steps[i].dac_code,
            h017_phase_str(meta->planned_steps[i].phase_id));
        if (n <= 0 || pos + (size_t)n >= cap) return 0U;
        pos += (size_t)n;
    }

    n = snprintf(buf + pos, cap - pos, "]}");
    if (n <= 0 || pos + (size_t)n >= cap) return 0U;
    return pos + (size_t)n;
}

size_t h017_format_meta_end_json(const h017_run_meta_t *meta, uint32_t uart_tx_errors,
                                 uint32_t uart_tx_timeouts, char *buf, size_t cap) {
    if (!meta || !buf || cap == 0U) return 0U;
    size_t pos = 0U;
    int n = snprintf(buf + pos, cap - pos, "{\"applied_dac_changes\":[");
    if (n <= 0 || pos + (size_t)n >= cap) return 0U;
    pos += (size_t)n;

    char timestamp[21];
    for (uint32_t i = 0U; i < meta->applied_dac_count; ++i) {
        n = snprintf(buf + pos, cap - pos, "%s{\"sample_index\":%lu,\"timestamp_us\":%s,\"dac_code\":%u,\"phase\":\"%s\"}",
            (i == 0U) ? "" : ",",
            (unsigned long)meta->applied_dac[i].sample_index,
            h017_timestamp_text(meta->applied_dac[i].timestamp_us, timestamp),
            (unsigned)meta->applied_dac[i].dac_code,
            h017_phase_str(meta->applied_dac[i].phase_id));
        if (n <= 0 || pos + (size_t)n >= cap) return 0U;
        pos += (size_t)n;
    }

    n = snprintf(buf + pos, cap - pos,
        "],\"run_complete\":%s,\"scheduled_scans\":%lu,\"emitted_pair_count\":%lu,"
        "\"incomplete_scans\":%lu,\"buffer_overruns\":%lu,\"dac_write_failures\":%lu,"
        "\"uart_tx_errors\":%lu,\"uart_tx_timeouts\":%lu}",
        meta->run_complete ? "true" : "false",
        (unsigned long)meta->scheduled_scans,
        (unsigned long)meta->emitted_pair_count,
        (unsigned long)meta->incomplete_scans,
        (unsigned long)meta->buffer_overruns,
        (unsigned long)meta->dac_write_failures,
        (unsigned long)uart_tx_errors,
        (unsigned long)uart_tx_timeouts);
    if (n <= 0 || pos + (size_t)n >= cap) return 0U;
    return pos + (size_t)n;
}
