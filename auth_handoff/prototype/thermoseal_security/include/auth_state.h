#ifndef THERMOSEAL_AUTH_STATE_H
#define THERMOSEAL_AUTH_STATE_H

/**
 * @file auth_state.h
 * @brief Explicit authentication state machine for ThermoSeal sessions.
 */

#include "auth_errors.h"
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/**
 * @brief Authentication session states.
 */
typedef enum {
    TS_AUTH_STATE_IDLE = 0,                 /**< No active challenge; ready to begin. */
    TS_AUTH_STATE_CHALLENGE_GENERATED = 1,  /**< Fresh challenge generated and bound to sensor. */
    TS_AUTH_STATE_WAITING_FOR_RESPONSE = 2, /**< Challenge dispatched; awaiting TSW1 frame. */
    TS_AUTH_STATE_VERIFYING = 3,            /**< Verifying HMAC, format, challenge, and freshness. */
    TS_AUTH_STATE_AUTHENTICATED = 4,        /**< Response verified and freshness committed. */
    TS_AUTH_STATE_REJECTED = 5,             /**< Response failed security or integrity checks. */
    TS_AUTH_STATE_EXPIRED = 6,              /**< Active challenge expired before verification. */
    TS_AUTH_STATE_ERROR = 7                 /**< Platform/storage/internal fault; requires explicit reset. */
} ts_auth_state_t;

/**
 * @brief State machine context owned by the authentication engine.
 */
typedef struct {
    ts_auth_state_t state;
    ts_auth_err_t last_error;
    uint32_t transition_count;
} ts_auth_sm_t;

/**
 * @brief Initialize state machine to TS_AUTH_STATE_IDLE.
 *
 * @param sm Caller-owned state machine instance.
 */
void ts_auth_sm_init(ts_auth_sm_t *sm);

/**
 * @brief Check whether a transition from `from` to `to` is valid.
 *
 * @param from Current state.
 * @param to   Proposed target state.
 * @return 1 if valid, 0 if invalid.
 */
int ts_auth_sm_can_transition(ts_auth_state_t from, ts_auth_state_t to);

/**
 * @brief Execute a validated state transition and record `reason`.
 *
 * @param sm     Caller-owned state machine instance.
 * @param to     Target state.
 * @param reason Error code associated with the transition (TS_AUTH_OK on success).
 * @return TS_AUTH_OK on valid transition, TS_AUTH_ERR_INVALID_ARG if sm is NULL,
 *         or TS_AUTH_ERR_INVALID_STATE if the transition is forbidden.
 */
ts_auth_err_t ts_auth_sm_transition(ts_auth_sm_t *sm, ts_auth_state_t to, ts_auth_err_t reason);

/**
 * @brief Explicitly recover/reset a session state machine back to TS_AUTH_STATE_IDLE.
 *        Allowed from IDLE, AUTHENTICATED, REJECTED, EXPIRED, and ERROR.
 *        Rejected while actively VERIFYING.
 *
 * @param sm Caller-owned state machine instance.
 * @return TS_AUTH_OK or TS_AUTH_ERR_INVALID_STATE / TS_AUTH_ERR_INVALID_ARG.
 */
ts_auth_err_t ts_auth_sm_reset(ts_auth_sm_t *sm);

/**
 * @brief Return a static human-readable name for a state.
 *
 * @param state State enum value.
 * @return Null-terminated static string.
 */
const char *ts_auth_state_name(ts_auth_state_t state);

#ifdef __cplusplus
}
#endif

#endif /* THERMOSEAL_AUTH_STATE_H */
