# 3 December board session handoff

Role D records the evidence for the C1 and B1 comparison. Role F owns the only BGK-RA6E2 kit and runs the board session. The session is planned for the morning of 3 December 2026, with the exact time pending. The laptop checks at baseline `9deeb16` passed on 30 November. Board evidence is pending.

## Before the session

- **F** confirms the time and shares the build IDs, target settings and separate build logs for the flat B1 baseline and paired Secure/Non-secure C1 firmware. Record the actual tool versions from the logs. Use disposable test credentials for evidence capture.
- **D** confirms the PCB revision from the board marking, prepares a private capture folder, and keeps a copy of the claim matrix open. Use run IDs `ISO-B1-20261203` and `ISO-C1-20261203` as planned. Append a suffix for repeats and keep each attempt.

## During the session

| Record | What to capture |
| --- | --- |
| Build identity | Board model and PCB revision, source commit or immutable build ID, FSP and compiler version, build mode, and paths to the matching configuration and linker maps. |
| Run identity | Run ID, operator, local timestamp and time zone, board used, outcome, and any change between the two runs. Record missing observations as pending or inconclusive. |
| Observations | Expected and observed outcome for each reported permission check, together with the raw log location and checksum. Distinguish a clean denial from an ambiguous result or an interrupted run. |
| Demonstration | Save an uncut clip if the bench setup is ready. Keep the build ID or run ID visible and omit credential material and private correspondence. |

## After the session

1. Add only completed physical runs to `templates/runs.csv`. Keep raw captures private until reviewed. Link redacted evidence to C1 and B1 in `templates/claims.csv`.
2. Compare the two builds with the same board and record any configuration differences that could affect interpretation. If only one run completes, report its observations and leave the comparison pending.
3. Keep the portable host results labeled as synthetic or host-only in the report. Summarize what the board demonstrated and list any timing, isolation or bench checks still open.
4. Return the kit to F with the next planned build and document which image is currently on it. Keep the 6 December pilot decision and the 10 December minimum demo freeze visible in the daily handoff.
