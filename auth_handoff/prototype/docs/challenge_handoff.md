# Challenge Handoff & TSW1 Verification Architecture

## 1. Problem Resolved

Previously, `ts_probe()` in `capture.c` generated its own independent challenge via `state->io.random_challenge(&w.challenge)`. That broke controller-issued challenge-response binding because the controller's challenge `C` never reached `acquire()` or the `TSW1` header field `challenge` (offset `20..23`).

---

## 2. Corrected Handoff Flow

```text
Authentication Engine (ts_auth_engine_request_challenge)
       |
       | Issues random non-zero challenge C (bound to device_id & expires_at_ms)
       v
Secure Gateway / Capture (ts_gw_run_probe_challenge / ts_probe_challenge)
       |
       | Validates C != 0; NEVER calls io.random_challenge()
       v
Secure Acquisition & Crypto (acquire(C) -> ts_analyze -> ts_encode -> HMAC-SHA-256)
       |
       | Returns sealed TSW1 frame (72 + 4 * count bytes) via ts_gw_copy_frame()
       v
Canonical Verifier (ts_auth_engine_verify_response / TSW1Verifier -> verifier.verify)
       |
       | Verifies HMAC tag first, then checks header.challenge == C, freshness & quality
       v
Accept (TS_AUTH_OK / AUTHENTICATED) or Reject (INVALID_CHALLENGE / EXPIRED / REPLAYED)
```

---

## 3. API Updates (`thermoseal_security/firmware/`)

- **[capture.h](file:///d:/vlsid_project/thermoseal_security/firmware/capture.h) / [capture.c](file:///d:/vlsid_project/thermoseal_security/firmware/capture.c):**
  - Added `ts_probe_challenge(state, challenge, interval_us, count, config, enrollment, secure_frame, capacity)`.
  - Rejects `challenge == 0` with `alarm(1)` and returns `0` (never falls back to `io.random_challenge`).
  - `ts_start()` no longer requires `io->random_challenge` when operating strictly in challenge-bound mode; legacy `ts_probe()` remains preserved for backward compatibility with `check_capture.c` / `check_firmware.c`.
- **[gateway.h](file:///d:/vlsid_project/thermoseal_security/firmware/gateway.h) / [gateway.c](file:///d:/vlsid_project/thermoseal_security/firmware/gateway.c):**
  - Added `ts_gw_run_probe_challenge(gw, challenge, interval_us, count)` sharing the same busy guard, zeroization, and error handling as `ts_gw_run_probe()`.
- **Canonical Verifier Reuse:**
  - `TSW1` wire format (`40`-byte LE header, `4 * count` samples, `32`-byte HMAC-SHA-256) is unchanged.
  - [test_challenge_handoff_e2e.py](file:///d:/vlsid_project/tests/test_challenge_handoff_e2e.py) verifies the exact `TSW1` frame emitted by C `ts_gw_run_probe_challenge` through the unmodified canonical Python verifier (`reference/VLSID/verification/verifier.py::TSW1Verifier` wrapping `thermoseal/host/verifier.py::verify()`).
