#include "test_common.h"

static void resign_frame(ts_test_env_t *env, uint8_t *frame, size_t frame_len) {
    size_t payload_len = frame_len - TS_AUTH_TAG_SIZE;
    assert(env->platform.crypto.hmac_sha256(
               env->platform.crypto.ctx,
               TEST_SENSOR_1_KEY,
               TS_KEY_SIZE_BYTES,
               frame,
               payload_len,
               frame + payload_len) == 0);
}

static void prepare_waiting(ts_auth_engine_t *engine, ts_auth_challenge_t *chal) {
    assert(ts_auth_engine_reset(engine) == TS_AUTH_OK);
    assert(ts_auth_engine_request_challenge(engine, 1u, chal) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(engine) == TS_AUTH_OK);
}

static void test_tampered_readings_and_tags(void) {
    ts_test_env_t env;
    test_env_init(&env);

    ts_auth_config_t cfg;
    ts_auth_config_default(&cfg);
    ts_auth_engine_t engine;
    assert(ts_auth_engine_init(&engine, &cfg, &env.platform) == TS_AUTH_OK);

    ts_auth_challenge_t chal;
    ts_auth_result_t res;
    uint8_t base_frame[TS_MAX_FRAME];
    uint8_t frame[TS_MAX_FRAME];

    /* 1. Modified temperature/ADC reading -> INVALID_TAG */
    prepare_waiting(&engine, &chal);
    size_t len = test_build_valid_response(
        &env, 1u, 1u, 0u, chal.challenge_id, TEST_SENSOR_1_KEY, base_frame, sizeof base_frame);
    memcpy(frame, base_frame, len);
    frame[TS_HEADER_SIZE + 2u] ^= 0x01u;
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_ERR_INVALID_TAG);
    assert(ts_auth_engine_get_state(&engine) == TS_AUTH_STATE_REJECTED);

    /* 2. Modified baseline resistance header field -> INVALID_TAG */
    prepare_waiting(&engine, &chal);
    len = test_build_valid_response(
        &env, 1u, 1u, 0u, chal.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);
    frame[28] ^= 0x10u;
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_ERR_INVALID_TAG);

    /* 3. Modified authentication tag -> INVALID_TAG */
    prepare_waiting(&engine, &chal);
    len = test_build_valid_response(
        &env, 1u, 1u, 0u, chal.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);
    frame[len - 1u] ^= 0x80u;
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_ERR_INVALID_TAG);
}

static void test_length_bounds_and_malformed_headers(void) {
    ts_test_env_t env;
    test_env_init(&env);

    ts_auth_config_t cfg;
    ts_auth_config_default(&cfg);
    ts_auth_engine_t engine;
    assert(ts_auth_engine_init(&engine, &cfg, &env.platform) == TS_AUTH_OK);

    ts_auth_challenge_t chal;
    ts_auth_result_t res;
    uint8_t frame[TS_MAX_FRAME + 32u];

    /* Truncated frame (< 76 bytes) -> INVALID_MESSAGE */
    prepare_waiting(&engine, &chal);
    size_t len = test_build_valid_response(
        &env, 1u, 1u, 0u, chal.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);
    assert(ts_auth_engine_verify_response(&engine, frame, 75u, &res) == TS_AUTH_ERR_INVALID_MESSAGE);

    /* Oversized frame (> 584 bytes) -> INVALID_MESSAGE */
    prepare_waiting(&engine, &chal);
    assert(ts_auth_engine_verify_response(&engine, frame, TS_AUTH_MAX_FRAME_SIZE + 1u, &res) == TS_AUTH_ERR_INVALID_MESSAGE);

    /* Re-signed bad magic -> INVALID_MESSAGE */
    prepare_waiting(&engine, &chal);
    len = test_build_valid_response(
        &env, 1u, 1u, 0u, chal.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);
    frame[0] = 'X';
    resign_frame(&env, frame, len);
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_ERR_INVALID_MESSAGE);

    /* Re-signed reserved flag bit 7 set -> INVALID_MESSAGE */
    prepare_waiting(&engine, &chal);
    len = test_build_valid_response(
        &env, 1u, 1u, 0u, chal.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);
    frame[5] |= 0x80u;
    resign_frame(&env, frame, len);
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_ERR_INVALID_MESSAGE);

    /* Re-signed sample > 4095 -> INVALID_MESSAGE */
    prepare_waiting(&engine, &chal);
    len = test_build_valid_response(
        &env, 1u, 1u, 0u, chal.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);
    frame[TS_HEADER_SIZE] = 0xFFu;
    frame[TS_HEADER_SIZE + 1u] = 0x1Fu; /* 8191 > 4095 */
    resign_frame(&env, frame, len);
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_ERR_INVALID_MESSAGE);

    /* Re-signed synthetic flag in production mode -> PAYLOAD_INTEGRITY */
    prepare_waiting(&engine, &chal);
    len = test_build_valid_response(
        &env, 1u, 1u, 0u, chal.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);
    frame[5] |= TS_SYNTHETIC;
    resign_frame(&env, frame, len);
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_ERR_PAYLOAD_INTEGRITY);
}

static void test_quality_fault_flags(void) {
    ts_test_env_t env;
    test_env_init(&env);

    ts_auth_config_t cfg;
    ts_auth_config_default(&cfg);
    ts_auth_engine_t engine;
    assert(ts_auth_engine_init(&engine, &cfg, &env.platform) == TS_AUTH_OK);

    ts_auth_challenge_t chal;
    ts_auth_result_t res;
    prepare_waiting(&engine, &chal);

    /* Fixed resistor (zero gain) produces TS_POOR_FIT -> rejected as PAYLOAD_INTEGRITY. */
    ts_window w;
    memset(&w, 0, sizeof w);
    w.device = 1u;
    w.boot = 1u;
    w.sequence = 0u;
    w.challenge = chal.challenge_id;
    test_fill_thermal_samples(&w, 32u, 0.0);

    ts_fit_config fit = {10000.0, 3.3, 12.0, 12.0};
    ts_enrollment enr = {{10000.0, 400.0, 4.0}, {20.0, 70.0, 1.0}, 4.0, 0.5, 3.0};
    ts_health health = {0};
    uint8_t frame[TS_MAX_FRAME];
    size_t len = 0u;
    assert(ts_auth_sensor_build_response(
               &w, &fit, &enr, &health, TEST_SENSOR_1_KEY, &env.platform.crypto,
               frame, sizeof frame, &len) == TS_AUTH_OK);

    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_ERR_PAYLOAD_INTEGRITY);
    assert(ts_auth_engine_get_state(&engine) == TS_AUTH_STATE_REJECTED);
}

int main(void) {
    test_tampered_readings_and_tags();
    test_length_bounds_and_malformed_headers();
    test_quality_fault_flags();
    printf("PASS: test_payload_integrity\n");
    return 0;
}
