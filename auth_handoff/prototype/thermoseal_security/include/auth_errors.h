#ifndef THERMOSEAL_AUTH_ERRORS_H
#define THERMOSEAL_AUTH_ERRORS_H

/**
 * @file auth_errors.h
 * @brief Standardized error codes for the ThermoSeal authentication engine.
 */

#ifdef __cplusplus
extern "C" {
#endif

/**
 * @brief Unique error codes returned by ThermoSeal security modules.
 */
typedef enum {
    TS_AUTH_OK = 0,                      /**< Operation succeeded. */
    TS_AUTH_ERR_INVALID_ARG = -1,        /**< NULL pointer, zero length, or out-of-range argument. */
    TS_AUTH_ERR_INVALID_SENSOR_ID = -2,  /**< Zero sensor ID or response device ID mismatch. */
    TS_AUTH_ERR_UNKNOWN_SENSOR = -3,     /**< Sensor ID is not provisioned in key manager. */
    TS_AUTH_ERR_KEY_INVALID = -4,        /**< Missing, revoked, zeroed, or disallowed key. */
    TS_AUTH_ERR_INVALID_MESSAGE = -5,    /**< Malformed TSW1 header, length, or sample bounds. */
    TS_AUTH_ERR_INVALID_CHALLENGE = -6,  /**< No active challenge or challenge ID mismatch. */
    TS_AUTH_ERR_CHALLENGE_EXPIRED = -7,  /**< Active challenge exceeded its monotonic TTL. */
    TS_AUTH_ERR_REPLAYED_RESPONSE = -8,  /**< Consumed challenge, stale boot/seq, or old epoch. */
    TS_AUTH_ERR_DUPLICATE_RESPONSE = -9, /**< Exact duplicate frame digest detected. */
    TS_AUTH_ERR_INVALID_TAG = -10,       /**< Constant-time HMAC-SHA-256 verification failed. */
    TS_AUTH_ERR_PAYLOAD_INTEGRITY = -11, /**< Authenticated payload failed quality/identity/origin check. */
    TS_AUTH_ERR_SEQUENCE_VIOLATION = -12,/**< Non-increasing sequence or sequence exhaustion. */
    TS_AUTH_ERR_RANDOM_FAILURE = -13,    /**< Hardware/platform RNG failed or returned degenerate entropy. */
    TS_AUTH_ERR_CRYPTO_FAILURE = -14,    /**< Cryptographic backend reported an internal error. */
    TS_AUTH_ERR_STORAGE_FAILURE = -15,   /**< Persistent storage read/write/commit or rollback fault. */
    TS_AUTH_ERR_INVALID_STATE = -16,     /**< Operation invalid for current authentication state. */
    TS_AUTH_ERR_INTERNAL = -17           /**< Internal invariant, timer, or capacity error. */
} ts_auth_err_t;

/**
 * @brief Return a constant human-readable string describing an error code.
 *        Never includes secret key material or raw frame bytes.
 *
 * @param err Standardized error code.
 * @return Null-terminated static string.
 */
const char *ts_auth_err_str(ts_auth_err_t err);

/**
 * @brief Return non-zero if the error code represents an active security
 *        violation (tampering, replay, key abuse, or state violation).
 *
 * @param err Standardized error code.
 * @return 1 if security fault, 0 otherwise.
 */
int ts_auth_err_is_security_fault(ts_auth_err_t err);

#ifdef __cplusplus
}
#endif

#endif /* THERMOSEAL_AUTH_ERRORS_H */
