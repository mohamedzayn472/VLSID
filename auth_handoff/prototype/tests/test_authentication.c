#include "test_common.h"

static void test_preserved_rfc4231_and_reference_digest(void) {
    uint8_t mac[TS_SHA256_SIZE];
    const uint8_t k2[] = "Jefe";
    const uint8_t d2[] = "what do ya want for nothing?";
    ts_hmac_sha256(k2, 4u, d2, 28u, mac);
    const uint8_t exp2[32] = {
        0x5bu,0xdcu,0xc1u,0x46u,0xbfu,0x60u,0x75u,0x4eu,
        0x6au,0x04u,0x24u,0x26u,0x08u,0x95u,0x75u,0xc7u,
        0x5au,0x00u,0x3fu,0x08u,0x9du,0x27u,0x39u,0x83u,
        0x9du,0xecu,0x58u,0xb9u,0x64u,0xecu,0x38u,0x43u
    };
    assert(ts_ct_equal(mac, exp2, 32u) == 1);

    /* Verify preserved gateway/capture compatibility with required normal.bin fixture. */
    const char *norm_path = "reference/VLSID/thermoseal/evidence/synthetic/preflight-20261130/normal.bin";
    FILE *fp = fopen(norm_path, "rb");
    if (!fp) {
        fprintf(stderr, "FAIL: Required normal.bin fixture is missing. Digest validation cannot be performed.\n");
        assert(fp != NULL);
    }
    uint8_t ref[TS_MAX_FRAME];
    size_t n = fread(ref, 1u, sizeof ref, fp);
    fclose(fp);
    assert(n == TS_HEADER_SIZE + 96u * 4u + TS_TAG_SIZE);
    uint8_t digest[TS_SHA256_SIZE];
    ts_sha256(ref, n, digest);
    const uint8_t expected_sha[32] = {
        0xecu,0xf8u,0x95u,0x8bu,0xccu,0x90u,0x56u,0x25u,
        0xa3u,0x16u,0xafu,0xd6u,0x0eu,0x14u,0xa9u,0xb2u,
        0xacu,0xafu,0xb8u,0x1fu,0x78u,0x55u,0xf2u,0x3fu,
        0x1bu,0x2du,0xe5u,0x66u,0xaeu,0x93u,0xdbu,0xeau
    };
    if (ts_ct_equal(digest, expected_sha, 32u) != 1) {
        fprintf(stderr, "FAIL: normal.bin digest mismatch.\n");
        assert(0);
    }
}

static void test_correct_sensor_response(void) {
    ts_test_env_t env;
    test_env_init(&env);

    ts_auth_config_t cfg;
    ts_auth_config_default(&cfg);

    ts_auth_engine_t engine;
    assert(ts_auth_engine_init(&engine, &cfg, &env.platform) == TS_AUTH_OK);
    assert(ts_auth_engine_get_state(&engine) == TS_AUTH_STATE_IDLE);

    ts_auth_challenge_t chal;
    assert(ts_auth_engine_request_challenge(&engine, 1u, &chal) == TS_AUTH_OK);
    assert(chal.challenge_id != 0u);
    assert(chal.expected_device_id == 1u);
    assert(ts_auth_engine_get_state(&engine) == TS_AUTH_STATE_CHALLENGE_GENERATED);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    assert(ts_auth_engine_get_state(&engine) == TS_AUTH_STATE_WAITING_FOR_RESPONSE);

    uint8_t frame[TS_MAX_FRAME];
    size_t frame_len = test_build_valid_response(
        &env, 1u, 1u, 0u, chal.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);

    ts_mock_timer_advance(&env.timer_ctx, 250u);
    ts_auth_result_t res;
    assert(ts_auth_engine_verify_response(&engine, frame, frame_len, &res) == TS_AUTH_OK);
    assert(ts_auth_engine_get_state(&engine) == TS_AUTH_STATE_AUTHENTICATED);
    assert(res.device_id == 1u);
    assert(res.boot_id == 1u);
    assert(res.sequence == 0u);
    assert(res.challenge_id == chal.challenge_id);
    assert(res.baseline_mohm > 9900000u && res.baseline_mohm < 10100000u);
    assert(res.key_version == 1u);
    assert(res.verified_at_ms == 1250ULL);
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);
    assert(ts_auth_engine_get_state(&engine) == TS_AUTH_STATE_IDLE);
    assert(ts_auth_engine_deinit(&engine) == TS_AUTH_OK);
}

