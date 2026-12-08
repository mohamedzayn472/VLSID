#include "auth_engine.h"
#include <string.h>

static uint16_t read_le16(const uint8_t *p) {
    return (uint16_t)((uint32_t)p[0] | ((uint32_t)p[1] << 8));
}

static uint32_t read_le32(const uint8_t *p) {
    return (uint32_t)p[0] |
           ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) |
           ((uint32_t)p[3] << 24);
}

uint32_t ts_freshness_record_crc32(const ts_freshness_record_t *rec) {
    if (!rec) {
        return 0u;
    }
    const uint8_t *bytes = (const uint8_t *)rec;
    size_t len = offsetof(ts_freshness_record_t, crc32);
    uint32_t crc = 0xFFFFFFFFu;
    for (size_t i = 0u; i < len; ++i) {
        crc ^= bytes[i];
        for (int bit = 0; bit < 8; ++bit) {
            uint32_t mask = (uint32_t)(-(int32_t)(crc & 1u));
            crc = (crc >> 1) ^ (0xEDB88320u & mask);
        }
    }
    return ~crc;
}

static int boot_in_history(const ts_freshness_record_t *rec, uint32_t boot_id) {
    uint16_t n = rec->boot_history_count;
    if (n > TS_BOOT_HISTORY_CAP) {
        n = TS_BOOT_HISTORY_CAP;
    }
    for (uint16_t i = 0u; i < n; ++i) {
        if (rec->boot_history[i] == boot_id) {
            return 1;
        }
    }
    return 0;
}

static void boot_history_push(ts_freshness_record_t *rec, uint32_t boot_id) {
    if (boot_in_history(rec, boot_id)) {
        return;
    }
    uint16_t head = (uint16_t)(rec->boot_history_head % TS_BOOT_HISTORY_CAP);
    rec->boot_history[head] = boot_id;
    rec->boot_history_head = (uint16_t)((head + 1u) % TS_BOOT_HISTORY_CAP);
    if (rec->boot_history_count < TS_BOOT_HISTORY_CAP) {
        rec->boot_history_count += 1u;
    }
}

static int duplicate_cache_contains(const ts_auth_engine_t *engine,
                                    const uint8_t hash[TS_AUTH_DIGEST_SIZE]) {
    for (size_t i = 0u; i < TS_AUTH_DUP_CACHE_SIZE; ++i) {
        if (engine->recent_hash_valid[i] &&
            engine->platform.crypto.ct_equal(engine->platform.crypto.ctx,
                                             engine->recent_hashes[i],
                                             hash,
                                             TS_AUTH_DIGEST_SIZE) == 1) {
            return 1;
        }
    }
    return 0;
}

static void duplicate_cache_insert(ts_auth_engine_t *engine,
                                   const uint8_t hash[TS_AUTH_DIGEST_SIZE]) {
    size_t idx = engine->recent_hash_head % TS_AUTH_DUP_CACHE_SIZE;
    memcpy(engine->recent_hashes[idx], hash, TS_AUTH_DIGEST_SIZE);
    engine->recent_hash_valid[idx] = 1u;
    engine->recent_hash_head = (idx + 1u) % TS_AUTH_DUP_CACHE_SIZE;
}

static ts_auth_err_t fail_session(ts_auth_engine_t *engine,
                                  ts_auth_state_t target_state,
                                  ts_auth_err_t err) {
    engine->active_challenge.active = 0u;
    engine->active_challenge.consumed = 1u;
    (void)ts_auth_sm_transition(&engine->sm, target_state, err);
    return err;
}

void ts_auth_config_default(ts_auth_config_t *cfg) {
    if (!cfg) {
        return;
    }
    cfg->challenge_ttl_ms = 5000u;
    cfg->allow_synthetic = 0u;
    cfg->reject_quality_faults = 1u;
    cfg->boot_policy = TS_BOOT_MONOTONIC;
    cfg->min_samples = 4u;
    cfg->max_samples = TS_MAX_SAMPLES;
}

