#include "test_common.h"
#include <stdlib.h>

static uint8_t g_ns_arena[1024];
static uint32_t g_nv_boot = 0u;
static uint32_t g_last_acquire_challenge = 0u;
static uint32_t g_random_challenge_calls = 0u;
static int g_alarm_state = 0;
static int g_fail_acquire = 0;
static int g_fail_tag = 0;

static int cap_reserve_boot(uint32_t *boot) {
    if (!boot || g_nv_boot == UINT32_MAX) return 0;
    g_nv_boot += 1u;
    *boot = g_nv_boot;
    return 1;
}

static int cap_random_challenge(uint32_t *challenge) {
    g_random_challenge_calls += 1u;
    if (challenge) *challenge = 0xBAD00001u;
    return 1;
}

static int cap_acquire(uint32_t challenge, uint32_t interval_us, ts_sample *samples, uint16_t count) {
    (void)interval_us;
    g_last_acquire_challenge = challenge;
    if (g_fail_acquire) return 0;
    ts_window tmp;
    memset(&tmp, 0, sizeof tmp);
    test_fill_thermal_samples(&tmp, count, 400.0);
    for (uint16_t i = 0u; i < count; ++i) {
        samples[i] = tmp.samples[i];
    }
    return 1;
}

static int cap_tag(const uint8_t *payload, size_t length, uint8_t tag[TS_TAG_SIZE]) {
    if (g_fail_tag) return 0;
    ts_hmac_sha256(TEST_SENSOR_1_KEY, TS_KEY_SIZE_BYTES, payload, length, tag);
    return 1;
}

static void cap_alarm(int active) {
    g_alarm_state = active;
}

static int cap_ns_check(const void *ptr, size_t len, int write_access) {
    (void)write_access;
    if (!ptr || len == 0u) return 0;
    uintptr_t p = (uintptr_t)ptr;
    uintptr_t base = (uintptr_t)g_ns_arena;
    uintptr_t limit = base + sizeof g_ns_arena;
    if (p < base || p > limit) return 0;
    if (len > (size_t)(limit - p)) return 0;
    return 1;
}

