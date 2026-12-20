> **Historical notes.** See the [20 December H021 Rev 2 handoff](../../H021/README.md) for the current circuit, dashboard and tests. The steps below describe earlier revisions.

# ThermoSeal: project checkpoint and resume guide

**15 December 2026.** See [the current checkpoint and task order](../../RESUME.md) before using the earlier material below. H017 Stage 3A is complete. H018 remains offline. Do not follow an older board sequence as current authorization.

## 15 December · Stage 3A and H018

| Evidence class | Outcome | Remaining gate |
|---|---|---|
| H017 Rev 2 P3 bench archive | N01–N03 × three cycles, 13,500 pairs, 54,000 starts, zero reported errors. Original audit matched 9/9 exports, 101/101 manifest entries and 99/99 memory digest comparisons. | Record reference and ambient conditions, repeat after recovery and reseating. |
| Offline analysis | [Published series and checks](../../rev05/README.md) reproduce 9/9 held-out labels. | No formal threshold, enrollment or cross-session validation. |
| Smart Configurator | The private December 12 pair rebuilt without the excluded object. Code matched on both sides. Rev 2 compiled separately. | Firmware owner to return the P3 port, memory and IRQ review, and compatible rollback plan. [Migration proposal](H018_MIGRATION.md) |
| Design and submission | Cinema preview, zoom, diagnostics, offline tour, zero PCB drawings and eight-piece CAD assembly available. | Buffer and physical fit unverified. Video script ready, final recording pending. |

## Archived through 12 December


**12 December 2026.** H.2 Gate 6 closed event 3 and H.3 qualified event 4 on `deploy-1536`. The subsequent H-017 board-only run passed on its own isolated pair. Both results are archived. The next physical checkpoint is one [buffered fixed-resistor run](H017_BENCH.md).

## 12 December · offline demo checkpoint

The isolated firmware and PC fixes are at `eda9d0f`. Both managed FSP 6.6.0 Debug projects regenerated and clean-built with zero errors and warnings. The linked ELFs passed pin, interrupt, reset and gateway checks. The Secure runtime ends 748 bytes before retained metadata. Measure stack usage on the board during acquisition and signing.

- **F** ran the simulated 2,400-pair probe, exported 96 signed samples and verified that an old clear request cannot release the latch in a later probe. The mock provisioner passed 68 interrupted writes and five command tests. [Build guide](../demo/E2STUDIO.md) · [Provisioning procedure](../demo/PROVISIONING.md)
- **PC checks** passed all 13 tests, the portable preflight and 665 synthetic alarm observations. The bench verifier rejected a mismatched challenge, accepted the matching frame and rejected its replay using one database. [Bench card](../demo/BENCH_RUN_CARD.md)
- **Presentation** has an editable [Rev04 pipe model](../exhibit/Rev04/) and seven print pieces. Physical fit and filming are pending.

The local build archives are `neon-e2studio-thermoseal-20261211/smart-migration` and `review-20261212-122829/pair` under the same parent. The public repository contains the demo source and procedures. A full target rebuild also needs the owner's FSP archives, managed projects and private recovery provider. Match debugger symbols to the exact image.

## December 12 task list · historical

