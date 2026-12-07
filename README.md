# ThermoSeal · VLSID 2027 Design Contest

ThermoSeal uses the **Renesas BGK-RA6E2** to study whether a thermistor’s response to a controlled heating pulse can identify the bead and reveal faults. Secure firmware is intended to drive and sample the NTC, seal each measurement window, and control the alarm. The PC checks the record’s authenticity and freshness. The physical identity claim depends on repeatable measurements from real beads. A TMP117, if used, supplies reference temperature only.

## Project dashboard · 7 December 2026

**Next bench gate:** confirm the parts and measure the fixed-resistor baseline. The board is in hand. A physical NTC identity result, a live signed window and an integrated alarm demonstration are still open.

| Workstream | Evidence so far | Who acts next |
|---|---|---|
| Secure integration | Board-only gateway, selected protection and retention observations. Mohamed reports a clean local recovery build. Integrated authorization remains open. | Mohamed Zayn Ismail reviews storage, recovery and sole LED1 ownership. |
| Hardware | Pin routing and worksheet available. Receipt and actual NTC lot pending. | Rohan Kishore P records parts, loopback, loading, settling and fixed-resistor readings before the bead pilot. |
| Measurement authentication | Eleven C tests and C-to-Python handoff passed on host. Target power-loss replay remains unverified. | Authentication teammate publishes reproducible source and reviews durable freshness with Mohamed. |
| Verification and alarms | Five host verification tests passed. Synthetic pilot counted 60 attempts including one dropout. Alarm run recorded 665 observations and zero failures. | Authentication teammate prepares unenrolled capture and held-out enrollment. Mohamed approves the output policy before bench testing. |
| Release | Report outline, claims register and video plan available. Report, continuous demo and receipt pending. | Each operator records evidence. Mohamed coordinates review on 10 Dec and upload target on 20 Dec. |

**Signal path.** Controlled DAC excitation → NTC divider → ADC window → Secure processing and HMAC → Non-Secure SCI0 transport → PC freshness and profile checks. The Secure alarm combines capture and detector demand. The first physical capture starts unenrolled.

