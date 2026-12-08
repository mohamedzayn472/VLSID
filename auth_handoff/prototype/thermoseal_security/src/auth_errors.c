#include "auth_errors.h"

const char *ts_auth_err_str(ts_auth_err_t err) {
    switch (err) {
        case TS_AUTH_OK:                     return "OK";
        case TS_AUTH_ERR_INVALID_ARG:        return "INVALID_ARG";
        case TS_AUTH_ERR_INVALID_SENSOR_ID:  return "INVALID_SENSOR_ID";
        case TS_AUTH_ERR_UNKNOWN_SENSOR:     return "UNKNOWN_SENSOR";
        case TS_AUTH_ERR_KEY_INVALID:        return "KEY_MISSING_OR_INVALID";
        case TS_AUTH_ERR_INVALID_MESSAGE:    return "INVALID_MESSAGE";
        case TS_AUTH_ERR_INVALID_CHALLENGE:  return "INVALID_CHALLENGE";
        case TS_AUTH_ERR_CHALLENGE_EXPIRED:  return "CHALLENGE_EXPIRED";
        case TS_AUTH_ERR_REPLAYED_RESPONSE:  return "REPLAYED_RESPONSE";
        case TS_AUTH_ERR_DUPLICATE_RESPONSE: return "DUPLICATE_RESPONSE";
        case TS_AUTH_ERR_INVALID_TAG:        return "INVALID_TAG";
        case TS_AUTH_ERR_PAYLOAD_INTEGRITY:  return "PAYLOAD_INTEGRITY_FAILURE";
        case TS_AUTH_ERR_SEQUENCE_VIOLATION: return "SEQUENCE_VIOLATION";
        case TS_AUTH_ERR_RANDOM_FAILURE:     return "RANDOM_FAILURE";
        case TS_AUTH_ERR_CRYPTO_FAILURE:     return "CRYPTO_FAILURE";
        case TS_AUTH_ERR_STORAGE_FAILURE:    return "STORAGE_FAILURE";
        case TS_AUTH_ERR_INVALID_STATE:      return "INVALID_STATE_TRANSITION";
        case TS_AUTH_ERR_INTERNAL:           return "INTERNAL_ERROR";
        default:                             return "UNKNOWN_ERROR";
    }
}

int ts_auth_err_is_security_fault(ts_auth_err_t err) {
    switch (err) {
        case TS_AUTH_ERR_INVALID_SENSOR_ID:
        case TS_AUTH_ERR_UNKNOWN_SENSOR:
        case TS_AUTH_ERR_KEY_INVALID:
        case TS_AUTH_ERR_INVALID_MESSAGE:
        case TS_AUTH_ERR_INVALID_CHALLENGE:
        case TS_AUTH_ERR_CHALLENGE_EXPIRED:
        case TS_AUTH_ERR_REPLAYED_RESPONSE:
        case TS_AUTH_ERR_DUPLICATE_RESPONSE:
        case TS_AUTH_ERR_INVALID_TAG:
        case TS_AUTH_ERR_PAYLOAD_INTEGRITY:
        case TS_AUTH_ERR_SEQUENCE_VIOLATION:
        case TS_AUTH_ERR_INVALID_STATE:
            return 1;
        default:
            return 0;
    }
}