| Track | Last evidenced result | Next action / owner |
| --- | --- | --- |
| Role F: target firmware | H.2 Gate 6 and H.3 passed. The H-017 diagnostic passed 1,500/1,500 paired exports at 20 ms on hardware. | F: support the buffered run, resolve #8 storage allocation, then qualify the offline-integrated demo on hardware. [#2](https://github.com/mohamedzayn472/VLSID/issues/2) |
| Role F: workspace and reproduction | Isolated managed Secure and Non-Secure builds passed regeneration and clean builds. | F: preserve the matching inputs, verify the physical partition and review the four signer slots before provisioning. |
| Role H: analog fixture | Standalone observations reported for 7–9 December. The buffered H-017 bench sheet and revision 2 wiring are ready. | H: confirm MCP6002 installation, measure actual VREF and both buffer outputs at 1200/3200, and return the original buffered capture. [#3](https://github.com/mohamedzayn472/VLSID/issues/3) |
| Role V: PC verification and study | Repeatable frozen TSW1 preflights and 13 PC tests passed on host/synthetic data. | V + F: capture a real signed SCI0 window, demonstrate fresh/duplicate verdicts, enroll from accepted windows, then score separate held-out windows. [#4](https://github.com/mohamedzayn472/VLSID/issues/4) |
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
| H.2 Gate 6 | Target PASS | Event 3 consumed at generation 7. Replay denied. |
| H.3 | Target + offline evaluation PASS | Event 4 capture, first append, durable consumption and duplicate denial. Path R1 used 852 B with 684 B remaining. |
| H-017 board-only | Target PASS | One fixture-disconnected capture, 1,500 consecutive paired rows at 20 ms, zero acquisition/UART errors and 11 matching readback regions. [Checkout record](h017-first-fixed-resistor-capture/BOARD_ONLY_RESULT.md) |

## Earlier board state through December 12

- The installed H-017 pair is the `2026-12-10` board-only build pinned in the [checkout record](h017-first-fixed-resistor-capture/BOARD_ONLY_RESULT.md). The run ended idle with both timers stopped, DAC0 disabled and J-Link closed. The fixture was disconnected. MCP6002 installation and buffered results remain pending.
- Both code windows and nine protected Data Flash/option regions passed post-run comparison. Use the H-017 symbol map for this image pair.

### Archived H.3 recovery baseline

- Recovery image: `deploy-1536` (DIAG=0), 32,768-byte Secure code image, SHA-256 `1C190919CD994BA56C7BB5A03A68A82553CB8C81DB8B21ECEA3A310999B31A58`. Non-Secure continued running; NSC version `0x00010000`.
- Copy A committed generation 9, event 4 CONSUMED, action 1. Copy B retained generation 8, event 4 RESERVED. The latest valid journal entry is Copy A.
- Logger checked 58 slots, 54 blank and four occupied. Slot 3 holds event 4. First blank: 0x08000180. Final warm startup skipped append. The debugger closed and this checkpoint no longer requires board power.
- Do not carry over older candidate addresses. Under `deploy-1536`, the old isolation address is inside the larger stack, and old debugger scratch overlaps relocated live data. Use the candidate-specific symbol manifest and address compatibility matrix after approval.
- The 58-slot log and the two Role F journal copies already occupy the usable Data Flash alongside the preserved test and reserved blocks. Issue #8 measurement replay storage needs a separately reviewed allocation; it must not overlap the Role F journal or the logger.

## Closeout and remaining risks

1. **H-017 (H/F/V):** H assembles the two-buffer fixture and measures its supply, reference and plateau voltages. H and F collect one buffered run. V compares settled resistance with the 4,740 Ω DMM result and archives the analysis.
2. **Acquisition integration (F/V)** After the buffered run passes, review storage allocation, provision the board, and verify a signed SCI0 window and its replay. Collect enrollment and held-out measurements separately.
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
| H.2 Gate 6 | `f08-10h2-gate6-20261209-1500/gate6-run.log` and the acceptance report in the same local archive |
| H.3 closeout | `f08-10h3-phase2d-run-20261209-2045/PHASE2D-REPORT.md` and `h3-stack-eval.txt`. Earlier phase IDs are in the [qualification record](role_f_qualification.md). |
| H-017 board-only PASS | [Build identity, verified results and artifact SHA-256](h017-first-fixed-resistor-capture/BOARD_ONLY_RESULT.md). |

Future handoffs: append a dated gate or workstream result with the build ID, evidence class, pass/fail and denominator, archive reference, first unresolved gate and owner. Update the README and linked issue in the same pass. Preserve older evidence instead of replacing it with a later claim.

