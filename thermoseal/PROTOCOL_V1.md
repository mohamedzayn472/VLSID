# ThermoSeal Wire Protocol & Analysis Specification (v1)

**Version:** `TSW1` (Wire Format v1)  
**Scope:** Canonical binary frame layout, signal-processing model, scaling/bounds, authentication & freshness contract, and synthetic reference trace. All physical bead thresholds remain pending hardware characterization on `BGK-RA6E2`.

---

## 1. Frame Layout (`72 + 4 * count` bytes)

All multi-byte integers are unsigned little-endian (`<`), with zero struct padding on the wire.

| Offset | Size | Field | C struct / decoder field | Range / Scaling / Notes |
| --- | --- | --- | --- | --- |
| `0..3` | 4 | Magic | `TSW1` | Fixed ASCII `"TSW1"` (`0x54 0x53 0x57 0x31`) |
| `4` | 1 | Version | `version` | Must be `1` |
| `5` | 1 | Flags | `flags` | Bitfield (bits `0..6`); bit `7` (`0x80`) reserved and must be `0` |
| `6..7` | 2 | Sample count | `count` | `1..128` on wire (`TS_MAX_SAMPLES = 128`); `ts_analyze()` requires `>= 4` |
| `8..11` | 4 | Device ID | `device` | Application-assigned 32-bit unit identifier |
| `12..15` | 4 | Boot counter | `boot` | Monotonic persistent boot counter (committed durably before frame emission) |
| `16..19` | 4 | Sequence | `sequence` | Per-boot monotonic window index (`0..UINT32_MAX-1`) |
| `20..23` | 4 | Challenge ID | `challenge` | Per-window challenge seed/identifier |
| `24..27` | 4 | Sample interval | `interval_us` | Microseconds per sample (`> 0`) |
| `28..31` | 4 | Baseline resistance | `baseline_mohm` | Milliohms (`mΩ`); divide by `1000.0` for `Ω`. `0` if poor fit / dropout |
| `32..35` | 4 | Self-heating gain | `gain_mohm_per_mw` | Milliohms per milliwatt (`mΩ/mW`, positive drop magnitude); divide by `1000.0` for `Ω/mW` |
| `36..39` | 4 | Thermal time constant | `tau_ms` | Milliseconds (`ms`); divide by `1000.0` for `s` |
| `40 .. 40+4*count-1` | `4*count` | Sample pairs | `samples[i].drive`, `samples[i].adc` | Two `uint16_t` per step, each strictly `0..4095` (12-bit DAC drive & ADC code) |
| `40+4*count .. 71+4*count` | 32 | Authentication tag | trailing HMAC | `HMAC-SHA-256(key, payload[0 .. 40+4*count-1])` |

### Flag Bits (Byte `5`)

| Bit | Mask | C constant | Python label | Meaning |
| --- | --- | --- | --- | --- |
| 0 | `0x01` | `TS_PROBE` | `probe` | Active excitation probe slot |
| 1 | `0x02` | `TS_POOR_FIT` | `poor_fit` | Fit RMS exceeded limit, excursion below floor, invalid config, or dropout |
| 2 | `0x04` | `TS_DRIFT` | `drift` | Two-sided CUSUM on `baseline` residual reached `alarm_limit` |
| 3 | `0x08` | `TS_DROPOUT` | `dropout` | A representable sample had `adc == 0` or `adc >= drive`. An out-of-range code fails encoding and the capture emits no frame. |
| 4 | `0x10` | `TS_ID_MISMATCH` | `identity_mismatch` | Standardized Mahalanobis-diagonal distance² `> distance_limit²` |
| 5 | `0x20` | `TS_UNENROLLED` | `unenrolled` | Enrollment verdict unavailable (no valid enrollment or fit failed) |
| 6 | `0x40` | `TS_SYNTHETIC` | `synthetic` | Synthetic fixture origin (must be `0` for real board captures) |
| 7 | `0x80` | — | — | Reserved; `ts_encode()` and `verifier.py` reject frames with bit 7 set |

---

## 2. Signal-Processing Core & Bounds (`firmware/window.c`)

1. **Ratiometric conversion:** Assumes a single calibrated reference `reference_v` for both drive DAC and ADC, with the NTC thermistor on the lower leg (`GND` side) below series resistor `resistor_ohm`:
   - `R[i] = resistor_ohm * adc[i] / (drive[i] - adc[i])`
   - `V_node[i] = adc[i] * reference_v / 4095.0`
   - `P_mw[i] = 1000.0 * V_node[i]^2 / R[i]`
   - On `BGK-RA6E2`, actual DAC headroom/output impedance and divider calibration must be validated in bench Check 2 before freezing physical fit parameters.
