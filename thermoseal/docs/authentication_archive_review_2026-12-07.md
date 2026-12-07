# ThermoSeal Authentication Source Archive Review — 2026-12-07

## Newly received original handoff archives

- `ThermoSeal-Authentication-Host-Handoff.zip`: standalone C authentication engine prototype, HAL/mock backends, Makefile, eleven C test programs, Python C-to-canonical-verifier end-to-end test, API and integration docs.
- `ThermoSeal-Issue-8-Handoff.zip`: separate Issue #8 patch, handoff notes, synthetic CSV/profile/frame artifacts, manifest and archived logs.

The archive README identifies the original local branch as `feature/auth-handoff-final`, tested commit as `56c8f9865e9d33c0bfa2bef07a7b8dfb281b5d31`, and base as `a1e56b689cf81e5c99c88e8785b7740fb573fe47`. The tested commit is not resolvable in the shared GitHub repo, so this review does not claim that original commit has been published or recreated byte-for-byte.

## Prototype API captured from `thermoseal_security/include/auth_engine.h`

- `ts_auth_engine_request_challenge()`
- `ts_auth_engine_verify_response()`

Other documented entry points include engine init/deinit/reset, state/last-error getters, challenge mark-waiting/timeout, and sensor-side response construction. The archive's API notes say response verification checks expiration, frame length, HMAC-SHA-256, duplicate frame hash, TSW1 header/sample structure, sensor ID, challenge, freshness and quality flags, and commits freshness state before returning success. Treat these as prototype API claims until integration with the canonical verifier and target platform is reviewed.

## Clean host build and tests rerun from the supplied archive

Environment used for this rerun:
- GCC 14.2.0
- GNU Make
- Python 3.13.5
- CMake 3.31.6 available; not needed for the Makefile test command

Commands:
```sh
make clean test
python3 tests/test_challenge_handoff_e2e.py
```

Observed results in this review:
- `make clean test`: exit 0; all 11 C suites passed.
- Freshness Flash test reports 152-byte in-memory record, 148-byte serialization, 256-byte slot, and 41 simulated power-cut points.
- C-to-Python challenge handoff: PASS; C Secure capture to canonical Python TSW1Verifier.
- Python challenge test command: exit 0, PASS. The Python startup emitted a non-fatal spreadsheet-runtime warmup warning in this environment; the test itself completed successfully.

Archived Issue #8 patch logs additionally report 15 handoff/verification tests PASS, preflight 4 tests PASS, native C build and synthetic fault detector/policy checks PASS, 665 synthetic rows, and audit checks. These are archived logs; they are not all rerun by the two commands above.

## Flash layout and hardware evidence boundary

The supplied `delivery/FLASH.md` is explicitly a proposal awaiting Mohamed/F approval. It describes a 4 KiB assumed range and proposed 128-byte provisioning area, 51 × 64-byte fault-log ring, two 64-byte sensor boot-journal regions, 64-byte scratch, and two 256-byte controller freshness slots. It warns that a possible 1 KiB Secure partition would invalidate the proposed map, that live logger/FSP writers are not fully present in the archive, and that 11 fault-log records would be displaced. Do not treat this as an approved target allocation or perform Flash writes from this document.

Still pending:
- Mohamed/F approval of exact Flash boundary, writer inventory, provisioning, logger migration and target layout.
- Shathish/V confirmation of canonical verifier mapping, enrollment schema, clean-window CSV, feature order, units and profile-loading procedure.
- Target FSP/board integration, physical first enrollment, and replay rejection after complete power removal.
- Recovery-token authorization remains Role F scope.

## Publication status

This document records source archive provenance and reproducible host checks. It does not claim the original tested Git commit SHA has been resolved in GitHub, nor does it substitute for a focused source PR that publishes the C prototype and Issue #8 patch with the original commit/log provenance.
