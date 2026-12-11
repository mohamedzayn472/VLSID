#include "auth_state.h"
#include <stddef.h>

void ts_auth_sm_init(ts_auth_sm_t *sm) {
    if (!sm) {
        return;
    }
    sm->state = TS_AUTH_STATE_IDLE;
    sm->last_error = TS_AUTH_OK;
    sm->transition_count = 0u;
}

int ts_auth_sm_can_transition(ts_auth_state_t from, ts_auth_state_t to) {
    switch (from) {
        case TS_AUTH_STATE_IDLE:
            return to == TS_AUTH_STATE_CHALLENGE_GENERATED ||
                   to == TS_AUTH_STATE_ERROR;

        case TS_AUTH_STATE_CHALLENGE_GENERATED:
            return to == TS_AUTH_STATE_WAITING_FOR_RESPONSE ||
                   to == TS_AUTH_STATE_EXPIRED ||
                   to == TS_AUTH_STATE_ERROR;

        case TS_AUTH_STATE_WAITING_FOR_RESPONSE:
            return to == TS_AUTH_STATE_VERIFYING ||
                   to == TS_AUTH_STATE_EXPIRED ||
                   to == TS_AUTH_STATE_REJECTED ||
                   to == TS_AUTH_STATE_ERROR;

        case TS_AUTH_STATE_VERIFYING:
            return to == TS_AUTH_STATE_AUTHENTICATED ||
                   to == TS_AUTH_STATE_REJECTED ||
                   to == TS_AUTH_STATE_EXPIRED ||
                   to == TS_AUTH_STATE_ERROR;

        case TS_AUTH_STATE_AUTHENTICATED:
        case TS_AUTH_STATE_REJECTED:
        case TS_AUTH_STATE_EXPIRED:
            return to == TS_AUTH_STATE_IDLE ||
                   to == TS_AUTH_STATE_ERROR;

        case TS_AUTH_STATE_ERROR:
            return to == TS_AUTH_STATE_IDLE;

        default:
            return 0;
    }
}

ts_auth_err_t ts_auth_sm_transition(ts_auth_sm_t *sm, ts_auth_state_t to, ts_auth_err_t reason) {
    if (!sm) {
        return TS_AUTH_ERR_INVALID_ARG;
    }
    if (!ts_auth_sm_can_transition(sm->state, to)) {
        sm->last_error = TS_AUTH_ERR_INVALID_STATE;
        return TS_AUTH_ERR_INVALID_STATE;
    }
    sm->state = to;
    sm->last_error = reason;
    if (sm->transition_count < UINT32_MAX) {
        sm->transition_count += 1u;
    }
    return TS_AUTH_OK;
}

ts_auth_err_t ts_auth_sm_reset(ts_auth_sm_t *sm) {
    if (!sm) {
        return TS_AUTH_ERR_INVALID_ARG;
    }
    if (sm->state == TS_AUTH_STATE_IDLE) {
        sm->last_error = TS_AUTH_OK;
        return TS_AUTH_OK;
    }
    return ts_auth_sm_transition(sm, TS_AUTH_STATE_IDLE, TS_AUTH_OK);
}

const char *ts_auth_state_name(ts_auth_state_t state) {
    switch (state) {
        case TS_AUTH_STATE_IDLE:                 return "IDLE";
        case TS_AUTH_STATE_CHALLENGE_GENERATED:  return "CHALLENGE_GENERATED";
        case TS_AUTH_STATE_WAITING_FOR_RESPONSE: return "WAITING_FOR_RESPONSE";
        case TS_AUTH_STATE_VERIFYING:            return "VERIFYING";
        case TS_AUTH_STATE_AUTHENTICATED:        return "AUTHENTICATED";
        case TS_AUTH_STATE_REJECTED:             return "REJECTED";
        case TS_AUTH_STATE_EXPIRED:              return "EXPIRED";
        case TS_AUTH_STATE_ERROR:                return "ERROR";
        default:                                 return "UNKNOWN";
    }
}
