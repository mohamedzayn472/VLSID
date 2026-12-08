#include "test_common.h"

static void test_replay_duplicate_and_sequence(void) {
    ts_test_env_t env;
    test_env_init(&env);

    ts_auth_config_t cfg;
    ts_auth_config_default(&cfg);
    ts_auth_engine_t engine;
    assert(ts_auth_engine_init(&engine, &cfg, &env.platform) == TS_AUTH_OK);

    ts_auth_challenge_t c1;
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c1) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);

    uint8_t frame1[TS_MAX_FRAME];
    size_t len1 = test_build_valid_response(
        &env, 1u, 1u, 1u, c1.challenge_id, TEST_SENSOR_1_KEY, frame1, sizeof frame1);

    ts_auth_result_t res;
    assert(ts_auth_engine_verify_response(&engine, frame1, len1, &res) == TS_AUTH_OK);

    /* Reusing same session without reset fails state check. */
    assert(ts_auth_engine_verify_response(&engine, frame1, len1, &res) == TS_AUTH_ERR_INVALID_STATE);

    /* Reset and issue new challenge: replaying frame1 is caught as duplicate response. */
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);
    ts_auth_challenge_t c2;
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c2) == TS_AUTH_OK);
    assert(c2.challenge_id != c1.challenge_id);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    assert(ts_auth_engine_verify_response(&engine, frame1, len1, &res) == TS_AUTH_ERR_DUPLICATE_RESPONSE);
    assert(ts_auth_engine_get_state(&engine) == TS_AUTH_STATE_REJECTED);

    /* Same boot, stale/equal sequence number (seq = 1 <= 1) with new challenge -> SEQUENCE_VIOLATION. */
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);
    ts_auth_challenge_t c3;
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c3) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    uint8_t frame_stale_seq[TS_MAX_FRAME];
    size_t len_stale = test_build_valid_response(
        &env, 1u, 1u, 1u, c3.challenge_id, TEST_SENSOR_1_KEY, frame_stale_seq, sizeof frame_stale_seq);
    assert(ts_auth_engine_verify_response(&engine, frame_stale_seq, len_stale, &res) == TS_AUTH_ERR_SEQUENCE_VIOLATION);

    /* UINT32_MAX sequence exhaustion is rejected. */
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c3) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    size_t len_max = test_build_valid_response(
        &env, 1u, 1u, UINT32_MAX, c3.challenge_id, TEST_SENSOR_1_KEY, frame_stale_seq, sizeof frame_stale_seq);
    assert(ts_auth_engine_verify_response(&engine, frame_stale_seq, len_max, &res) == TS_AUTH_ERR_SEQUENCE_VIOLATION);

    /* Valid next sequence (seq = 2) succeeds. */
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c3) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    uint8_t frame2[TS_MAX_FRAME];
    size_t len2 = test_build_valid_response(
        &env, 1u, 1u, 2u, c3.challenge_id, TEST_SENSOR_1_KEY, frame2, sizeof frame2);
    assert(ts_auth_engine_verify_response(&engine, frame2, len2, &res) == TS_AUTH_OK);
}

static void test_controller_and_sensor_restart(void) {
    ts_test_env_t env;
    test_env_init(&env);

    ts_auth_config_t cfg;
    ts_auth_config_default(&cfg);

    /* Boot controller epoch 1, authenticate (boot=1, seq=5). */
    ts_auth_engine_t engine;
    assert(ts_auth_engine_init(&engine, &cfg, &env.platform) == TS_AUTH_OK);
    assert(engine.controller_epoch == 1ULL);

    ts_auth_challenge_t c1;
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c1) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);

    uint8_t frame[TS_MAX_FRAME];
    size_t len = test_build_valid_response(
        &env, 1u, 1u, 5u, c1.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);
    ts_auth_result_t res;
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_OK);

    /* Controller restarts: deinit and re-init against persisted storage. */
    assert(ts_auth_engine_deinit(&engine) == TS_AUTH_OK);
    assert(ts_auth_engine_init(&engine, &cfg, &env.platform) == TS_AUTH_OK);
    assert(engine.controller_epoch == 2ULL);

    /* Replay of frame from epoch 1 is caught against persisted freshness record. */
    ts_auth_challenge_t c2;
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c2) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_ERR_DUPLICATE_RESPONSE);

    /* Sensor restarts with monotonic boot=2, seq=0 -> accepted. */
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c2) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    len = test_build_valid_response(
        &env, 1u, 2u, 0u, c2.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_OK);

    /* Sensor rollback to boot=1 -> rejected as REPLAYED_RESPONSE. */
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c2) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    len = test_build_valid_response(
        &env, 1u, 1u, 99u, c2.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_ERR_REPLAYED_RESPONSE);
}