ts_auth_err_t ts_auth_engine_init(ts_auth_engine_t *engine,
                                  const ts_auth_config_t *config,
                                  const ts_auth_platform_t *platform) {
    if (!engine || !config || !platform) {
        return TS_AUTH_ERR_INVALID_ARG;
    }
    memset(engine, 0, sizeof *engine);

    if (config->challenge_ttl_ms == 0u ||
        config->min_samples == 0u ||
        config->min_samples > config->max_samples ||
        config->max_samples > TS_MAX_SAMPLES) {
        return TS_AUTH_ERR_INVALID_ARG;
    }
    if (!platform->crypto.hmac_sha256 || !platform->crypto.sha256 ||
        !platform->crypto.ct_equal || !platform->crypto.zeroize ||
        !platform->random.get_bytes ||
        !platform->timer.now_ms ||
        !platform->storage.load_freshness || !platform->storage.save_freshness ||
        !platform->storage.increment_controller_epoch ||
        !platform->key_provider.get_key) {
        return TS_AUTH_ERR_INVALID_ARG;
    }

    engine->config = *config;
    engine->platform = *platform;
    ts_auth_sm_init(&engine->sm);

    ts_auth_err_t km_err = ts_km_init(&engine->key_manager,
                                      &engine->platform.key_provider,
                                      &engine->platform.crypto,
                                      engine->config.allow_synthetic);
    if (km_err != TS_AUTH_OK) {
        (void)ts_auth_sm_transition(&engine->sm, TS_AUTH_STATE_ERROR, km_err);
        return km_err;
    }

    uint64_t new_epoch = 0u;
    if (engine->platform.storage.increment_controller_epoch(
            engine->platform.storage.ctx, &new_epoch) != 0 || new_epoch == 0u) {
        (void)ts_auth_sm_transition(&engine->sm, TS_AUTH_STATE_ERROR, TS_AUTH_ERR_STORAGE_FAILURE);
        return TS_AUTH_ERR_STORAGE_FAILURE;
    }

    engine->controller_epoch = new_epoch;
    engine->initialized = 1u;
    return TS_AUTH_OK;
}

ts_auth_err_t ts_auth_engine_deinit(ts_auth_engine_t *engine) {
    if (!engine) {
        return TS_AUTH_ERR_INVALID_ARG;
    }
    if (engine->platform.crypto.zeroize) {
        engine->platform.crypto.zeroize(engine, sizeof *engine);
    } else {
        volatile uint8_t *p = (volatile uint8_t *)engine;
        for (size_t i = 0u; i < sizeof *engine; ++i) {
            p[i] = 0u;
        }
    }
    return TS_AUTH_OK;
}

ts_auth_err_t ts_auth_engine_reset(ts_auth_engine_t *engine) {
    if (!engine || !engine->initialized) {
        return TS_AUTH_ERR_INVALID_ARG;
    }
    ts_auth_err_t err = ts_auth_sm_reset(&engine->sm);
    if (err != TS_AUTH_OK) {
        return err;
    }
    memset(&engine->active_challenge, 0, sizeof engine->active_challenge);
    return TS_AUTH_OK;
}

