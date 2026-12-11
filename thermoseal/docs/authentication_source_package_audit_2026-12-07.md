# Issue #8 Source Package Audit and Reproduction Record

**Review date:** 2026-12-07  
**Source archive:** `ThermoSeal-Authentication-Host-Handoff.zip`  
**Separate patch/evidence archive:** `ThermoSeal-Issue-8-Handoff.zip`  
**Status:** Host prototype recovered and rerun; source publication and target integration still need review.

## Archive identity and contents

| Package | SHA-256 |
|---|---|
| `ThermoSeal-Authentication-Host-Handoff.zip` | `73aba8890c720631f01966f484440b13f4bb9535ac2bea425218276b85fb82ea` |
| `ThermoSeal-Issue-8-Handoff.zip` | `0704f8b18ab07552d7f3481bed0e22aa56cf6aa3232fd0912aa4d30a7e51b5ac` |

The host prototype archive contains the C authentication engine, headers/API, mock crypto/platform/key/storage/Flash backends, 11 C test programs, a Python C-to-verifier handoff test, Makefile, PowerShell runner, reference Python TSW1 verifier and integration notes.

The separate Issue #8 archive contains the patch, synthetic evidence, manifest/checksum list, Flash allocation proposal, Role F handoff notes, audit script and archived test/preflight/prototype logs. The archive marks its fixtures and rehearsal data as synthetic.

## Recovered API / protocol boundary

The prototype public entry points in `thermoseal_security/include/auth_engine.h` are:
- `ts_auth_engine_request_challenge()`
- `ts_auth_engine_verify_response()`

The documented feature order is baseline resistance (Ω), self-heating gain (Ω/mW), then thermal time constant (s). TSW1 v1 is unchanged. Challenge binding, HMAC verification, freshness, enrollment and physical identity should remain distinct verdicts.

The source handoff notes identify the local tested branch as `feature/auth-handoff-final`, tested commit `56c8f9865e9d33c0bfa2bef07a7b8dfb281b5d31`, and base `a1e56b689cf81e5c99c88e8785b7740fb573fe47`. The tested commit is not present/resolvable in the shared GitHub history at this time; the archive is a recovered source snapshot, not proof of that commit's Git ancestry.

## Fresh host rerun in this review

Environment used for this rerun:
- GCC `14.2.0`
- Python `3.13.5`
- Linux host
- Strict C flags from the included Makefile: `-std=c11 -O2 -Wall -Wextra -Werror -Wpedantic -Wshadow -Wconversion` (firmware sources use the Makefile's base strict flags)

From the extracted `ThermoSeal-Authentication-Host-Handoff` directory:

```sh
mkdir -p build
make clean test
python3 -B tests/test_challenge_handoff_e2e.py
```

**Observed result in this review:** exit 0. All 11 C test programs passed, including HMAC/authentication, replay, payload integrity, challenge expiry, key management, state machine, challenge handoff, Flash freshness, fixture validation, Flash overlap and epoch persistence. The Flash test reported 41 simulated power-cut points. The separate C Secure capture → canonical Python TSW1 verifier challenge handoff passed.

The original Issue #8 archive's `verification.log`, `prototype.log`, `preflight.log` and `audit.log` are preserved evidence from its earlier run; they are not overwritten or represented as freshly generated here. Its archived report records 15 patch/rehearsal tests, preflight PASS, 768 synthetic capture rows with 760 correct adjacent intervals, manifest/source digest checks and byte-identical evidence copies.

## Target boundary and Flash review

The Flash allocation in `delivery/FLASH.md` is a proposal, not an approved target map. It assumes the whole `[0x08000000, 0x08001000)` region can be Secure Data Flash and explicitly warns that a previously noted 1 KiB Secure partition would invalidate the proposal. The proposal budgets provisioning, a 51 × 64-byte fault ring (down from 62 slots), sensor boot journal A/B, scratch and controller freshness slots A/B. It also flags a destructive test marker that aliases the proposed provisioning start and requires adaptation/retirement before use on provisioned boards.

**No target Flash addresses/erase blocks are approved by this record.** F/Mohamed must confirm partition/FSP/linker/IDAU boundaries, preserve the existing Data Flash test pattern, reserved block and synthetic committed fault-log record, inventory all writers, approve the final layout/migration and key provisioning. No board programming or physical power-cut test was performed here.

First physical enrollment and replay rejection after complete power removal remain pending. Recovery-token authorization remains Role F scope.
