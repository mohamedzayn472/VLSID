#include "test_common.h"

static void test_wrong_challenge_and_expiry(void) {
    ts_test_env_t env;
    test_env_init(&env);

    ts_auth_config_t cfg;
    ts_auth_config_default(&cfg);
    cfg.challenge_ttl_ms = 2000u;

    ts_auth_engine_t engine;
    assert(ts_auth_engine_init(&engine, &cfg, &env.platform) == TS_AUTH_OK);

    ts_auth_challenge_t chal;
    ts_auth_result_t res;

    /* 1. Wrong challenge ID rejected */
    assert(ts_auth_engine_request_challenge(&engine, 1u, &chal) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    uint8_t frame[TS_MAX_FRAME];
    size_t len = test_build_valid_response(
        &env, 1u, 1u, 0u, chal.challenge_id ^ 0x1u, TEST_SENSOR_1_KEY, frame, sizeof frame);
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_ERR_INVALID_CHALLENGE);
    assert(ts_auth_engine_get_state(&engine) == TS_AUTH_STATE_REJECTED);

    /* 2. Boundary: exactly at expires_at_ms is still valid */
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);
    assert(ts_auth_engine_request_challenge(&engine, 1u, &chal) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    ts_mock_timer_advance(&env.timer_ctx, 2000u);
    assert(ts_auth_engine_check_timeout(&engine) == TS_AUTH_OK);
    len = test_build_valid_response(
        &env, 1u, 1u, 0u, chal.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_OK);

    /* 3. Expired detected by check_timeout() */
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);
    assert(ts_auth_engine_request_challenge(&engine, 1u, &chal) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    ts_mock_timer_advance(&env.timer_ctx, 2001u);
    assert(ts_auth_engine_check_timeout(&engine) == TS_AUTH_ERR_CHALLENGE_EXPIRED);
    assert(ts_auth_engine_get_state(&engine) == TS_AUTH_STATE_EXPIRED);

    /* 4. Expired detected inside verify_response() directly */
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);
    assert(ts_auth_engine_request_challenge(&engine, 1u, &chal) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    len = test_build_valid_response(
        &env, 1u, 1u, 1u, chal.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);
    ts_mock_timer_advance(&env.timer_ctx, 2500u);
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_ERR_CHALLENGE_EXPIRED);
    assert(ts_auth_engine_get_state(&engine) == TS_AUTH_STATE_EXPIRED);

    /* 5. Recovery after expiration */
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);
    assert(ts_auth_engine_request_challenge(&engine, 1u, &chal) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    len = test_build_valid_response(
        &env, 1u, 1u, 1u, chal.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_OK);
}

int main(void) {
    test_wrong_challenge_and_expiry();
    printf("PASS: test_challenge_expiry\n");
    return 0;
}
