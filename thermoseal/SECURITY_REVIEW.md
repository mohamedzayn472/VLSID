# ThermoSeal Defensive Security & TrustZone Review

**7 December handoff.** Historical resource observations cover selected development configurations. Mohamed owns target attribution and recovery. The authentication teammate supplies the storage and provisioning contract. Acceptance requires matched configurations, stack margin and a full-power-removal freshness record. [Status and dependencies](docs/MASTER_PROGRESS_TRACKER.md)

**Target:** `R7FA6E2BB3CFM` (Arm Cortex-M33 with TrustZone) on `BGK-RA6E2` (`QC-BEKITPOC2Z`)  
**Scope:** Defensive partition review, Non-secure Callable (NSC) boundary validation, cryptographic hygiene, and current evaluation status (`C1`, `B1–B3`, `E1–E4`).  
**Evidence as of 3 December.** The paired development build and selected board-only checkpoints are recorded in the [project review](docs/project_review_2026-12-03.md). The resource table tracks the integrated product and its remaining checks.

---

## 1. Proposed TrustZone Resource Attribution Matrix

| Resource | Owner | Peripheral / Artifact | Access Policy | Current Verification Status |
| --- | --- | --- | --- | --- |
| Analog excitation DAC | **Secure** | `DAC12` / `P014` (`DA0`, `PMOD2` pin 10) | Secure-only pin & peripheral attribution (SAU/IDAU + PmnPFS) | Planned for the product build. Peripheral attribution and bench evidence pending. |
| Analog sense ADC | **Secure** | `ADC12` (`AN000` / `P000`, `J6` pin 1) | Secure-only peripheral & interrupt attribution | Planned for the product build. Peripheral attribution and bench evidence pending. |
| Acquisition timer & DMA | **Secure** | `GPT` timer + `DTC` (if used) | Secure-only timer, event link, and DTC source/dest descriptors | Planned for the product build. Peripheral attribution and bench evidence pending. |
| Raw samples & fit workspace | **Secure** | `ts_window` stack buffer, `ts_gateway.last_frame` | Never mapped to NS; `ts_probe()` & `ts_gw_copy_frame()` zeroize after use | **Host C verified** (`capture.c`, `gateway.c`, `check_firmware.c`) |
| Device key `K` & TRNG | **Secure** | Per-device 32-byte key + hardware entropy | Never leaves Secure RAM/flash; never logged or exposed via NSC | Designed (portable `hmac_sha256.c` tested; target key provider pending) |
| Persistent boot counter `b` | **Secure** | 4 KB Data Flash monotonic state | Updated & durably committed before `ts_start()` sets `ready = 1`; fails closed on exhaustion | **Host C mocked & verified** (`check_firmware.c`); target boot-counter integration pending |
| Alarm output GPIO | **Secure** | `LED1` (`P104`, active-HIGH via `R12`, unshared) | Secure-only GPIO; defaults active (`1`) on init, error, or fault | **Host C verified** (`check_capture.c`, `check_firmware.c`); board GPIO pending |
| NSC gateway veneer | **NSC** | `ts_gw_run_probe`, `ts_gw_copy_frame`, `ts_gw_pending_length` | Validates `ns_out` & `ns_out_len` via `cmse_check_address_range` (`CMSE_NONSECURE \| CMSE_MPU_READWRITE`), length & overflow checks | **Host C verified** with `mock_ns_check`; development version gateway exercised on board. The product capture gateway needs target evidence |
| Host UART transport | **Non-secure** | `SCI0` (`P411` TXD0 / `P410` RXD0 -> J-Link OB VCOM) | Receives only sealed, HMAC-authenticated frames copied out by `ts_gw_copy_frame()` | Non-secure development build exists. Signed SCI0 capture pending |
| Debug access lock | **Deployment assumption** | SWD (`P108`/`P300`) & J-Link OB (`U3`) | Kept unlocked/recoverable in lab; production deployment assumes debug lock | Deployment assumption documented in `VLSID_Report.pdf` & `BOARD_HANDOFF.md` |

---

## 2. Benign API Conformance & Secret-Leakage Controls

Verified natively under `gcc -std=c11 -O2 -Wall -Wextra -Werror` via `host/check_capture.c` and `host/check_firmware.c`:

1. **Zero unauthenticated release:** If `ts_encode()` or `io.tag()` fails inside `ts_probe()`, `capture.c` scrubs `ts_window w`, scrubs `secure_frame`, raises `alarm(1)`, returns `0`, and does **not** increment `next_sequence`. `ts_gw_run_probe()` additionally scrubs `gw->last_frame` and leaves `last_len == 0`.
2. **CMSE pointer & overflow hardening (`gateway.c`):**
   - `range_valid()` checks `ptr != NULL`, `len > 0`, `len <= UINTPTR_MAX - (uintptr_t)ptr`, and `ns_check(ptr, len, write_access)`.
   - `ts_gw_copy_frame()` validates `ns_out_len` **before** zeroing `*ns_out_len`, then validates `ns_out` for the full `capacity`. Secure-arena pointers, NULL pointers, partial-overlap pointers, and `SIZE_MAX` wraparound return `TS_GW_ERR_BAD_PTR`.
   - Undersized `capacity < gw->last_len` returns `TS_GW_ERR_CAPACITY` while keeping the sealed frame intact for retry; valid copy scrubs `gw->last_frame` immediately after `memcpy` (consume-once).
3. **Log hygiene:** Neither `capture.c`, `gateway.c`, `hmac_sha256.c`, nor `window.c` prints or exposes key bytes, intermediate HMAC pads, raw ADC arrays, or unauthenticated fault flags outside the signed `TSW1` payload.
4. **Constant-time verification & RFC 4231 compliance:** `ts_hmac_sha256()` passes all 7 RFC 4231 cases (including keys `> 64` bytes), scrubs `k_block`, `k_pad`, `inner_digest`, and SHA-256 context, and `ts_ct_equal()` performs constant-time comparison.

---

## 3. Claim & Evaluation Boundary (`C1–C3`, `B1–B3`, `E1–E4`)

| ID | Description | Current Evidence Basis | Remaining Gap |
| --- | --- | --- | --- |
| **C1** | TrustZone-owned analog path & isolation | Host gateway checks and selected archived board observations (F04/F07/F08) | Full product resource conformance and matched B1 comparison |
| **C2** | Shared thermal signature for identity & drift | Portable C `ts_analyze()` + synthetic 8-unit/CUSUM runs (`controls-v1`) | Real NTC pilot & held-out physical sessions on `BGK-RA6E2` |
| **C3** | Repeatability, FAR/FRR, lot coverage | Synthetic pipeline check only (`controls-v1`; `identity.py` tests) | Physical NTC part/lot inventory, reseating, two-temperature study |
| **B1** | No-TrustZone vs ThermoSeal isolation | Flat and paired development ELFs exist. Matched B1/C1 comparison pending | Paired target builds & benign conformance test on board |
| **B2** | HMAC-only vs physical challenge | Host `verifier.py` + `preflight.py` reject tampering/replay/fixed-resistor `poor_fit` | Physical fixed-resistor (**E1**) & replay (**E2**) trial series |
| **B3** | Fixed threshold vs CUSUM | Synthetic `+10 Ω/step` comparison in `controls-v1` (window 14 vs 16/20) | Real physical stepped-resistor drift & switched-dropout traces |
| **E1–E4** | Physical controls & reactive latency | `E1` synthetic control only (`fixed_resistor.bin`); `E2–E4` pending | Physical `500`-attempt controls (`E1`, `E2`) and authorized `E3`/`E4` data |
