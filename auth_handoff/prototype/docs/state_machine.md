# Authentication State Machine Specification

## 1. States

| State | Value | Description |
| --- | --- | --- |
| `TS_AUTH_STATE_IDLE` | 0 | Initial / reset state. Ready to request a new challenge. |
| `TS_AUTH_STATE_CHALLENGE_GENERATED` | 1 | Fresh random challenge generated and bound to sensor ID and TTL. |
| `TS_AUTH_STATE_WAITING_FOR_RESPONSE` | 2 | Challenge dispatched; waiting for a raw `TSW1` response frame. |
| `TS_AUTH_STATE_VERIFYING` | 3 | Transient verification state (HMAC, header, freshness, storage commit). |
| `TS_AUTH_STATE_AUTHENTICATED` | 4 | Terminal success state; response accepted and freshness persisted. |
| `TS_AUTH_STATE_REJECTED` | 5 | Terminal rejection state; security, challenge, replay, or integrity failure. |
| `TS_AUTH_STATE_EXPIRED` | 6 | Terminal timeout state; monotonic clock exceeded `expires_at_ms`. |
| `TS_AUTH_STATE_ERROR` | 7 | Platform/storage/RNG/crypto/timer fault; requires explicit `reset()`. |

---

## 2. State Diagram

```text
                       request_challenge()
    +--------------------------------------------------------+
    |                                                        v
  [IDLE] <--reset()--- [AUTHENTICATED / REJECTED / EXPIRED / ERROR]
    |                        ^            ^          ^         ^
    |                        |            |          |         |
    v                        |            |          |         |
[CHALLENGE_GENERATED] -------+------------+----------+---------+ (timeout -> EXPIRED, fault -> ERROR)
    |                                     |          |         |
    | mark_waiting()                      |          |         |
    v                                     |          |         |
[WAITING_FOR_RESPONSE] -------------------+----------+---------+ (timeout -> EXPIRED, fault -> ERROR)
    |
    | verify_response()
    v
[VERIFYING] ---> AUTHENTICATED | REJECTED | EXPIRED | ERROR
```

---

## 3. Valid vs. Invalid Transitions

| From | Allowed Target States | Forbidden Examples |
| --- | --- | --- |
| `IDLE` | `CHALLENGE_GENERATED`, `ERROR` | `WAITING_FOR_RESPONSE`, `VERIFYING`, `AUTHENTICATED` |
| `CHALLENGE_GENERATED` | `WAITING_FOR_RESPONSE`, `EXPIRED`, `ERROR` | `VERIFYING`, `AUTHENTICATED`, `IDLE` |
| `WAITING_FOR_RESPONSE` | `VERIFYING`, `EXPIRED`, `REJECTED`, `ERROR` | `AUTHENTICATED` (must pass through `VERIFYING`), `IDLE` |
| `VERIFYING` | `AUTHENTICATED`, `REJECTED`, `EXPIRED`, `ERROR` | `IDLE` (cannot cancel mid-verification), `CHALLENGE_GENERATED` |
| `AUTHENTICATED` | `IDLE`, `ERROR` | `VERIFYING`, `CHALLENGE_GENERATED`, `WAITING_FOR_RESPONSE` |
| `REJECTED` | `IDLE`, `ERROR` | `AUTHENTICATED`, `VERIFYING`, `CHALLENGE_GENERATED` |
| `EXPIRED` | `IDLE`, `ERROR` | `AUTHENTICATED`, `VERIFYING`, `CHALLENGE_GENERATED` |
| `ERROR` | `IDLE` (via `ts_auth_sm_reset` / `ts_auth_engine_reset` only) | Any operational state without explicit reset |

## 4. Timeout & Recovery Policy

- Calling `ts_auth_engine_check_timeout()` or `ts_auth_engine_verify_response()` when `now_ms > expires_at_ms` invalidates `active_challenge` (`active = 0`, `consumed = 1`) and transitions to `EXPIRED` with `TS_AUTH_ERR_CHALLENGE_EXPIRED`.
- If `now_ms < issued_at_ms` (clock rollback), the engine fails closed into `ERROR` with `TS_AUTH_ERR_INTERNAL`.
- Terminal states (`AUTHENTICATED`, `REJECTED`, `EXPIRED`, `ERROR`) require an explicit `ts_auth_engine_reset()` call to clear `active_challenge` and return to `IDLE` before starting a new session.
