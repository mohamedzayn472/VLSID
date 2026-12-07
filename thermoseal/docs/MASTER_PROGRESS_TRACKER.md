# ThermoSeal milestone tracker · 7 December 2026

Mohamed owns Secure integration (F). Rohan Kishore P owns the hardware (H). The authentication teammate (A) coordinates the verifier handoff. Each operator records their own evidence. F assembles the release with H and A. Earlier V and D tickets retain their named owners and review history until the team confirms any reassignment.

PASS requires a target observation. PASS (HOST) records software execution on a computer. PASS (SYNTHETIC) records a simulated experiment. BUILT covers compilation. IN PROGRESS, BLOCKED, NOT TESTED and DEFERRED describe open work. Owner-reported local evidence is identified explicitly.

| ID | Workstream | Owner | Status | Evidence | Dependency | Next action or exit criterion |
|---|---|---|---|---|---|---|
| B01 | Board bring-up, gateway, selected SRAM and Flash protection | F | PASS | [Board checkpoint index](evidence_index_2026-12-03.csv) and [review](project_review_2026-12-03.md) | Development configuration | Associate each observation with board revision and exact build. |
| F01 | Retention, memory expansion, controlled reset and retained lifecycle | F | PASS | Owner-reported local F08.10D, 10E.4, 10E.2B, 10E.7B | Local evidence | F controls release of reviewable excerpts. |
| F02 | 7C.3 Secure recovery implementation | F | BUILT | Owner reports zero errors and warnings and local diagnostics | 7C.2 decisions approved | F to verify event association, freshness, durable consumption and interruption handling together. |
| F03 | Recovery authorization and journal | F | IN PROGRESS | [Decision log](decision_and_contribution_log.md) | Storage contract and F approval | Preserve existing records and test pattern. Demonstrate fail-closed operation across reset and interrupted writes. |
| A01 | Measurement HMAC and challenge handoff | A | PASS (HOST) | [December review](project_review_2026-12-03.md), eleven C tests and C-to-Python handoff | Host implementation | Publish buildable source, exact revision, instructions and output in issue 8. |
| A02 | Persistent freshness interruption model | A | PASS (SYNTHETIC) | [41 interruption points](project_review_2026-12-03.md) | Simulated backend | Document serialized size, erase/program units, provisioning boundary and durable success semantics for F. |
| A03 | Target provisioning and restart replay | F + A | BLOCKED | [Security review](../SECURITY_REVIEW.md) | Approved allocation and real signed frame | Save first acceptance, duplicate rejection, full power removal and rejection after restart with persisted PC state. |
| V01 | Host receiver, verifier and pilot analysis | A | PASS (HOST) | [Five passing tests](project_review_2026-12-03.md) | Frozen TSW1 v1 | Prepare enrollment fields, units, feature order and independent held-out split. |
| V02 | Identity, dropout and drift pipeline | A | PASS (SYNTHETIC) | [Controls](../evidence/synthetic/controls-v1/manifest.json), 60-attempt pilot in December review | Generated windows | Carry failures, exclusions and attempted denominators into real analysis. |
| D01 | Portable alarm policy | F reviews | PASS (SYNTHETIC) | [665 observations, zero failures](../evidence/synthetic_fault_detection/alarm_policy_run/alarm_policy_summary.json) | Portable detector | F decides local clear and sole Secure LED1 writer. |
| H01 | Parts and fixture identification | H | IN PROGRESS | [Component register](../templates/components.csv) | Actual delivery | Record quantities, part/lot, sensor and socket IDs, revision, cost and sourced diagram. |
| H02 | Electrical baseline | H + F | BLOCKED | [Bench worksheet](board_session_handoff.md) | Receipt and board slot | Measure DAC unloaded/loaded, ADC loopback, reference, settling and fixed resistor before applying the self-heating sequence to a bead. |
| I01 | SCI0 signed physical capture | F + A | NOT TESTED | [Board handoff](../BOARD_HANDOFF.md) | Baseline and integrated firmware | Archive first unenrolled NTC window and PC fresh/duplicate verdicts. |
| I02 | Real enrollment and held-out identity | H + A + F | BLOCKED | [Run register](../templates/runs.csv) | Clean labeled windows and profile loading | Separate enrollment from test sessions. Attempt ≥20 cycles on each of ≥3 beads with reseats and both sockets. Report overlap and dropouts. |
| I03 | Physical fault and alarm clear | F + H + A | NOT TESTED | [Dry run](ALARM_POLICY_DRY_RUN.md) | Approved policy and measured baseline | Record drift/dropout, calibrated thresholds, both alarm sources, LED observation, safe recovery and PC verdict on the same timeline. |
| S01 | Full attribution and matched flat/TrustZone comparison | F | NOT TESTED | [Comparison plan](../isolation/ISOLATION_TEST_PLAN.md) | Comparable builds and board time | Record resource permissions, common workload, map, peak stack margin, memory and elapsed time. Review key isolation and logging. |
| E01 | Evidence, cost and limitations | All | IN PROGRESS | [Claims](../templates/claims.csv), [runs](../templates/runs.csv) | Each real trial | Link raw data, build, digest, units, attempted counts, failed runs and operator. |
| E02 | Wider lot/temperature study and optional model comparison | H + A | DEFERRED | [Original plan](../../ThermoSeal_Execution_Plan.md) | Core pilot and materials | Report actual coverage and omitted comparisons. Expand only if signal and schedule justify it. |
| R01 | Report, presentation, continuous video and release | F coordinates | BLOCKED | [Report outline](../templates/implementation_report.md), [shot list](video_shot_list.md) | Integrated evidence and submission rules | Reopen uploaded report/video, record receipt, prepare slides for presentation if shortlisted. |

## Execution calendar

Dates are team targets. Bench dates move with delivery, signal quality and board availability.

| Planned date | Owner | Exit criterion | Status |
|---|---|---|---|
| 7–8 Dec | H and A in parallel | H records receipts and electrical baseline. A supplies source handoff and persistent-state contract for F. | IN PROGRESS |
| 8–10 Dec | F + A | Review storage and recovery dependencies. Capture one signed unenrolled SCI0 window, accept it once and reject its duplicate. | BLOCKED |
| 10 Dec review | All | Inspect a continuous minimum-demo take if available. Otherwise record the first missing dependency and replan. | NOT TESTED |
| 11–14 Dec | H + A, F on board | Separate enrollment and held-out sessions, record physical identity, dropout and alarm behavior, decide whether to expand. | BLOCKED |
| 15–17 Dec | F with H and A | Finish matched isolation/resource measurements, physical fault comparisons and robustness evidence. | NOT TESTED |
| 18–19 Dec | All | Freeze evidence, limitations, costs, report, slides and uncut video. Verify artifact links. | BLOCKED |
| 20 Dec | F coordinates | Internal upload target. Reopen the files and retain the receipt. | BLOCKED |
| 21 Dec | F | Organizer’s extended final date. Verify applicable cutoff zone and entry instructions before relying on this contingency. | BLOCKED |