The original four-role tickets remain the historical assignment record. The current team shares reporting across three operators. The organizer announced 21 December as the extended final date. The submission cutoff zone remains open. [Dated audit and sources](thermoseal/docs/project_review_2026-12-07.md) · [Milestones, owners and calendar](thermoseal/docs/MASTER_PROGRESS_TRACKER.md) · [Issue tracker](https://github.com/mohamedzayn472/VLSID/issues/1)

### Antigravity review checklist

- Pin the commit and trace each verdict to its run, build or owner-reported checkpoint.
- Check host and synthetic results against their published logs and manifests. Record target observations separately.
- For physical trials, require board and bead ID, lot, socket, reseat, enrollment split, raw capture, digest and attempted denominator including failures.
- Record missing evidence and the next owner in the relevant issue. [Board worksheet](thermoseal/docs/board_session_handoff.md) · [Historical audit](thermoseal/docs/project_review_2026-12-03.md)

## Daily 10-Minute Handoff Template

When a change affects team ownership, setup, run commands, evidence, blockers or milestones, update the relevant README section in the same change. Use the **Progress Log** for verified milestones and label evidence as host-only, synthetic or board-measured.

Copy this handoff into the team chat:

```markdown
### Daily Handoff — YYYY-MM-DD (HH:MM)
- **Latest working build:** `<git commit / FSP build ID>`
- **Latest raw run:** `<run_id>` | `<path>` | SHA-256 `<first-12-hex>` | Outcome: `<PASS/FAIL + denominator>`
- **Board owner now → next slot:** `<Owner>` until `<time>` → handoff to `<Next Owner>` at `<time>`
- **Done today (F / H / V / D):** F: ... | H: ... | V: ... | D: ...
- **Top blocker & owner:** `<exact issue + single owner>`
- **Next 24h decision / check:** `<single check before next slot>`
```

---

## Quick Commands & Repository Map

```powershell
# Sync latest team changes
git pull --rebase origin main

# Run full C + Python preflight suite (GCC 11+ & Python 3.8+ required)
.\thermoseal\check.ps1

# Generate and score synthetic 8-unit & CUSUM controls (new directory each run)
python -B .\thermoseal\host\run_synthetic_controls.py --output .\thermoseal\evidence\synthetic\controls-check
```

| Path | Purpose |
| --- | --- |
| [ThermoSeal_Execution_Plan.md](ThermoSeal_Execution_Plan.md) | Original schedule and technical planning. Use the tracker above for current dates. |
| [thermoseal/BOARD_HANDOFF.md](thermoseal/BOARD_HANDOFF.md) | FSP `6.6.0` (`e² studio 2026-07` / `GCC 13.2.1.arm-13-7`) setup, schematic-verified pin/jumper/clock table, and bench checks 1–3 |
| [thermoseal/PROTOCOL_V1.md](thermoseal/PROTOCOL_V1.md) | Frozen `TSW1` wire format, scaling, `normal.bin` reference trace, and SQLite freshness contract |
| [thermoseal/SECURITY_REVIEW.md](thermoseal/SECURITY_REVIEW.md) | TrustZone resource permission matrix, CMSE bounds review, and `B1–B3` / `E1–E4` status |
| [thermoseal/README.md](thermoseal/README.md) | Laptop preflight, `verifier.py`, and `identity.py` usage |
| [verification/](verification/) | Role `V` `TSW1` serial receiver, SQLite logger, unattended `E1`/`E2` runner, 3-feature Pilot Gate analyzer, GUI/CLI & `tests/` |
| [thermoseal/isolation/](thermoseal/isolation/) | Role `D` `C1`/`B1` Non-secure isolation attack harness (`isolation_test.{h,c}`, `check_isolation.c`, `ISOLATION_TEST_PLAN.md`) |
| [thermoseal/docs/](thermoseal/docs/) | [Team roster and decisions](thermoseal/docs/decision_and_contribution_log.md), [Original board-session handoff](thermoseal/docs/board_session_handoff.md), [Role F firmware review](thermoseal/docs/role_f_firmware_review.md), and video shot list |
| [thermoseal/templates/](thermoseal/templates/) | Active registers (`claims.csv`, `components.csv`, `runs.csv`, `identity.csv`, `implementation_report.md`) |
| [VLSID_Report.pdf](VLSID_Report.pdf) | Accepted 2-page VLSID 2027 proposal |
| `QuickConnect Beginner's Kit PCB Design Files/` | Kit Altium schematics, PDFs (`QC Beginner Kit_SCH-20240416.pdf`), and BOM (`QC Beginner Kit_BOM.csv`) |

---

## Progress Log

- **2026-12-03.** Rechecked the host baseline and both teammate packages, indexed the board archive and matched the latest paired build to its backup. See the [December evidence review](thermoseal/docs/project_review_2026-12-03.md).

- **`2026-12-01` (Team tracker):** Published role assignments, branch links and the Antigravity review checklist. The software handoff is due 6 December. Hardware is expected 7 December. [Team tracker](https://github.com/mohamedzayn472/VLSID/issues/1)

- **`2026-11-30` (AM):** Completed pre-hardware host C/Python implementation (`capture.c` scrubbing, `hmac_sha256.c`, `gateway.c`, `check_firmware.c`, `run_synthetic_controls.py`), verified all native checks & synthetic evidence (`SYN-PRE-20261130`, `SYN-CTL-V1`), mapped `BGK-RA6E2` pins/jumpers/clocks from schematic & BOM, and pushed baseline to `github.com/mohamedzayn472/VLSID`.
- **`2026-11-30` (Midday):** **LED Blinky verified on `BGK-RA6E2` hardware.** Froze 4-role split (`F/H/V/D`), `30 Nov – 10 Dec` single-board schedule, market + online-order hardware lists (`4–5 Dec` ETA), configurable AFE firmware prep, `SSD` TRNG key provisioning protocol, and `E3` deferral plan in [ThermoSeal_Execution_Plan.md](ThermoSeal_Execution_Plan.md#revised-4-role-execution-addendum-30-nov--10-dec).
- **`2026-11-30` (Role `D` Phase 1):** Completed no-board deliverables — portable `C1`/`B1` isolation harness ([thermoseal/isolation/](thermoseal/isolation/), integrated into `check.ps1`, host-tested `5/5 B1 exposed` + `13/13 C1 blocked` + RAZ-WI), chairs clarification email draft, video shot list, and decision/contribution log ([thermoseal/docs/](thermoseal/docs/)). The original board slot was later superseded.
- **`2026-11-30` (Audit Fixes):** Fixed `PROTOCOL_V1.md` `normal.bin` header hex trace (`a3 97 98 00`), added `ns_out_len` alignment check in `gateway.c` + misaligned pointer test in `check_firmware.c`, added `TS_ISO_NSC_SEC_LEN_PTR` + RAZ-WI handling in `isolation_test.c`, and synced `implementation_report.md`.
- **`2026-11-30` (Role `V` Phase 1):** Completed no-board `TSW1` verification & Pilot Gate suite under [verification/](verification/) (serial VCOM receiver, SQLite logger wrapping `thermoseal/host/verifier.py`, C-backed `window.c` simulator, unattended `E1`/`E2` attack runner, 3-feature Pilot Gate + socket-swap analyzer, GUI/CLI, and `5/5` tests passing). Ready for `SCI0` board integration.
- **`2026-11-30` (Team handoff):** Recorded the team role assignments and prepared the evidence checklist for the original board session. The paired target build and physical C1/B1 results are pending. [Board-session handoff](thermoseal/docs/board_session_handoff.md)

- **`2026-11-30` (Role F review):** Reviewed the teammate’s ZIP and added the Non-secure TSW1 UART framer. The host preflight checks framing at both length limits. The paired FSP build and board measurements remain pending. [Firmware review](thermoseal/docs/role_f_firmware_review.md)

- **`2026-12-02` (Fault-detector handoff):** Opened `feature/fault-detector-alarm-handoff` from PR #7 head `a26cff2`. Added a proposed alarm policy, a Secure-application adapter that owns the single `ts_fd_state`, a compile-checked wiring file, and a host dry run with a five-case scenario table. Detector and TSW1 v1 unchanged; policy **not approved** and **not wired**. [Firmware handoff](thermoseal/docs/FAULT_DETECTOR_FIRMWARE_HANDOFF.md) · [Alarm policy proposal](thermoseal/docs/ALARM_POLICY_PROPOSAL.md) · [Host/synthetic dry run](thermoseal/docs/ALARM_POLICY_DRY_RUN.md)

> **Team Git Hygiene:** Never commit live device keys (`*.key`, `*.pem`), runtime SQLite databases (`*.sqlite`), `.env`, or private organizer emails (`.gitignore` already excludes common patterns). Always pull before starting a bench/firmware session and append a short line to the **Progress Log** when pushing milestones.