static void test_wrong_key_and_identity(void) {
    ts_test_env_t env;
    test_env_init(&env);

    ts_auth_config_t cfg;
    ts_auth_config_default(&cfg);

    ts_auth_engine_t engine;
    assert(ts_auth_engine_init(&engine, &cfg, &env.platform) == TS_AUTH_OK);

    /* Unknown sensor rejected before issuing challenge. */
    ts_auth_challenge_t chal;
    assert(ts_auth_engine_request_challenge(&engine, 999u, &chal) == TS_AUTH_ERR_UNKNOWN_SENSOR);
    assert(ts_auth_engine_request_challenge(&engine, 0u, &chal) == TS_AUTH_ERR_INVALID_SENSOR_ID);

    /* Sensor 1 expected, but frame signed with Sensor 2 key -> INVALID_TAG. */
    assert(ts_auth_engine_request_challenge(&engine, 1u, &chal) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);

    uint8_t frame[TS_MAX_FRAME];
    size_t frame_len = test_build_valid_response(
        &env, 1u, 1u, 0u, chal.challenge_id, TEST_SENSOR_2_KEY, frame, sizeof frame);

    ts_auth_result_t res;
    assert(ts_auth_engine_verify_response(&engine, frame, frame_len, &res) == TS_AUTH_ERR_INVALID_TAG);
    assert(ts_auth_engine_get_state(&engine) == TS_AUTH_STATE_REJECTED);
    assert(res.device_id == 0u);

    /* Recovery back to IDLE, then frame claiming device=2 signed with Sensor 1 key -> INVALID_SENSOR_ID. */
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);
    assert(ts_auth_engine_request_challenge(&engine, 1u, &chal) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);

    frame_len = test_build_valid_response(
        &env, 2u, 1u, 0u, chal.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);
    assert(ts_auth_engine_verify_response(&engine, frame, frame_len, &res) == TS_AUTH_ERR_INVALID_SENSOR_ID);
    assert(ts_auth_engine_get_state(&engine) == TS_AUTH_STATE_REJECTED);
}

static void test_backend_failures_and_recovery(void) {
    ts_test_env_t env;
    test_env_init(&env);

    ts_auth_config_t cfg;
    ts_auth_config_default(&cfg);

    /* Null pointers */
    assert(ts_auth_engine_init(NULL, &cfg, &env.platform) == TS_AUTH_ERR_INVALID_ARG);
    ts_auth_engine_t engine;
    assert(ts_auth_engine_init(&engine, NULL, &env.platform) == TS_AUTH_ERR_INVALID_ARG);
    assert(ts_auth_engine_init(&engine, &cfg, NULL) == TS_AUTH_ERR_INVALID_ARG);

    assert(ts_auth_engine_init(&engine, &cfg, &env.platform) == TS_AUTH_OK);

    ts_auth_challenge_t chal;
    ts_auth_result_t res;
    assert(ts_auth_engine_request_challenge(&engine, 1u, NULL) == TS_AUTH_ERR_INVALID_ARG);

    /* RNG failure */
    env.random_ctx.fail_get_bytes = 1;
    assert(ts_auth_engine_request_challenge(&engine, 1u, &chal) == TS_AUTH_ERR_RANDOM_FAILURE);
    assert(ts_auth_engine_get_state(&engine) == TS_AUTH_STATE_ERROR);
    env.random_ctx.fail_get_bytes = 0;
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);

    /* Degenerate all-zero RNG output */
    env.random_ctx.force_zero_bytes = 1;
    assert(ts_auth_engine_request_challenge(&engine, 1u, &chal) == TS_AUTH_ERR_RANDOM_FAILURE);
    assert(ts_auth_engine_get_state(&engine) == TS_AUTH_STATE_ERROR);
    env.random_ctx.force_zero_bytes = 0;
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);

    /* Timer failure */
    env.timer_ctx.fail_now_ms = 1;
    assert(ts_auth_engine_request_challenge(&engine, 1u, &chal) == TS_AUTH_ERR_INTERNAL);
    assert(ts_auth_engine_get_state(&engine) == TS_AUTH_STATE_ERROR);
    env.timer_ctx.fail_now_ms = 0;
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);

    /* Crypto HMAC failure */
    assert(ts_auth_engine_request_challenge(&engine, 1u, &chal) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    uint8_t frame[TS_MAX_FRAME];
    size_t frame_len = test_build_valid_response(
        &env, 1u, 1u, 0u, chal.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);

    assert(ts_auth_engine_verify_response(&engine, NULL, frame_len, &res) == TS_AUTH_ERR_INVALID_ARG);
    env.crypto_ctx.fail_hmac = 1;
    assert(ts_auth_engine_verify_response(&engine, frame, frame_len, &res) == TS_AUTH_ERR_CRYPTO_FAILURE);
    assert(ts_auth_engine_get_state(&engine) == TS_AUTH_STATE_ERROR);
    env.crypto_ctx.fail_hmac = 0;

    /* Recovery succeeds cleanly */
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);
    assert(ts_auth_engine_request_challenge(&engine, 1u, &chal) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    frame_len = test_build_valid_response(
        &env, 1u, 1u, 0u, chal.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);
    assert(ts_auth_engine_verify_response(&engine, frame, frame_len, &res) == TS_AUTH_OK);
    assert(ts_auth_engine_get_state(&engine) == TS_AUTH_STATE_AUTHENTICATED);
}

int main(void) {
    test_preserved_rfc4231_and_reference_digest();
    test_correct_sensor_response();
    test_wrong_key_and_identity();
    test_backend_failures_and_recovery();
    printf("PASS: test_authentication\n");
    return 0;
}
