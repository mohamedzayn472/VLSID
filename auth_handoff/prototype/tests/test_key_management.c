#include "test_common.h"

static void test_key_lifecycle_and_policies(void) {
    ts_test_env_t env;
    test_env_init(&env);

    ts_key_manager_t km;
    assert(ts_km_init(&km, &env.platform.key_provider, &env.platform.crypto, 0u) == TS_AUTH_OK);

    /* Reject all-zero key provisioning */
    uint8_t zeros[TS_KEY_SIZE_BYTES] = {0};
    assert(ts_km_provision_key(&km, 3u, zeros, sizeof zeros, 1u) == TS_AUTH_ERR_KEY_INVALID);

    /* Reject PUBLIC_FIXTURE_KEY in production mode */
    uint8_t fixture_key[TS_KEY_SIZE_BYTES];
    for (uint8_t i = 0u; i < TS_KEY_SIZE_BYTES; ++i) {
        fixture_key[i] = i;
    }
    assert(ts_km_is_public_fixture_key(fixture_key) == 1);
    assert(ts_km_provision_key(&km, 3u, fixture_key, sizeof fixture_key, 1u) == TS_AUTH_ERR_KEY_INVALID);

    /* Sensor 1 lookup + scrub */
    uint8_t out_key[TS_KEY_SIZE_BYTES];
    uint32_t ver = 0u;
    assert(ts_km_get_sensor_key(&km, 1u, 0u, out_key, &ver) == TS_AUTH_OK);
    assert(ver == 1u);
    assert(memcmp(out_key, TEST_SENSOR_1_KEY, TS_KEY_SIZE_BYTES) == 0);
    ts_km_scrub_key(&km, out_key, sizeof out_key);
    assert(memcmp(out_key, zeros, TS_KEY_SIZE_BYTES) == 0);

    /* Unknown sensor */
    assert(ts_km_validate_sensor(&km, 404u) == TS_AUTH_ERR_UNKNOWN_SENSOR);

    /* Provider failure */
    env.kp_ctx.fail_get_key = 1;
    assert(ts_km_validate_sensor(&km, 1u) == TS_AUTH_ERR_KEY_INVALID);
    env.kp_ctx.fail_get_key = 0;

    /* Synthetic mode allows PUBLIC_FIXTURE_KEY ONLY for synthetic frames */
    ts_key_manager_t km_synth;
    assert(ts_km_init(&km_synth, &env.platform.key_provider, &env.platform.crypto, 1u) == TS_AUTH_OK);
    assert(ts_km_provision_key(&km_synth, 10u, fixture_key, sizeof fixture_key, 1u) == TS_AUTH_OK);
    assert(ts_km_get_sensor_key(&km_synth, 10u, 0u, out_key, &ver) == TS_AUTH_ERR_KEY_INVALID);
    assert(ts_km_get_sensor_key(&km_synth, 10u, 1u, out_key, &ver) == TS_AUTH_OK);
    ts_km_scrub_key(&km_synth, out_key, sizeof out_key);

    /* Key rotation with auth_engine */
    ts_auth_config_t cfg;
    ts_auth_config_default(&cfg);
    ts_auth_engine_t engine;
    assert(ts_auth_engine_init(&engine, &cfg, &env.platform) == TS_AUTH_OK);

    uint8_t rotated_key[TS_KEY_SIZE_BYTES];
    memcpy(rotated_key, TEST_SENSOR_1_KEY, TS_KEY_SIZE_BYTES);
    rotated_key[0] ^= 0xFFu;
    assert(ts_km_provision_key(&engine.key_manager, 1u, rotated_key, sizeof rotated_key, 2u) == TS_AUTH_OK);

    ts_auth_challenge_t chal;
    ts_auth_result_t res;
    assert(ts_auth_engine_request_challenge(&engine, 1u, &chal) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);

    /* Old key fails */
    uint8_t frame[TS_MAX_FRAME];
    size_t len = test_build_valid_response(
        &env, 1u, 1u, 0u, chal.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_ERR_INVALID_TAG);

    /* New rotated key succeeds */
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);
    assert(ts_auth_engine_request_challenge(&engine, 1u, &chal) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    len = test_build_valid_response(
        &env, 1u, 1u, 0u, chal.challenge_id, rotated_key, frame, sizeof frame);
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_OK);
    assert(res.key_version == 2u);

    /* Revocation blocks future challenge generation */
    assert(ts_km_revoke_key(&engine.key_manager, 1u) == TS_AUTH_OK);
    assert(ts_auth_engine_reset(&engine) == TS_AUTH_OK);
    assert(ts_auth_engine_request_challenge(&engine, 1u, &chal) == TS_AUTH_ERR_KEY_INVALID);

    ts_mock_key_provider_scrub(&env.kp_ctx);
}

int main(void) {
    test_key_lifecycle_and_policies();
    printf("PASS: test_key_management\n");
    return 0;
}
