#include "test_common.h"

static void test_sm_transitions(void) {
    ts_auth_sm_t sm;
    ts_auth_sm_init(&sm);
    assert(sm.state == TS_AUTH_STATE_IDLE);
    assert(strcmp(ts_auth_state_name(TS_AUTH_STATE_IDLE), "IDLE") == 0);
    assert(strcmp(ts_auth_state_name(TS_AUTH_STATE_ERROR), "ERROR") == 0);
    assert(strcmp(ts_auth_err_str(TS_AUTH_OK), "OK") == 0);
    assert(ts_auth_err_is_security_fault(TS_AUTH_ERR_INVALID_TAG) == 1);
    assert(ts_auth_err_is_security_fault(TS_AUTH_OK) == 0);

    /* Forbidden transitions */
    assert(ts_auth_sm_transition(&sm, TS_AUTH_STATE_VERIFYING, TS_AUTH_OK) == TS_AUTH_ERR_INVALID_STATE);
    assert(ts_auth_sm_transition(&sm, TS_AUTH_STATE_AUTHENTICATED, TS_AUTH_OK) == TS_AUTH_ERR_INVALID_STATE);
    assert(sm.state == TS_AUTH_STATE_IDLE);

    /* Valid full path */
    assert(ts_auth_sm_transition(&sm, TS_AUTH_STATE_CHALLENGE_GENERATED, TS_AUTH_OK) == TS_AUTH_OK);
    assert(ts_auth_sm_transition(&sm, TS_AUTH_STATE_WAITING_FOR_RESPONSE, TS_AUTH_OK) == TS_AUTH_OK);
    assert(ts_auth_sm_transition(&sm, TS_AUTH_STATE_VERIFYING, TS_AUTH_OK) == TS_AUTH_OK);

    /* Cannot reset mid-verification */
    assert(ts_auth_sm_reset(&sm) == TS_AUTH_ERR_INVALID_STATE);

    assert(ts_auth_sm_transition(&sm, TS_AUTH_STATE_AUTHENTICATED, TS_AUTH_OK) == TS_AUTH_OK);
    assert(ts_auth_sm_transition(&sm, TS_AUTH_STATE_WAITING_FOR_RESPONSE, TS_AUTH_OK) == TS_AUTH_ERR_INVALID_STATE);
    assert(ts_auth_sm_reset(&sm) == TS_AUTH_OK);
    assert(sm.state == TS_AUTH_STATE_IDLE);

    /* ERROR requires reset before CHALLENGE_GENERATED */
    assert(ts_auth_sm_transition(&sm, TS_AUTH_STATE_ERROR, TS_AUTH_ERR_INTERNAL) == TS_AUTH_OK);
    assert(ts_auth_sm_transition(&sm, TS_AUTH_STATE_CHALLENGE_GENERATED, TS_AUTH_OK) == TS_AUTH_ERR_INVALID_STATE);
    assert(ts_auth_sm_reset(&sm) == TS_AUTH_OK);
    assert(sm.state == TS_AUTH_STATE_IDLE);
}

static void test_engine_state_guards(void) {
    ts_test_env_t env;
    test_env_init(&env);

    ts_auth_config_t cfg;
    ts_auth_config_default(&cfg);
    ts_auth_engine_t engine;
    assert(ts_auth_engine_init(&engine, &cfg, &env.platform) == TS_AUTH_OK);

    uint8_t dummy[TS_AUTH_MIN_FRAME_SIZE] = {0};
    ts_auth_result_t res;
    ts_auth_challenge_t chal;

    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_ERR_INVALID_STATE);
    assert(ts_auth_engine_verify_response(&engine, dummy, sizeof dummy, &res) == TS_AUTH_ERR_INVALID_STATE);
    assert(ts_auth_engine_check_timeout(&engine) == TS_AUTH_ERR_INVALID_STATE);

    assert(ts_auth_engine_request_challenge(&engine, 1u, &chal) == TS_AUTH_OK);
    assert(ts_auth_engine_request_challenge(&engine, 1u, &chal) == TS_AUTH_ERR_INVALID_STATE);
    assert(ts_auth_engine_verify_response(&engine, dummy, sizeof dummy, &res) == TS_AUTH_ERR_INVALID_STATE);
}

int main(void) {
    test_sm_transitions();
    test_engine_state_guards();
    printf("PASS: test_state_machine\n");
    return 0;
}