static uint32_t read_u32_le(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static void setup_gateway(ts_gateway *gw, int provide_random_cb) {
    const ts_fit_config fit = {10000.0, 3.3, 12.0, 12.0};
    const ts_enrollment enr = {{10000.0, 400.0, 4.0}, {20.0, 70.0, 1.0}, 4.0, 0.5, 3.0};
    ts_platform io = {
        .reserve_boot = cap_reserve_boot,
        .random_challenge = provide_random_cb ? cap_random_challenge : NULL,
        .acquire = cap_acquire,
        .tag = cap_tag,
        .alarm = cap_alarm
    };
    assert(ts_gw_init(gw, 1u, &io, &fit, &enr, cap_ns_check) == TS_GW_OK);
}

static void test_end_to_end_challenge_handoff(void) {
    ts_test_env_t env;
    test_env_init(&env);

    ts_auth_config_t cfg;
    ts_auth_config_default(&cfg);
    cfg.challenge_ttl_ms = 3000u;

    ts_auth_engine_t engine;
    assert(ts_auth_engine_init(&engine, &cfg, &env.platform) == TS_AUTH_OK);

    ts_gateway gw;
    g_nv_boot = 0u;
    g_random_challenge_calls = 0u;
    g_last_acquire_challenge = 0u;
    g_fail_acquire = 0;
    g_fail_tag = 0;
    /* Even when random_challenge is registered, challenge-bound capture must NOT call it. */
    setup_gateway(&gw, 1);

    size_t *ns_len = (size_t *)(void *)(g_ns_arena + 768u);
    uint8_t *ns_buf = g_ns_arena;

    /* 1 & 2 & 8: Issued challenge C reaches capture verbatim, no random_challenge() called, frame accepted. */
    ts_auth_challenge_t c1;
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c1) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);

    assert(ts_gw_run_probe_challenge(&gw, c1.challenge_id, 500000u, 32u) == TS_GW_OK);
    assert(g_last_acquire_challenge == c1.challenge_id);
    assert(g_random_challenge_calls == 0u);

    *ns_len = 0u;
    assert(ts_gw_copy_frame(&gw, ns_buf, 700u, ns_len) == TS_GW_OK);
    assert(*ns_len == TS_HEADER_SIZE + 32u * 4u + TS_TAG_SIZE);
    assert(read_u32_le(ns_buf + 20u) == c1.challenge_id);

    uint8_t saved_frame_1[TS_MAX_FRAME];
    size_t saved_len_1 = *ns_len;
    memcpy(saved_frame_1, ns_buf, saved_len_1);

    ts_auth_result_t res;
    assert(ts_auth_engine_verify_response(&engine, ns_buf, *ns_len, &res) == TS_AUTH_OK);
    assert(res.challenge_id == c1.challenge_id);
    assert(ts_auth_engine_get_state(&engine) == TS_AUTH_STATE_AUTHENTICATED);

    /* 8b: Verify capture works even when io.random_challenge == NULL. */
    ts_gateway gw_no_rng;
    setup_gateway(&gw_no_rng, 0);
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);
    ts_auth_challenge_t c2;
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c2) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    assert(ts_gw_run_probe_challenge(&gw_no_rng, c2.challenge_id, 500000u, 32u) == TS_GW_OK);
    assert(g_last_acquire_challenge == c2.challenge_id);
    assert(ts_gw_copy_frame(&gw_no_rng, ns_buf, 700u, ns_len) == TS_GW_OK);
    assert(ts_auth_engine_verify_response(&engine, ns_buf, *ns_len, &res) == TS_AUTH_OK);
    assert(res.challenge_id == c2.challenge_id);

    /* 3: Returned frame contains a different challenge -> rejected. */
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);
    ts_auth_challenge_t c3;
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c3) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    assert(ts_gw_run_probe_challenge(&gw_no_rng, c3.challenge_id ^ 0x1234u, 500000u, 32u) == TS_GW_OK);
    assert(ts_gw_copy_frame(&gw_no_rng, ns_buf, 700u, ns_len) == TS_GW_OK);
    assert(ts_auth_engine_verify_response(&engine, ns_buf, *ns_len, &res) == TS_AUTH_ERR_INVALID_CHALLENGE);
    assert(ts_auth_engine_get_state(&engine) == TS_AUTH_STATE_REJECTED);

    /* 4: Old response from previous challenge c1 is rejected in new session c4. */
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);
    ts_auth_challenge_t c4;
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c4) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    assert(ts_auth_engine_verify_response(&engine, saved_frame_1, saved_len_1, &res) == TS_AUTH_ERR_DUPLICATE_RESPONSE);

    /* 5: Missing challenge (0) rejected at BOTH Secure capture and verifier. */
    assert(ts_gw_run_probe_challenge(&gw_no_rng, 0u, 500000u, 32u) == TS_GW_ERR_CAPTURE);
    assert(g_alarm_state == 1 && ts_gw_pending_length(&gw_no_rng) == 0u);

    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c4) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    uint8_t zero_chal_frame[TS_MAX_FRAME];
    size_t zero_len = saved_len_1;
    memcpy(zero_chal_frame, saved_frame_1, zero_len);
    memset(zero_chal_frame + 20u, 0, 4u); /* challenge = 0 */
    ts_hmac_sha256(TEST_SENSOR_1_KEY, TS_KEY_SIZE_BYTES,
                   zero_chal_frame, zero_len - TS_TAG_SIZE,
                   zero_chal_frame + zero_len - TS_TAG_SIZE);
    assert(ts_auth_engine_verify_response(&engine, zero_chal_frame, zero_len, &res) == TS_AUTH_ERR_INVALID_CHALLENGE);

    /* 6: Expired challenge rejected. */
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);
    ts_auth_challenge_t c5;
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c5) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    assert(ts_gw_run_probe_challenge(&gw_no_rng, c5.challenge_id, 500000u, 32u) == TS_GW_OK);
    assert(ts_gw_copy_frame(&gw_no_rng, ns_buf, 700u, ns_len) == TS_GW_OK);
    ts_mock_timer_advance(&env.timer_ctx, 3001u);
    assert(ts_auth_engine_verify_response(&engine, ns_buf, *ns_len, &res) == TS_AUTH_ERR_CHALLENGE_EXPIRED);
    assert(ts_auth_engine_get_state(&engine) == TS_AUTH_STATE_EXPIRED);

    /* 7: Capture failures (acquire fail & tag fail) release 0 bytes, keep sequence intact, raise alarm. */
    uint32_t seq_before = gw_no_rng.capture.next_sequence;
    g_fail_acquire = 1;
    assert(ts_gw_run_probe_challenge(&gw_no_rng, 0xABCDEF01u, 500000u, 32u) == TS_GW_ERR_CAPTURE);
    assert(g_alarm_state == 1 && gw_no_rng.capture.next_sequence == seq_before);
    assert(ts_gw_pending_length(&gw_no_rng) == 0u);
    g_fail_acquire = 0;

    g_fail_tag = 1;
    assert(ts_gw_run_probe_challenge(&gw_no_rng, 0xABCDEF02u, 500000u, 32u) == TS_GW_ERR_CAPTURE);
    assert(g_alarm_state == 1 && gw_no_rng.capture.next_sequence == seq_before);
    assert(ts_gw_pending_length(&gw_no_rng) == 0u);
    g_fail_tag = 0;

    assert(g_random_challenge_calls == 0u);
    printf("PASS: test_challenge_handoff (8/8 checks, random_challenge_calls=%u)\n",
           g_random_challenge_calls);
}

static int emit_for_python_verifier(const char *bin_path, const char *chal_path) {
    ts_test_env_t env;
    test_env_init(&env);

    ts_auth_config_t cfg;
    ts_auth_config_default(&cfg);
    ts_auth_engine_t engine;
    assert(ts_auth_engine_init(&engine, &cfg, &env.platform) == TS_AUTH_OK);

    ts_gateway gw;
    g_nv_boot = 0u;
    g_random_challenge_calls = 0u;
    g_fail_acquire = 0;
    g_fail_tag = 0;
    setup_gateway(&gw, 0);

    ts_auth_challenge_t chal;
    assert(ts_auth_engine_request_challenge(&engine, 1u, &chal) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    assert(ts_gw_run_probe_challenge(&gw, chal.challenge_id, 500000u, 32u) == TS_GW_OK);

    size_t *ns_len = (size_t *)(void *)(g_ns_arena + 768u);
    *ns_len = 0u;
    assert(ts_gw_copy_frame(&gw, g_ns_arena, 700u, ns_len) == TS_GW_OK);
    assert(g_last_acquire_challenge == chal.challenge_id);
    assert(g_random_challenge_calls == 0u);

    FILE *bf = fopen(bin_path, "wb");
    assert(bf != NULL);
    assert(fwrite(g_ns_arena, 1u, *ns_len, bf) == *ns_len);
    fclose(bf);

    FILE *cf = fopen(chal_path, "w");
    assert(cf != NULL);
    fprintf(cf, "%u\n", chal.challenge_id);
    fclose(cf);
    return 0;
}

int main(int argc, char **argv) {
    if (argc == 4 && strcmp(argv[1], "--emit") == 0) {
        return emit_for_python_verifier(argv[2], argv[3]);
    }
    test_end_to_end_challenge_handoff();
    return 0;
}
