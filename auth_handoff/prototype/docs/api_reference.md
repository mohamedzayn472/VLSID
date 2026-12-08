# ThermoSeal Security Engine API & Error Reference

## 1. Standardized Error Codes (`include/auth_errors.h`)

| Code | Value | Meaning | Security Fault? |
| --- | --- | --- | --- |
| `TS_AUTH_OK` | `0` | Operation succeeded | No |
| `TS_AUTH_ERR_INVALID_ARG` | `-1` | NULL pointer, zero length, or out-of-range parameter | No |
| `TS_AUTH_ERR_INVALID_SENSOR_ID` | `-2` | Zero sensor ID or frame `device` mismatch | Yes |
| `TS_AUTH_ERR_UNKNOWN_SENSOR` | `-3` | Sensor ID not provisioned in key provider | Yes |
| `TS_AUTH_ERR_KEY_INVALID` | `-4` | Missing, revoked, zeroed, or disallowed fixture key | Yes |
| `TS_AUTH_ERR_INVALID_MESSAGE` | `-5` | Malformed `TSW1` header, length, or sample `> 4095` | Yes |
| `TS_AUTH_ERR_INVALID_CHALLENGE` | `-6` | Challenge ID mismatch or zero challenge | Yes |
| `TS_AUTH_ERR_CHALLENGE_EXPIRED` | `-7` | Monotonic clock exceeded challenge `expires_at_ms` | Yes |
| `TS_AUTH_ERR_REPLAYED_RESPONSE` | `-8` | Consumed challenge, stale boot, or reused random boot epoch | Yes |
| `TS_AUTH_ERR_DUPLICATE_RESPONSE` | `-9` | Exact duplicate frame SHA-256 detected | Yes |
| `TS_AUTH_ERR_INVALID_TAG` | `-10` | Constant-time HMAC-SHA-256 comparison failed | Yes |
| `TS_AUTH_ERR_PAYLOAD_INTEGRITY` | `-11` | Authenticated `TS_POOR_FIT`/`TS_DROPOUT`/`TS_ID_MISMATCH` or disallowed `TS_SYNTHETIC` | Yes |
| `TS_AUTH_ERR_SEQUENCE_VIOLATION` | `-12` | Non-increasing `sequence` on same boot or `UINT32_MAX` exhaustion | Yes |
| `TS_AUTH_ERR_RANDOM_FAILURE` | `-13` | RNG backend error or degenerate (`0` / `0xFFFFFFFF`) output | No |
| `TS_AUTH_ERR_CRYPTO_FAILURE` | `-14` | Crypto backend reported internal failure | No |
| `TS_AUTH_ERR_STORAGE_FAILURE` | `-15` | Persistent storage I/O, CRC-32 corruption, or generation rollback | No |
| `TS_AUTH_ERR_INVALID_STATE` | `-16` | Operation or state transition invalid in current state | Yes |
| `TS_AUTH_ERR_INTERNAL` | `-17` | Internal invariant, timer failure/rollback, or capacity error | No |

Helper functions:
- `const char *ts_auth_err_str(ts_auth_err_t err)`
- `int ts_auth_err_is_security_fault(ts_auth_err_t err)`

---

## 2. Authentication Engine API (`include/auth_engine.h`)

- `void ts_auth_config_default(ts_auth_config_t *cfg)`  
  Populates safe production defaults (`challenge_ttl_ms = 5000`, `allow_synthetic = 0`, `reject_quality_faults = 1`, `boot_policy = TS_BOOT_MONOTONIC`, `min_samples = 4`, `max_samples = 128`).
- `ts_auth_err_t ts_auth_engine_init(ts_auth_engine_t *engine, const ts_auth_config_t *config, const ts_auth_platform_t *platform)`  
  Caller owns `engine` and `platform->*.ctx`. Validates all HAL callbacks, initializes key manager and state machine, and increments persistent `controller_epoch`.
- `ts_auth_err_t ts_auth_engine_deinit(ts_auth_engine_t *engine)`  
  Zeroizes `engine` memory and marks uninitialized.
- `ts_auth_err_t ts_auth_engine_reset(ts_auth_engine_t *engine)`  
  Resets a terminal/faulted session back to `TS_AUTH_STATE_IDLE` and clears `active_challenge`.
- `ts_auth_err_t ts_auth_engine_request_challenge(ts_auth_engine_t *engine, uint32_t expected_device_id, ts_auth_challenge_t *out_challenge)`  
  Requires `IDLE`. Validates sensor key availability, generates random non-zero challenge bound to `expected_device_id` and `expires_at_ms`, transitions to `CHALLENGE_GENERATED`.
- `ts_auth_err_t ts_auth_engine_mark_waiting(ts_auth_engine_t *engine)`  
  Transitions `CHALLENGE_GENERATED -> WAITING_FOR_RESPONSE`.
- `ts_auth_err_t ts_auth_engine_check_timeout(ts_auth_engine_t *engine)`  
  Evaluates `now_ms` against `expires_at_ms`; transitions to `EXPIRED` if elapsed.
- `ts_auth_err_t ts_auth_engine_verify_response(ts_auth_engine_t *engine, const uint8_t *frame, size_t frame_len, ts_auth_result_t *out_result)`  
  Zeroes `out_result` on entry. Verifies expiration, length, HMAC-SHA-256 (scrubbing temporary key), SHA-256 duplicate cache & persisted hash, `TSW1` header/samples, sensor ID, challenge, freshness, quality flags, and atomically commits `ts_freshness_record_t` before returning `TS_AUTH_OK`.
- `ts_auth_state_t ts_auth_engine_get_state(const ts_auth_engine_t *engine)` / `ts_auth_err_t ts_auth_engine_get_last_error(const ts_auth_engine_t *engine)`
- `ts_auth_err_t ts_auth_sensor_build_response(...)`  
  Sensor-side helper wrapping `ts_analyze()`, `ts_encode()`, stack scrubbing, and `HMAC-SHA-256` tagging.

---

## 3. State Machine & Key Manager APIs (`include/auth_state.h`, `include/key_manager.h`)

- `ts_auth_sm_init`, `ts_auth_sm_can_transition`, `ts_auth_sm_transition`, `ts_auth_sm_reset`, `ts_auth_state_name`.
- `ts_km_init`, `ts_km_validate_sensor`, `ts_km_get_sensor_key`, `ts_km_provision_key`, `ts_km_revoke_key`, `ts_km_is_public_fixture_key`, `ts_km_scrub_key`.

---

## 4. Platform HAL Interfaces (`include/auth_platform_if.h`, `include/auth_crypto_if.h`)

- `ts_crypto_if_t`: `hmac_sha256`, `sha256`, `ct_equal`, `zeroize`.
- `ts_random_if_t`: `get_bytes` (`0` on success, `< 0` on hardware entropy fault).
- `ts_timer_if_t`: `now_ms` (`0` on success, `< 0` on timer fault).
- `ts_storage_if_t`: `load_freshness`, `save_freshness`, `load_controller_epoch`, `increment_controller_epoch`, plus `ts_freshness_record_crc32()`.
- `ts_key_provider_if_t`: `get_key` (`0` found, `-2` unknown sensor, `< 0` fault), optional `set_key` and `revoke_key`.