ts_auth_err_t ts_auth_engine_request_challenge(ts_auth_engine_t *engine,
                                               uint32_t expected_device_id,
                                               ts_auth_challenge_t *out_challenge) {
    if (!engine || !engine->initialized || !out_challenge) {
        return TS_AUTH_ERR_INVALID_ARG;
    }
    memset(out_challenge, 0, sizeof *out_challenge);

    if (engine->sm.state != TS_AUTH_STATE_IDLE) {
        engine->sm.last_error = TS_AUTH_ERR_INVALID_STATE;
        return TS_AUTH_ERR_INVALID_STATE;
    }
    if (expected_device_id == 0u) {
        engine->sm.last_error = TS_AUTH_ERR_INVALID_SENSOR_ID;
        return TS_AUTH_ERR_INVALID_SENSOR_ID;
    }

    ts_auth_err_t km_err = ts_km_validate_sensor(&engine->key_manager, expected_device_id);
    if (km_err != TS_AUTH_OK) {
        engine->sm.last_error = km_err;
        return km_err;
    }

    uint64_t now_ms = 0u;
    if (engine->platform.timer.now_ms(engine->platform.timer.ctx, &now_ms) != 0) {
        (void)ts_auth_sm_transition(&engine->sm, TS_AUTH_STATE_ERROR, TS_AUTH_ERR_INTERNAL);
        return TS_AUTH_ERR_INTERNAL;
    }
    if (UINT64_MAX - now_ms < (uint64_t)engine->config.challenge_ttl_ms) {
        (void)ts_auth_sm_transition(&engine->sm, TS_AUTH_STATE_ERROR, TS_AUTH_ERR_INTERNAL);
        return TS_AUTH_ERR_INTERNAL;
    }

    uint32_t chal = 0u;
    uint32_t prev_chal = engine->active_challenge.challenge_id;
    for (int attempt = 0; attempt < 4; ++attempt) {
        uint8_t rnd[4] = {0};
        if (engine->platform.random.get_bytes(engine->platform.random.ctx, rnd, sizeof rnd) != 0) {
            (void)ts_auth_sm_transition(&engine->sm, TS_AUTH_STATE_ERROR, TS_AUTH_ERR_RANDOM_FAILURE);
            return TS_AUTH_ERR_RANDOM_FAILURE;
        }
        uint32_t candidate = read_le32(rnd);
        engine->platform.crypto.zeroize(rnd, sizeof rnd);
        if (candidate != 0u && candidate != UINT32_MAX && candidate != prev_chal) {
            chal = candidate;
            break;
        }
    }
    if (chal == 0u) {
        (void)ts_auth_sm_transition(&engine->sm, TS_AUTH_STATE_ERROR, TS_AUTH_ERR_RANDOM_FAILURE);
        return TS_AUTH_ERR_RANDOM_FAILURE;
    }

    ts_auth_err_t tr = ts_auth_sm_transition(&engine->sm, TS_AUTH_STATE_CHALLENGE_GENERATED, TS_AUTH_OK);
    if (tr != TS_AUTH_OK) {
        return tr;
    }

    engine->active_challenge.challenge_id = chal;
    engine->active_challenge.expected_device_id = expected_device_id;
    engine->active_challenge.issued_at_ms = now_ms;
    engine->active_challenge.expires_at_ms = now_ms + (uint64_t)engine->config.challenge_ttl_ms;
    engine->active_challenge.controller_epoch = engine->controller_epoch;
    engine->active_challenge.active = 1u;
    engine->active_challenge.consumed = 0u;

    *out_challenge = engine->active_challenge;
    return TS_AUTH_OK;
}

ts_auth_err_t ts_auth_engine_mark_waiting(ts_auth_engine_t *engine) {
    if (!engine || !engine->initialized) {
        return TS_AUTH_ERR_INVALID_ARG;
    }
    if (engine->sm.state != TS_AUTH_STATE_CHALLENGE_GENERATED || !engine->active_challenge.active) {
        engine->sm.last_error = TS_AUTH_ERR_INVALID_STATE;
        return TS_AUTH_ERR_INVALID_STATE;
    }
    return ts_auth_sm_transition(&engine->sm, TS_AUTH_STATE_WAITING_FOR_RESPONSE, TS_AUTH_OK);
}

ts_auth_err_t ts_auth_engine_check_timeout(ts_auth_engine_t *engine) {
    if (!engine || !engine->initialized) {
        return TS_AUTH_ERR_INVALID_ARG;
    }
    if (engine->sm.state != TS_AUTH_STATE_CHALLENGE_GENERATED &&
        engine->sm.state != TS_AUTH_STATE_WAITING_FOR_RESPONSE) {
        return TS_AUTH_ERR_INVALID_STATE;
    }
    uint64_t now_ms = 0u;
    if (engine->platform.timer.now_ms(engine->platform.timer.ctx, &now_ms) != 0) {
        (void)ts_auth_sm_transition(&engine->sm, TS_AUTH_STATE_ERROR, TS_AUTH_ERR_INTERNAL);
        return TS_AUTH_ERR_INTERNAL;
    }
    if (now_ms < engine->active_challenge.issued_at_ms) {
        (void)ts_auth_sm_transition(&engine->sm, TS_AUTH_STATE_ERROR, TS_AUTH_ERR_INTERNAL);
        return TS_AUTH_ERR_INTERNAL;
    }
    if (now_ms > engine->active_challenge.expires_at_ms) {
        return fail_session(engine, TS_AUTH_STATE_EXPIRED, TS_AUTH_ERR_CHALLENGE_EXPIRED);
    }
    return TS_AUTH_OK;
}