static void test_non_monotonic_random_boot_ids(void) {
    ts_test_env_t env;
    test_env_init(&env);

    ts_auth_config_t cfg;
    ts_auth_config_default(&cfg);
    cfg.boot_policy = TS_BOOT_RANDOM_EPOCH;

    ts_auth_engine_t engine;
    assert(ts_auth_engine_init(&engine, &cfg, &env.platform) == TS_AUTH_OK);

    /* First random boot ID = 0x9F123456. */
    ts_auth_challenge_t c1;
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c1) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    uint8_t frame[TS_MAX_FRAME];
    size_t len = test_build_valid_response(
        &env, 1u, 0x9F123456u, 0u, c1.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);
    ts_auth_result_t res;
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_OK);

    /* Sensor restarts with a numerically SMALLER random boot ID = 0x10203040 -> accepted! */
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c1) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    len = test_build_valid_response(
        &env, 1u, 0x10203040u, 0u, c1.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_OK);

    /* Reusing previously seen random boot ID 0x9F123456 -> rejected! */
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c1) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    len = test_build_valid_response(
        &env, 1u, 0x9F123456u, 10u, c1.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_ERR_REPLAYED_RESPONSE);
}

static void test_storage_failures_and_tamper(void) {
    ts_test_env_t env;
    test_env_init(&env);

    ts_auth_config_t cfg;
    ts_auth_config_default(&cfg);

    /* Epoch failure on init fails closed. */
    env.storage_ctx.fail_epoch = 1;
    ts_auth_engine_t engine;
    assert(ts_auth_engine_init(&engine, &cfg, &env.platform) == TS_AUTH_ERR_STORAGE_FAILURE);
    env.storage_ctx.fail_epoch = 0;

    assert(ts_auth_engine_init(&engine, &cfg, &env.platform) == TS_AUTH_OK);

    /* Storage save failure transitions to ERROR and never returns AUTHENTICATED. */
    ts_auth_challenge_t c1;
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c1) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    uint8_t frame[TS_MAX_FRAME];
    size_t len = test_build_valid_response(
        &env, 1u, 1u, 0u, c1.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);

    env.storage_ctx.fail_save_freshness = 1;
    ts_auth_result_t res;
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_ERR_STORAGE_FAILURE);
    assert(ts_auth_engine_get_state(&engine) == TS_AUTH_STATE_ERROR);
    env.storage_ctx.fail_save_freshness = 0;
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);

    /* Commit a valid record, then corrupt stored CRC -> STORAGE_FAILURE on next verify. */
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c1) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    len = test_build_valid_response(
        &env, 1u, 1u, 0u, c1.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_OK);

    env.storage_ctx.records[0].last_boot ^= 0xFFu;
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c1) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    len = test_build_valid_response(
        &env, 1u, 1u, 1u, c1.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_ERR_STORAGE_FAILURE);
    assert(ts_auth_engine_get_state(&engine) == TS_AUTH_STATE_ERROR);
}

int main(void) {
    test_replay_duplicate_and_sequence();
    test_controller_and_sensor_restart();
    test_non_monotonic_random_boot_ids();
    test_storage_failures_and_tamper();
    printf("PASS: test_replay_protection\n");
    return 0;
}
