# ThermoSeal Challenge-Response Protocol, Freshness & Payload Integrity

## 1. Challenge-Bound Authentication Flow

1. **Challenge Request (`ts_auth_engine_request_challenge`):**
   - Controller validates `expected_device_id != 0` and verifies via `ts_km_validate_sensor()` that the sensor has an active, non-revoked key.
   - Controller samples monotonic clock `issued_at_ms` and draws a 32-bit random non-zero challenge from `ts_random_if_t` (retrying up to 4 times if `0` or `UINT32_MAX` or equal to previous challenge; failing closed with `TS_AUTH_ERR_RANDOM_FAILURE` on RNG failure).
   - Challenge is bound to `expected_device_id`, `expires_at_ms = issued_at_ms + challenge_ttl_ms`, and `controller_epoch`.
   - State transitions `IDLE -> CHALLENGE_GENERATED`.
2. **Dispatch (`ts_auth_engine_mark_waiting`):**
   - Controller transmits `(expected_device_id, challenge_id)` to the sensor; state transitions `CHALLENGE_GENERATED -> WAITING_FOR_RESPONSE`.
3. **Sensor Response Construction (`ts_auth_sensor_build_response` / `capture.c`):**
   - Genuine sensor performs excitation/ADC acquisition (`acquire`), optional thermal analysis (`ts_analyze`), `TSW1` canonical encoding (`ts_encode`), and computes `HMAC-SHA-256(K_sensor, payload[0 .. 40+4*count-1])`.
   - Sensor stack copy of `ts_window` is scrubbed immediately; on error, partial output buffer is scrubbed.
4. **Verification (`ts_auth_engine_verify_response`):**
   - Checks state == `WAITING_FOR_RESPONSE`, active challenge unconsumed, and `now_ms <= expires_at_ms` (`WAITING_FOR_RESPONSE -> VERIFYING`).
   - Validates wire length (`76 <= frame_len <= 584`).
   - Retrieves `K_sensor` for `expected_device_id` (NOT from unauthenticated frame header).
   - Computes expected `HMAC-SHA-256` and verifies trailing 32-byte tag via constant-time `ct_equal()` **before** trusting any parsed field. Temporary key buffer is immediately zeroized.
   - Computes SHA-256 over full frame and checks the in-memory duplicate cache (`8` entries) and persisted `last_frame_hash`.
   - Validates `TSW1` magic, `version == 1`, reserved bit `7 == 0`, `min_samples <= count <= max_samples`, `frame_len == 72 + 4 * count`, `interval_us > 0`, all `drive`/`adc <= 4095`, `device_id == expected_device_id`, synthetic flag policy, and `challenge_id == active_challenge.challenge_id`.
   - Validates freshness against `ts_freshness_record_t` (CRC-32 verified).
   - Evaluates payload quality flags (`TS_POOR_FIT | TS_DROPOUT | TS_ID_MISMATCH`) if `reject_quality_faults == 1`.
   - Atomically commits updated `ts_freshness_record_t` via `save_freshness()`, inserts digest into duplicate cache, marks challenge consumed, and transitions `VERIFYING -> AUTHENTICATED`.

---

## 2. Wire Format (`TSW1` v1, `72 + 4 * count` bytes)

All multi-byte fields are unsigned little-endian (`<`):

| Offset | Size | Field | Notes |
| --- | --- | --- | --- |
| `0..3` | 4 | Magic | ASCII `"TSW1"` |
| `4` | 1 | Version | Must be `1` |
| `5` | 1 | Flags | `0x01` Probe, `0x02` Poor Fit, `0x04` Drift, `0x08` Dropout, `0x10` ID Mismatch, `0x20` Unenrolled, `0x40` Synthetic, `0x80` Reserved (`0`) |
| `6..7` | 2 | `count` | `1..128` (`>= 4` for `ts_analyze`) |
| `8..11` | 4 | `device` | 32-bit sensor ID (`!= 0`) |
| `12..15` | 4 | `boot` | Persistent boot counter or boot epoch ID |
| `16..19` | 4 | `sequence` | Per-boot monotonic window index (`0..UINT32_MAX-1`) |
| `20..23` | 4 | `challenge` | Bound challenge ID (`!= 0`) |
| `24..27` | 4 | `interval_us` | Sample period in microseconds (`> 0`) |
| `28..31` | 4 | `baseline_mohm` | Fitted baseline resistance (`mΩ`) |
| `32..35` | 4 | `gain_mohm_per_mw` | Fitted self-heating gain (`mΩ/mW`) |
| `36..39` | 4 | `tau_ms` | Fitted thermal time constant (`ms`) |
| `40 .. 40+4*count-1` | `4*count` | Samples | `(drive, adc)` `uint16_t` pairs, each `0..4095` |
| `40+4*count .. 71+4*count` | 32 | Tag | `HMAC-SHA-256(K_sensor, frame[0 .. 40+4*count-1])` |

---

## 3. Freshness, Replay Protection & Boot Policies

- **Monotonic Boot Mode (`TS_BOOT_MONOTONIC`, default):**
  - Requires `(boot > rec.last_boot)` OR `(boot == rec.last_boot && sequence > rec.last_sequence)`.
  - Smaller `boot` returns `TS_AUTH_ERR_REPLAYED_RESPONSE`; equal `boot` with `sequence <= last_sequence` returns `TS_AUTH_ERR_SEQUENCE_VIOLATION`.
- **Random Boot Epoch Mode (`TS_BOOT_RANDOM_EPOCH`):**
  - Does **not** assume numeric monotonicity across sensor restarts.
  - Maintains a bounded ring buffer (`TS_BOOT_HISTORY_CAP = 16`) of previously seen boot IDs inside `ts_freshness_record_t`.
  - If `boot == rec.last_boot`, `sequence` must strictly exceed `rec.last_sequence`.
  - If `boot != rec.last_boot`, `boot` must not appear in `boot_history` (otherwise `TS_AUTH_ERR_REPLAYED_RESPONSE`).
- **Controller Restart Recovery:**
  - `ts_auth_engine_init()` increments `controller_epoch` in durable storage (`increment_controller_epoch`).
  - Persisted `ts_freshness_record_t` records are protected by IEEE CRC-32 and `record_generation` monotonic rollback checks.

---

## 4. Payload Integrity & Key Management

- **Complete Coverage:** `HMAC-SHA-256` covers the entire 40-byte header (identity, boot, sequence, challenge, timing, fitted features, flags) and all `count` raw `(drive, adc)` sample pairs.
- **No Unauthenticated Leakage:** `out_result` is zeroed on entry and remains zeroed on every error path.
- **Key Hygiene (`key_manager.c`):**
  - Rejects all-zero keys and revoked keys.
  - Rejects `PUBLIC_FIXTURE_KEY` (`0x00..0x1f`) whenever `allow_synthetic == 0`.
  - Supports key rotation via monotonic `key_version` and immediate scrubbing via `ts_km_scrub_key()`.