ts_auth_err_t ts_auth_engine_verify_response(ts_auth_engine_t *engine,
                                             const uint8_t *frame,
                                             size_t frame_len,
                                             ts_auth_result_t *out_result) {
    if (out_result) {
        memset(out_result, 0, sizeof *out_result);
    }
    if (!engine || !engine->initialized || !frame || !out_result) {
        return TS_AUTH_ERR_INVALID_ARG;
    }
    if (engine->sm.state != TS_AUTH_STATE_WAITING_FOR_RESPONSE) {
        if (engine->sm.state != TS_AUTH_STATE_ERROR) {
            engine->sm.last_error = TS_AUTH_ERR_INVALID_STATE;
        }
        return TS_AUTH_ERR_INVALID_STATE;
    }
    if (engine->active_challenge.consumed || !engine->active_challenge.active ||
        engine->active_challenge.challenge_id == 0u) {
        return fail_session(engine, TS_AUTH_STATE_REJECTED, TS_AUTH_ERR_REPLAYED_RESPONSE);
    }

    uint64_t now_ms = 0u;
    if (engine->platform.timer.now_ms(engine->platform.timer.ctx, &now_ms) != 0) {
        return fail_session(engine, TS_AUTH_STATE_ERROR, TS_AUTH_ERR_INTERNAL);
    }
    if (now_ms < engine->active_challenge.issued_at_ms) {
        return fail_session(engine, TS_AUTH_STATE_ERROR, TS_AUTH_ERR_INTERNAL);
    }
    if (now_ms > engine->active_challenge.expires_at_ms) {
        return fail_session(engine, TS_AUTH_STATE_EXPIRED, TS_AUTH_ERR_CHALLENGE_EXPIRED);
    }

    if (ts_auth_sm_transition(&engine->sm, TS_AUTH_STATE_VERIFYING, TS_AUTH_OK) != TS_AUTH_OK) {
        return TS_AUTH_ERR_INVALID_STATE;
    }

    if (frame_len < TS_AUTH_MIN_FRAME_SIZE || frame_len > TS_AUTH_MAX_FRAME_SIZE) {
        return fail_session(engine, TS_AUTH_STATE_REJECTED, TS_AUTH_ERR_INVALID_MESSAGE);
    }

    const size_t payload_len = frame_len - TS_AUTH_TAG_SIZE;
    const uint8_t *rx_tag = frame + payload_len;
    const uint8_t is_synth_flag = (uint8_t)((frame[5] & TS_SYNTHETIC) != 0u);

    uint8_t key[TS_KEY_SIZE_BYTES];
    uint32_t key_version = 0u;
    ts_auth_err_t km_err = ts_km_get_sensor_key(&engine->key_manager,
                                                engine->active_challenge.expected_device_id,
                                                is_synth_flag,
                                                key,
                                                &key_version);
    if (km_err != TS_AUTH_OK) {
        ts_km_scrub_key(&engine->key_manager, key, sizeof key);
        ts_auth_state_t st = (km_err == TS_AUTH_ERR_UNKNOWN_SENSOR ||
                              km_err == TS_AUTH_ERR_KEY_INVALID ||
                              km_err == TS_AUTH_ERR_INVALID_SENSOR_ID)
                             ? TS_AUTH_STATE_REJECTED
                             : TS_AUTH_STATE_ERROR;
        return fail_session(engine, st, km_err);
    }

    uint8_t expected_tag[TS_AUTH_TAG_SIZE];
    int hmac_rc = engine->platform.crypto.hmac_sha256(
        engine->platform.crypto.ctx, key, sizeof key, frame, payload_len, expected_tag);
    ts_km_scrub_key(&engine->key_manager, key, sizeof key);
    if (hmac_rc != 0) {
        engine->platform.crypto.zeroize(expected_tag, sizeof expected_tag);
        return fail_session(engine, TS_AUTH_STATE_ERROR, TS_AUTH_ERR_CRYPTO_FAILURE);
    }

    int tag_match = engine->platform.crypto.ct_equal(
        engine->platform.crypto.ctx, expected_tag, rx_tag, TS_AUTH_TAG_SIZE);
    engine->platform.crypto.zeroize(expected_tag, sizeof expected_tag);
    if (tag_match < 0) {
        return fail_session(engine, TS_AUTH_STATE_ERROR, TS_AUTH_ERR_CRYPTO_FAILURE);
    }
    if (tag_match == 0) {
        return fail_session(engine, TS_AUTH_STATE_REJECTED, TS_AUTH_ERR_INVALID_TAG);
    }

    /* Tag verified: compute full-frame digest for duplicate detection. */
    uint8_t frame_hash[TS_AUTH_DIGEST_SIZE];
    if (engine->platform.crypto.sha256(
            engine->platform.crypto.ctx, frame, frame_len, frame_hash) != 0) {
        return fail_session(engine, TS_AUTH_STATE_ERROR, TS_AUTH_ERR_CRYPTO_FAILURE);
    }
    if (duplicate_cache_contains(engine, frame_hash)) {
        return fail_session(engine, TS_AUTH_STATE_REJECTED, TS_AUTH_ERR_DUPLICATE_RESPONSE);
    }

    /* Validate canonical TSW1 header fields and sample bounds. */
    if (memcmp(frame, "TSW1", 4) != 0 || frame[4] != 1u || (frame[5] & 0x80u) != 0u) {
        return fail_session(engine, TS_AUTH_STATE_REJECTED, TS_AUTH_ERR_INVALID_MESSAGE);
    }

    uint8_t  flags = frame[5];
    uint16_t count = read_le16(frame + 6);
    if (count < engine->config.min_samples ||
        count > engine->config.max_samples ||
        payload_len != TS_HEADER_SIZE + 4u * (size_t)count) {
        return fail_session(engine, TS_AUTH_STATE_REJECTED, TS_AUTH_ERR_INVALID_MESSAGE);
    }

    for (uint16_t i = 0u; i < count; ++i) {
        uint16_t drive = read_le16(frame + TS_HEADER_SIZE + 4u * (size_t)i);
        uint16_t adc = read_le16(frame + TS_HEADER_SIZE + 4u * (size_t)i + 2u);
        if (drive > 4095u || adc > 4095u) {
            return fail_session(engine, TS_AUTH_STATE_REJECTED, TS_AUTH_ERR_INVALID_MESSAGE);
        }
    }

    uint32_t device_id = read_le32(frame + 8);
    uint32_t boot_id = read_le32(frame + 12);
    uint32_t sequence = read_le32(frame + 16);
    uint32_t challenge_id = read_le32(frame + 20);
    uint32_t interval_us = read_le32(frame + 24);
    uint32_t baseline_mohm = read_le32(frame + 28);
    uint32_t gain_mohm_per_mw = read_le32(frame + 32);
    uint32_t tau_ms = read_le32(frame + 36);

    if (interval_us == 0u) {
        return fail_session(engine, TS_AUTH_STATE_REJECTED, TS_AUTH_ERR_INVALID_MESSAGE);
    }
    if (device_id == 0u || device_id != engine->active_challenge.expected_device_id) {
        return fail_session(engine, TS_AUTH_STATE_REJECTED, TS_AUTH_ERR_INVALID_SENSOR_ID);
    }
    if (!engine->config.allow_synthetic && (flags & TS_SYNTHETIC) != 0u) {
        return fail_session(engine, TS_AUTH_STATE_REJECTED, TS_AUTH_ERR_PAYLOAD_INTEGRITY);
    }

    /* Load durable freshness record and check persistent duplicate digest first
       so exact frame replays are detected consistently across restarts. */
    ts_freshness_record_t rec;
    memset(&rec, 0, sizeof rec);
    int found = 0;
    uint8_t synth_bucket = (uint8_t)((flags & TS_SYNTHETIC) != 0u ? 1u : 0u);
    if (engine->platform.storage.load_freshness(
            engine->platform.storage.ctx, device_id, synth_bucket, &rec, &found) != 0) {
        return fail_session(engine, TS_AUTH_STATE_ERROR, TS_AUTH_ERR_STORAGE_FAILURE);
    }

    if (found) {
        if (rec.magic != TS_FRESHNESS_MAGIC ||
            rec.version != TS_FRESHNESS_VERSION ||
            rec.device_id != device_id ||
            rec.synthetic != synth_bucket ||
            rec.crc32 != ts_freshness_record_crc32(&rec)) {
            return fail_session(engine, TS_AUTH_STATE_ERROR, TS_AUTH_ERR_STORAGE_FAILURE);
        }

        if (engine->platform.crypto.ct_equal(
                engine->platform.crypto.ctx,
                rec.last_frame_hash,
                frame_hash,
                TS_AUTH_DIGEST_SIZE) == 1) {
            return fail_session(engine, TS_AUTH_STATE_REJECTED, TS_AUTH_ERR_DUPLICATE_RESPONSE);
        }
    }

    if (challenge_id == 0u || challenge_id != engine->active_challenge.challenge_id) {
        return fail_session(engine, TS_AUTH_STATE_REJECTED, TS_AUTH_ERR_INVALID_CHALLENGE);
    }
    if (sequence == UINT32_MAX) {
        return fail_session(engine, TS_AUTH_STATE_REJECTED, TS_AUTH_ERR_SEQUENCE_VIOLATION);
    }

    if (found) {
        if (engine->config.boot_policy == TS_BOOT_MONOTONIC) {
            if (boot_id < rec.last_boot) {
                return fail_session(engine, TS_AUTH_STATE_REJECTED, TS_AUTH_ERR_REPLAYED_RESPONSE);
            }
            if (boot_id == rec.last_boot && sequence <= rec.last_sequence) {
                return fail_session(engine, TS_AUTH_STATE_REJECTED, TS_AUTH_ERR_SEQUENCE_VIOLATION);
            }
        } else {
            if (boot_id == rec.last_boot) {
                if (sequence <= rec.last_sequence) {
                    return fail_session(engine, TS_AUTH_STATE_REJECTED, TS_AUTH_ERR_SEQUENCE_VIOLATION);
                }
            } else if (boot_in_history(&rec, boot_id)) {
                return fail_session(engine, TS_AUTH_STATE_REJECTED, TS_AUTH_ERR_REPLAYED_RESPONSE);
            }
        }
    } else {
        rec.magic = TS_FRESHNESS_MAGIC;
        rec.version = TS_FRESHNESS_VERSION;
        rec.device_id = device_id;
        rec.synthetic = synth_bucket;
        rec.record_generation = 0u;
    }

    if (engine->config.reject_quality_faults &&
        (flags & (TS_POOR_FIT | TS_DROPOUT | TS_ID_MISMATCH)) != 0u) {
        return fail_session(engine, TS_AUTH_STATE_REJECTED, TS_AUTH_ERR_PAYLOAD_INTEGRITY);
    }

    /* Commit updated freshness state atomically before returning AUTHENTICATED. */
    rec.last_boot = boot_id;
    rec.last_sequence = sequence;
    rec.last_challenge = challenge_id;
    rec.record_generation += 1u;
    rec.controller_epoch = engine->controller_epoch;
    memcpy(rec.last_frame_hash, frame_hash, TS_AUTH_DIGEST_SIZE);
    boot_history_push(&rec, boot_id);
    rec.crc32 = ts_freshness_record_crc32(&rec);

    if (engine->platform.storage.save_freshness(engine->platform.storage.ctx, &rec) != 0) {
        return fail_session(engine, TS_AUTH_STATE_ERROR, TS_AUTH_ERR_STORAGE_FAILURE);
    }

    duplicate_cache_insert(engine, frame_hash);
    engine->active_challenge.active = 0u;
    engine->active_challenge.consumed = 1u;
    (void)ts_auth_sm_transition(&engine->sm, TS_AUTH_STATE_AUTHENTICATED, TS_AUTH_OK);

    out_result->device_id = device_id;
    out_result->boot_id = boot_id;
    out_result->sequence = sequence;
    out_result->challenge_id = challenge_id;
    out_result->interval_us = interval_us;
    out_result->baseline_mohm = baseline_mohm;
    out_result->gain_mohm_per_mw = gain_mohm_per_mw;
    out_result->tau_ms = tau_ms;
    out_result->sample_count = count;
    out_result->flags = flags;
    memcpy(out_result->frame_sha256, frame_hash, TS_AUTH_DIGEST_SIZE);
    out_result->key_version = key_version;
    out_result->verified_at_ms = now_ms;
    out_result->drift_detected = (flags & TS_DRIFT) != 0u ? 1 : 0;
    out_result->unenrolled = (flags & TS_UNENROLLED) != 0u ? 1 : 0;

    return TS_AUTH_OK;
}

