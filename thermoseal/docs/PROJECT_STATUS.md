# ThermoSeal: project checkpoint and resume guide

**Status captured:** 9 December 2026, after Role F F08.10H.2 Gate 5. **Next board gate: Gate 6 (event 3 recovery closeout), pending separate owner approval.** This page tracks the latest evidenced state, not a live connection to the board. The target workspace and raw validation archive are separate from this repository.

## Where to resume

| Track | Last evidenced result | Next action / owner |
| --- | --- | --- |
| Role F: target firmware | **H.2 Gates 1–5 PASS** on BGK-RA6E2 with `deploy-1536`. Secure and Non-Secure execution verified at the end of Gate 5. | F: verify the archived baseline against current state under the approved procedure, then run Gate 6 only after owner approval. Do not replay Gates 1–5 if the checkpoint still holds. [Firmware issue #2](https://github.com/mohamedzayn472/VLSID/issues/2) |
| Role F: workspace and reproduction | Item 6 reproducible in isolation; H.2 deployment and validation builds reproducible in isolation. Live e² studio integration is **pending**, not delivered by this documentation change. | F: reconcile patches and build settings in an isolated copy first. Review backup/restore and versioned build inputs before any live application. |
| Role H: analog fixture | Kit routing, component register and bench worksheet exist. Latest Role F chat did not verify current component receipt or fixture bring-up. | H: confirm receipt/lots and document loopback and fixed-resistor controls before labeled NTC runs. [#3](https://github.com/mohamedzayn472/VLSID/issues/3) |
| Role V: PC verification and study | Repeatable frozen TSW1 preflights and five receiver/verifier/pilot tests passed on host/synthetic data. | V + F: capture a real signed SCI0 window, demonstrate fresh/duplicate verdicts, enroll from accepted windows, then score separate held-out windows. [#4](https://github.com/mohamedzayn472/VLSID/issues/4) |
| Measurement authentication | Exact tested source and host logs are published for review in [PR #15](https://github.com/mohamedzayn472/VLSID/pull/15), including the recovered commit. The 41 interruptions are simulated. [PR #14](https://github.com/mohamedzayn472/VLSID/pull/14) is the documentation companion. | V checks the verifier/enrollment contract; F reviews storage and target integration. Physical enrollment and power-off replay are not established. [#8](https://github.com/mohamedzayn472/VLSID/issues/8) |
| Detector and alarm | Alarm-clear policy has host evidence (665 synthetic observations). This does not establish real LED1 behavior. | F + detector teammate: reconcile the exact detector revision and verify calibrated detection, single LED1 ownership, and clear behavior on the physical setup. [#9](https://github.com/mohamedzayn472/VLSID/issues/9) |
| Role D: evidence and submission | Report outline, run/claims registers and video plan exist; newer board-only results are summarized below. | D: tie each claim to a build, run and evidence class; confirm the current submission instructions/timezone via the team’s official channel. Keep sensor and recovery claims separate. [#5](https://github.com/mohamedzayn472/VLSID/issues/5) |

## Role F checkpoint ledger

| Checkpoint | Evidence class | Verified scope |
| --- | --- | --- |
| Early board work through 7C.3 | Target | TrustZone gateway and selected SRAM protection, reset classification, retained lifecycle and Data Flash preservation; metadata binds to the retained fault record on warm reset and the missing-policy case is denied. |
| 7D freshness / 7E consumption / 7F event 1 | Host + target, separately | 7D host journal/layout mocks passed; 58-slot boundary passed on board. The isolated 7F event-1 trace demonstrated reservation, true warm association, rejection of missing/wrong/tampered grants, one authorized callback after durable consumption, and duplicate denial. That ended at generation 3, event 1 CONSUMED. |
| Item 6 reproducibility | Isolated ARM build | e² studio objects required the accepted ordered relink to match all 32,768 Secure bytes of the 7F board readback. Default IDE order differed at 4,804 bytes. Non-Secure relink matched 2,236 Flash load bytes; 18/18 map assertions, 304 B Secure Flash headroom. |
| 10F automatic persistent logging | Host + isolated ARM + target | Device appended v2 Slot 1 once for event 2, returned ALREADY_PRESENT on qualifying warm startup, then durably consumed event 2 at generation 5. Replay denied, one test callback, no new slot after consumption. Earlier image had 32 B Flash margin; the 1,024 B stack used 692 B on the duplicate path. |
| 10G persistent-storage robustness | Host simulation + static analysis | 8 test groups, 327,859 assertions, zero failures. Covers interruption, torn/ambiguous state, stale/duplicate, full log, I/O errors, and no out-of-range mutation in the simulator. No physical brownout result. |
| 10H audit and H.1 | Audit + isolated build | Audit identified Flash and stack margin, reproducible build, and prototype provisioning restrictions. H.1 reduced crypto stack pressure and split deployment from validation diagnostics. H.2 supersedes H.1 behavior and resource numbers. |
| 10H.2 correctness/resource remediation | Host + isolated ARM build | Deployment diagnostics explicitly NOT_RUN; required runtime protections and logger scan remain active. DIAG=0: 12/12; DIAG=1: 13/13; crypto known-answer tests: 20 assertions. Two isolated `deploy-1536` builds matched; pre-veneer end 0x35EC, 2,580 B Flash margin, 1,536 B Secure stack and 656 B free SRAM before retained metadata. This is build evidence, not a measured worst-case stack bound. |
| H.2 Gate 1 | Target PASS | Accepted 10F starting image and persistent baseline verified before loading. |
| H.2 Gate 2 | Target PASS | Secure-only deployment image programmed and verified; Non-Secure, persistent data and options preserved. |
| H.2 Gate 3 | Target PASS | Baseline boot, 18/18 pre/post comparisons and 4/4 physical blank checks; ambiguous reset blocked retained-state processing; no append. |
| H.2 Gate 4 | Target PASS | Genuine cold boot, Trigger 7 isolation, valid retained capture and metadata binding for event 3. Warm startup returned APPENDED and wrote exactly one v2 Slot 2; protected prior records preserved. |
| H.2 Gate 5 | Target PASS | Qualifying warm duplicate returned ALREADY_PRESENT; ten archived Flash/option regions match Gate 4 byte-for-byte and no FSP Write/Erase breakpoint hits were observed. Duplicate-path stack watermark: 692/1,536 B (45.05%), 844 B margin; seal intact. Two earlier attempts stopped at precheck assertion bugs before reset, painting or Flash changes; the completed run and both aborted logs are retained. |
| H.2 Gate 6 | **Pending** | Authorized event-3 recovery, durable consumption/replay check, post-consume warm boot and final evidence evaluation. No overall H.2 target closeout PASS yet. |

## Last observed board state

- Target image: `deploy-1536` (DIAG=0), 32,768-byte Secure code image, SHA-256 `1C190919CD994BA56C7BB5A03A68A82553CB8C81DB8B21ECEA3A310999B31A58`. Non-Secure continued running; NSC version `0x00010000`.
- Copy A: generation 5, event 2 CONSUMED. Copy B: generation 6, event 3 RESERVED. The latest event is **not consumed**. Keep its retained record and metadata intact; do not reserve a new event or power-cycle to repeat Gate 4.
- Logger: 58 checked, 55 blank, 3 occupied; next blank `0x08000140`. Slot 0 is the original v1 synthetic record; Slot 1 is event 2; Slot 2 at `0x08000100` is v2 event 3 (record CRC `0x45988286`). The retained record CRC is `0x6DC6776C`.
- Do not carry over older candidate addresses. Under `deploy-1536`, the old isolation address is inside the larger stack, and old debugger scratch overlaps relocated live data. Use the candidate-specific symbol manifest and address compatibility matrix after approval.
- The 58-slot log and the two Role F journal copies already occupy the usable Data Flash alongside the preserved test and reserved blocks. Issue #8 measurement replay storage needs a separately reviewed allocation; it must not overlap the Role F journal or the logger.

## Closeout and remaining risks

1. **Gate 6 (F, owner-gated):** Reconcile the Gate 5 checkpoint first. Expected result: event 3 transitions to generation 7 CONSUMED, the test callback executes once, duplicate grant is denied without a second action, and subsequent warm startup skips append while preserving the 58/55/3 scan, prior logger slots, protected regions and normal Non-Secure/NSC operation. Archive board and offline evaluator results. Stop on any mismatch; do not automatically retry a persistent write or restore old journal state.
2. **Measure remaining Secure paths (F):** first append, recovery consumption and fault-capture exception flow. The Gate 5 watermark covers the duplicate path only; breakpoint observations do not count every conceivable programming route.
3. **Synchronize and reproduce the build (F):** verify candidate-specific source and config diffs, ordered linking, exact input provenance, maps and binary hashes. Keep the isolated candidate and live workspace statuses distinct. Secure code rollback cannot undo journal or log changes.
4. **Keep production claims gated:** recovery uses prototype credentials and a debugger-assisted test callback; production provisioning and a normal runtime dispatcher remain open. Physical Flash brownout testing was not performed. Simulated interruption results are not physical brownout evidence.
5. **Complete the physical system demo (H/F/V/D):** verify fixture and fixed-resistor controls, live authenticated SCI0, physical enrollment and held-out thermal identity, Secure LED1 behavior and run denominators. Record the final report/video separately from board recovery tests.

**Demo / E2 resume:** [current inventory, cutaway exhibit, video and offline E2 implementation plan](DEMO_AND_E2_RESUME.md). The offline runner is planned, not implemented or run; physical E2 and E3 remain separate.

## Evidence index

Paths below are artifact IDs or filenames relative to the owner’s **local validation archive**; they are not downloadable from this public repository. Ask Role F for a reviewed excerpt if needed. Do not commit raw device dumps, test-key objects, signed grants, ledger databases, private chat links, or the key-bearing build images.

| Evidence | Local archive ID and entry point |
| --- | --- |
| 7F and Item 6 | `thermoseal-7e-item6-20261208/7f-event1-trace-20261208-145622/event1-trace-report.txt`; `item6-ordered-relink/ITEM6-VERIFIED-HANDOFF.md` within the same parent |
| 10F final target run | `f08-10f-step6-20261209-1029/F08-10F-FINAL-ACCEPTANCE-REPORT.md` |
| 10G simulator | `f08-10g-storage-robustness-20261209-1035/F08-10G-EVIDENCE-PACKAGE.md` |
| 10H audit and H.1 | `f08-10h-final-audit-20261209-1045/F08-10H-FINAL-AUDIT.md`; `f08-10h1-remediation-20261209-1051/F08-10H1-REMEDIATION-REPORT.md` |
| H.2 build/pinned inputs | `f08-10h2-correctness-20261209-1105/F08-10H2-CORRECTNESS-REPORT.md` |
| H.2 owner run card | `f08-10h2-hw-prep-20261209-1120/F08-10H2-RUN-CARD.md`, plus `ADDRESS-COMPATIBILITY-MATRIX.md` |
| H.2 Gates 1–3 | `f08-10h2-gate1-20261209-1126/GATE1-REPORT.md`; `f08-10h2-gate2-20261209-1132/GATE2-REPORT.md`; `f08-10h2-gate3-20261209-1135/GATE3-REPORT.md` |
| H.2 Gates 4–5 | `f08-10h2-gate4-20261209-1140/GATE4-REPORT.md`; `f08-10h2-gate5-20261209-1150/GATE5-REPORT.md`, `gate5-run.log`, `gate5-decode.txt` and both aborted precheck logs |

Future handoffs: append a dated gate or workstream result with the build ID, evidence class, pass/fail and denominator, archive reference, first unresolved gate and owner. Update the README and linked issue in the same pass. Preserve older evidence instead of replacing it with a later claim.
