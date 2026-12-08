# Security Assumptions & Verification Scope

1. **Key Provisioning & Storage:**
   - Each production sensor/board is provisioned with a unique, high-entropy 32-byte secret key stored in Secure-only flash/OTP (`SSD` / Data Flash), in a dedicated erase block separate from the dual-slot freshness/epoch region.
   - `PUBLIC_FIXTURE_KEY` (`0x00..0x1f`) is strictly forbidden in production (`allow_synthetic = 0`) and enforced by `ts_km_get_sensor_key()` and `ts_km_provision_key()`.
   - PC `mock_key_provider.c` stores keys in host process RAM solely for unit testing and provides **no** hardware isolation.
2. **Debug Access Lock:**
   - SWD (`P108`/`P300`) and J-Link OB (`U3`) remain unlocked for lab bring-up; production deployment assumes debug access lock / DLM state protection on `R7FA6E2BB3CFM`.
3. **Monotonic Clock & Persistent Storage:**
   - `ts_timer_if_t.now_ms()` must be backed by a Secure-owned monotonic hardware timer that cannot be reset or rolled back by Non-secure code.
   - `ts_storage_if_t` must persist `ts_freshness_record_t` and `controller_epoch` atomically across power cycles using dual `256`-byte flash slots (`512` bytes total) with explicit `148`-byte little-endian serialization and trailing commit marker (`freshness_flash.c`).
4. **Single-Threaded / Serialized Access:**
   - `ts_auth_engine_t`, `ts_flash_store_t`, and `ts_gateway` assume serialized access per instance. Concurrent ISRs or NS threads must synchronize externally before invoking engine/gateway APIs.
5. **Host Mocks vs. Physical Hardware:**
   - All results reported on Windows (`GCC 11.2.0`) verify C11 portability, protocol logic, RFC 4231 HMAC-SHA-256, state machine guards, slot overlap checks, epoch persistence, and simulated power-cut recovery.
   - On-chip SAU/IDAU isolation (`C1`), `R_TRNG`, physical `r_flash_hp` Data Flash atomicity (`PENDING HARDWARE CONFIRMATION`), and physical NTC thermal identity (`C2`/`C3`/`E1–E3`) remain to be validated on `BGK-RA6E2` hardware.