ts_auth_state_t ts_auth_engine_get_state(const ts_auth_engine_t *engine) {
    if (!engine || !engine->initialized) {
        return TS_AUTH_STATE_ERROR;
    }
    return engine->sm.state;
}

ts_auth_err_t ts_auth_engine_get_last_error(const ts_auth_engine_t *engine) {
    if (!engine) {
        return TS_AUTH_ERR_INVALID_ARG;
    }
    return engine->sm.last_error;
}

ts_auth_err_t ts_auth_sensor_build_response(const ts_window *window_in,
                                            const ts_fit_config *fit_cfg,
                                            const ts_enrollment *enrollment,
                                            ts_health *health,
                                            const uint8_t sensor_key[TS_KEY_SIZE_BYTES],
                                            const ts_crypto_if_t *crypto,
                                            uint8_t *out_frame,
                                            size_t out_capacity,
                                            size_t *out_len) {
    if (out_len) {
        *out_len = 0u;
    }
    if (!window_in || !sensor_key || !crypto || !crypto->hmac_sha256 ||
        !crypto->zeroize || !out_frame || !out_len) {
        return TS_AUTH_ERR_INVALID_ARG;
    }
    if (window_in->device == 0u) {
        return TS_AUTH_ERR_INVALID_SENSOR_ID;
    }
    if (window_in->challenge == 0u) {
        return TS_AUTH_ERR_INVALID_CHALLENGE;
    }
    if (window_in->count == 0u || window_in->count > TS_MAX_SAMPLES ||
        window_in->interval_us == 0u) {
        return TS_AUTH_ERR_INVALID_MESSAGE;
    }
    size_t required = TS_HEADER_SIZE + 4u * (size_t)window_in->count + TS_AUTH_TAG_SIZE;
    if (out_capacity < required) {
        return TS_AUTH_ERR_INVALID_ARG;
    }
    if (fit_cfg && !health) {
        return TS_AUTH_ERR_INVALID_ARG;
    }

    ts_window w = *window_in;
    if (fit_cfg) {
        if (w.count < 4u) {
            crypto->zeroize(&w, sizeof w);
            return TS_AUTH_ERR_INVALID_MESSAGE;
        }
        ts_analyze(&w, fit_cfg, enrollment, health);
    }

    size_t payload_len = ts_encode(&w, out_frame, out_capacity - TS_AUTH_TAG_SIZE);
    crypto->zeroize(&w, sizeof w);
    if (payload_len == 0u) {
        crypto->zeroize(out_frame, required);
        return TS_AUTH_ERR_INVALID_MESSAGE;
    }

    if (crypto->hmac_sha256(crypto->ctx,
                            sensor_key,
                            TS_KEY_SIZE_BYTES,
                            out_frame,
                            payload_len,
                            out_frame + payload_len) != 0) {
        crypto->zeroize(out_frame, required);
        return TS_AUTH_ERR_CRYPTO_FAILURE;
    }

    *out_len = payload_len + TS_AUTH_TAG_SIZE;
    return TS_AUTH_OK;
}