2. **First-order thermal model:** Assumes ambient equilibrium (`heat = 0`) at `i = 0`. For each of 33 log-spaced candidate time constants `tau_k = dt * 2^(k/4 - 1)` (`k = 0..32`, spanning `0.5 * dt` to `128 * dt`), filters bead power with `alpha = -expm1(-dt / tau_k)`, updates `x` after recording sample `i`, and fits `R = baseline - gain * x` via online covariance (`gain = -xy / xx > 0`).
3. **Quality & integer bounds:**
   - Rejects fit (`TS_POOR_FIT | TS_UNENROLLED`, features set to `0`) if `rms > rms_limit_ohm`, `excursion < min_excursion_ohm`, any fitted parameter is non-positive/non-finite, or `max(best_base, best_gain, best_tau) > 4294967.0` (prevents `uint32_t` overflow in `scaled(v) = (uint32_t)(v * 1000.0 + 0.5)`).
   - Edge note: positive values `< 0.0005` (`0.5 mΩ`, `0.5 mΩ/mW`, or `0.5 ms`) would round to `0` in `scaled()`, though valid thermistor/probe parameters sit orders of magnitude above `0.0005`.
4. **Identity-gated CUSUM (`assess`):**
   - Computes `z[i] = (feature[i] - center[i]) / spread[i]` for `[baseline, gain, tau]`.
   - Clears `TS_UNENROLLED` once enrollment parameters validate.
   - If `sum(z[i]^2) > distance_limit^2`, sets `TS_ID_MISMATCH` and **returns immediately** without mutating `health->positive` or `health->negative`. This prevents a swapped/impostor window from poisoning the enrolled sensor's CUSUM state while preserving genuine prior drift.
   - Note on `evidence/synthetic/reference-v1/`: That frozen archive was generated prior to the identity-gating update in `window.c`, so its `different_unit.bin` has flags `0x55` (`probe|drift|identity_mismatch|synthetic`, SHA-256 `7c39214d6804dd2030258d5bb55f04d0f28685e632d6c06280b0e068048554d3`). Current `window.c` (verified in `evidence/synthetic/preflight-20261130/`) produces `0x51` (`probe|identity_mismatch|synthetic`, SHA-256 `b6bccffdd0ffca7590e38b72a0f576aea3dbe75e46f6d17819f6e04bb9a9e1c5`), while `normal.bin` and the other 7 fixtures + `samples.csv` are bit-identical.

---

## 3. Canonical Reference Trace (`normal.bin`, Seed 8200)

- **Origin:** `synthetic` (`TS_SYNTHETIC = 0x40`), `device = 1`, `boot = 1`, `sequence = 1`, `challenge = 1`, `interval_us = 500000`, `count = 96`, total frame length `456` bytes (`40` header + `384` samples + `32` HMAC).
- **Sample `[0]`:** `drive = 1200`, `adc = 600` (`R ≈ 10000 Ω`); **Sample `[8]`:** `drive = 3500`, `adc = 1749` (self-heating onset).
- **Portable C `ts_analyze()` output:** `baseline_mohm = 10000291` (`10000.291 Ω`), `gain_mohm_per_mw = 401487` (`401.487 Ω/mW`), `tau_ms = 4000` (`4.000 s`), `flags = 0x41` (`probe | synthetic`).
- **Header bytes (`0..39`):**
  `54 53 57 31 01 41 60 00  01 00 00 00 01 00 00 00  01 00 00 00 01 00 00 00  20 a1 07 00 a3 97 98 00  4f 20 06 00 a0 0f 00 00`
- **Public fixture key:** `0x00, 0x01, ..., 0x1f` (disposable test key only; rejected by `verifier.py` unless `--synthetic` is passed).
- **Signed frame SHA-256:** `ecf8958bcc905625a316afd60e14a9b2acafb81f7855f23f1b2de566ae93dbea` (verified identically in both Python `preflight.py` and C `check_firmware.c` via `ts_sha256` + `ts_hmac_sha256`).

---

## 4. Freshness & Verifier Contract (`host/verifier.py`)

1. Rejects wrong key length (`!= 32`), or `PUBLIC_FIXTURE_KEY` when `synthetic=False`.
2. Checks total length (`76..584` bytes), verifies trailing 32-byte HMAC-SHA-256 via constant-time `hmac.compare_digest` **before** parsing or touching the database.
3. Validates `magic == b"TSW1"`, `version == 1`, reserved flag bit `7 == 0`, `1 <= n <= 128`, `dt > 0`, `unit == device`, `bool(flags & 64) == synthetic`, exact payload length `40 + 4*n`, and all sample codes `<= 4095`.
4. Opens an immediate SQLite transaction (`BEGIN IMMEDIATE`), compares `(boot, seq)` lexicographically against stored `(boot, seq)` for `(device, synthetic)`, rejects `(boot, seq) <= previous` (`stale boot or sequence`) without modifying the DB, and commits `(boot, seq)` only on acceptance.
