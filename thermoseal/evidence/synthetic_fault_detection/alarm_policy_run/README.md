# Host dry run — proposed alarm policy (2026-12-02)

**Evidence label: host/synthetic.** Synthetic clock, synthetic temperatures, no
board. See `thermoseal/docs/ALARM_POLICY_DRY_RUN.md` for the scenario table.

Produced from `feature/fault-detector-alarm-handoff` on top of PR #7 head
`a26cff2` by:

```powershell
py -B .\thermoseal\host\run_alarm_policy_dry_run.py --output .\thermoseal\evidence\synthetic_fault_detection\alarm_policy_run
```

| File | Contents |
|---|---|
| `alarm_policy_key_events.csv` | Distilled per-event table: scenario, timestamp, expected result, observed flags, alarm state, verdict. |
| `alarm_policy_samples.csv` | All 593 per-observation rows (one per sample or tick). |
| `tsw1_fixture_verdicts.csv` | PC verifier verdict for each TSW1 fixture, first attempt and duplicate replay. Recorded separately from the detector result. |
| `alarm_policy_summary.json` | Pass/fail, counts, fixture digests, compiler, limitations. |
| `m33_build_evidence.txt` | Cortex-M33 `-mcmse` cross-compile of the three firmware modules. |
| `build_log.txt` | Exact host compile/run commands and output. |

Both results are **PASS**. Nothing here is a board measurement, and the alarm
policy is **proposed, not approved**.
