# H021 Transition Profiles Rev 2.1 — Guide

## 1. Scope of Rev 2.1 (Transition-Profile-Only Update)

Rev 2.1 updates only the transition profiles; all H021 Rev 1 / Rev 2 firmware binaries, keys, receiver, and frozen packages remain untouched.

1. **Secure Busy Flag Address Fix (All 3 Profiles):**
   - Replaced `self.raw.read(0x20001688, 1) == b"\x00"` (which read byte 0 of `g_h021_boot_id`) with `self._u32(0x20001698) == 0` in both `_h020_is_quiescent_sample()` and `verify_idle()` across:
     - `profile_1_h021_rev1_to_h021_rev2/jlink_adapter.py`
     - `profile_2_h021_rev2_to_h020/jlink_adapter.py`
     - `profile_3_interrupted_rev1_to_rev2_recovery/jlink_adapter.py`

2. **Profile 1 Recovery Classification (`profile_1_h021_rev1_to_h021_rev2/v33_live_wrapper.py`):**
   - Updated `classify_flash_state()` with `is_valid_partial_sector()` to classify:
     - `PROTECTED_OR_OPTION_MISMATCH`
     - `H021_REV1_INTACT`
     - `H021_REV2_COMPLETE`
     - `MIXED_PHASE0_REV2_SECURE_REV1_NS`
     - `MIXED_PHASE0_REV2_SECURE_NS_PARTIAL`
     - `INTERRUPTED_PHASE0_SECURE_PARTIAL`
     - `UNEXPECTED_IMAGE_STATE`

3. **Dedicated Interrupted Rev 1 -> Rev 2 Recovery (`profile_3_interrupted_rev1_to_rev2_recovery`):**
   - Restores verified **H021 Rev 1** (`b076ab77f3d0c9b3e48820cbc32e3791d82222f4b941f6b8f82c03922c8a91f1`) from any permitted interrupted state (`MIXED_PHASE0_REV2_SECURE_REV1_NS`, `MIXED_PHASE0_REV2_SECURE_NS_PARTIAL`, `INTERRUPTED_PHASE0_SECURE_PARTIAL`).
   - Validates `--failed-attempt-dir` (`attempt.lock`, `launch.lock`, `retained_before.bin`, `SHA256SUMS`, `install.log` containing `H021_REV2` and excluding `INSTALL_H021_REV1_TO_REV2_2PHASE_READBACK_PASS_STARTUP_NOT_AUTHORIZED`).
   - Confirmation token: `H021-INTERRUPTED-REV1-TO-REV2-RECOVERY`.
   - Uses `EXPECTED_RESET_PC = 0x2FE4` (`H021 Rev 2` Secure reset vector) when Phase 0 completed before interruption, and skips `reset_and_halt()` for `INTERRUPTED_PHASE0_SECURE_PARTIAL`.

4. **Protected Tail & Expected Board-Specific 256 KiB Rev 2 Hash:**
   - Protected flash tail (`0xA000–0x3FFFF`) is preserved unchanged via `H017_40K_MIDSTATE` / `ORIGINAL_HASH` pinning.
   - Board-specific expected **H021 Rev 2** full 256 KiB SHA-256:
     `0303531076d33045e976b770fb58b7fa9d1059c94c056629c4148a002cca2d34`

---

## 2. Confirmation Tokens

| Profile | Directory | Confirmation Token |
|---|---|---|
| Profile 1 (`Rev 1 -> Rev 2`) | `profile_1_h021_rev1_to_h021_rev2` | `H021-REV1-TO-H021-REV2` |
| Profile 2 (`Rev 2 -> H020`) | `profile_2_h021_rev2_to_h020` | `H021-REV2-TO-H020-STANDALONE` |
| Profile 3 (`Interrupted Rev 1 -> Rev 2`) | `profile_3_interrupted_rev1_to_rev2_recovery` | `H021-INTERRUPTED-REV1-TO-REV2-RECOVERY` |

---

## 3. Ubuntu Verification & Execution Commands

### 3.1 Run Offline Regression Tests

```bash
python3 -B -m unittest discover -v -s tests
```

### 3.2 Profile 1: Dry Run & Install (`H021 Rev 1 -> H021 Rev 2`)

```bash
python3 profile_1_h021_rev1_to_h021_rev2/v33_live_wrapper.py \
  --mode dry-run \
  --elf-zip <H021_REV2_PRIVATE_ZIP> \
  --start-elf-zip <H021_REV1_PRIVATE_ZIP> \
  --baseline-bin <BOARD_H021_REV1_256K.bin> \
  --provider-py <H017-ADC.py> \
  --historical-sha256 <H017_ADC_SHA256> \
  --expected-retained-sha256 <CURRENT_RETAINED_SHA256> \
  --attempt-dir /tmp/h021_rev2_dryrun
```

```bash
python3 profile_1_h021_rev1_to_h021_rev2/v33_live_wrapper.py \
  --mode install \
  --confirm-flash H021-REV1-TO-H021-REV2 \
  --elf-zip <H021_REV2_PRIVATE_ZIP> \
  --start-elf-zip <H021_REV1_PRIVATE_ZIP> \
  --baseline-bin <BOARD_H021_REV1_256K.bin> \
  --provider-py <H017-ADC.py> \
  --historical-sha256 <H017_ADC_SHA256> \
  --expected-retained-sha256 <CURRENT_RETAINED_SHA256> \
  --attempt-dir /tmp/h021_rev2_install
```

### 3.3 Profile 1: Read-Only Recovery Inspection

```bash
python3 profile_1_h021_rev1_to_h021_rev2/v33_live_wrapper.py \
  --mode inspect-recovery \
  --elf-zip <H021_REV2_PRIVATE_ZIP> \
  --start-elf-zip <H021_REV1_PRIVATE_ZIP> \
  --baseline-bin <BOARD_H021_REV1_256K.bin> \
  --provider-py <H017-ADC.py> \
  --historical-sha256 <H017_ADC_SHA256> \
  --output-dir /tmp/h021_rev2_inspect
```

### 3.4 Profile 3: Interrupted Rev 1 -> Rev 2 Recovery (Restoring H021 Rev 1)

```bash
python3 profile_3_interrupted_rev1_to_rev2_recovery/v33_live_wrapper.py \
  --mode install \
  --confirm-flash H021-INTERRUPTED-REV1-TO-REV2-RECOVERY \
  --elf-zip <H021_REV1_PRIVATE_ZIP> \
  --start-elf-zip <H021_REV2_PRIVATE_ZIP> \
  --baseline-bin <BOARD_H021_REV1_256K.bin> \
  --provider-py <H017-ADC.py> \
  --historical-sha256 <H017_ADC_SHA256> \
  --expected-retained-sha256 <CURRENT_RETAINED_SHA256> \
  --failed-attempt-dir /tmp/h021_rev2_install \
  --attempt-dir /tmp/h021_rev1_recovery
```
