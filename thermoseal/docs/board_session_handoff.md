# Board and sensor bench handoff

**7 December handoff.** Rohan records receipt, lot and electrical readings. Mohamed identifies the build and board. The authentication teammate preserves signed frames, restart verdicts and enrollment splits. Each operator records their own evidence. The table below retains the earlier handoff labels. [Status and dependencies](MASTER_PROGRESS_TRACKER.md)

The board is already with Mohamed Zayn Ismail (F). Board-only development can continue. The remaining analog components are expected Monday, 7 December. Sunday, 6 December is the pre-hardware handoff. Use the [README tracker](../../README.md) for current dates and the [December 3 review](project_review_2026-12-03.md) for recorded board checkpoints.

| Step | Owner | Handoff |
| --- | --- | --- |
| Before the next board session | F + D | Identify the actual build, board revision, run ID and evidence location. For C1/B1 capture comparable configurations and document differences. |
| On delivery | H + F | Check actual parts and labels against the component register. Record loopback and the fixed-resistor baseline before attaching a bead. |
| First sensor session | F + V | Start unenrolled. Capture clean windows from a labeled NTC, record both alarm sources and the PC message verdict, then prepare and load a real profile. Reserve later windows for evaluation. |
| Pilot | H + F + V | Record at least 20 attempts per sensor on at least three sensors, with reseating and both sockets. Preserve failures, raw data and timestamps. |
| After each run | V + D | Register the completed run, hash raw evidence, link the claim and record limitations. For a partial result, identify the missing observation and next owner. |

## Blank run sheet

| Field | Entry |
| --- | --- |
| Run ID, date, local time and time zone | |
| Operator, board model and PCB revision | |
| Source commit, ELF or setup hashes | |
| Fixture revision, sensor ID, lot, socket, reseat/session | |
| Ambient/reference instrument and units | |
| Stimulus, sample timing and enrollment state | |
| Expected result, observed result and attempted denominator | |
| Capture flags, detector latch, LED1 and PC verdict | |
| Raw capture location and SHA-256 | |
| Claim ID, limitations and next owner | |

Use one sheet per run. V maintains the [run register](../templates/runs.csv). D links accepted evidence in the [claim matrix](../templates/claims.csv) and records confirmed organizer guidance separately.
