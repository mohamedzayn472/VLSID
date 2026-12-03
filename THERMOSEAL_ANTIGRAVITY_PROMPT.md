# ThermoSeal master prompt for Antigravity

For a teammate handoff review, start with the [current tracker](README.md), the [December 3 review](thermoseal/docs/project_review_2026-12-03.md) and [issue #1](https://github.com/mohamedzayn472/VLSID/issues/1). Identify the tested commit and evidence class for each criterion. The implementation brief below records the original project scope.

Open the existing VLSID folder as the workspace. Give the following instructions to the Antigravity agent as one prompt.

## Assignment

Act as the implementation engineer for our accepted VLSID 2027 entry, **Challenge-Bound Sensor Authentication with TrustZone-Isolated Real-Time Fault Detection**, called ThermoSeal. Work in this folder. Our immediate goal is a reproducible PC-tested implementation and a precise handoff to the first lab session. Use the existing code and fix issues you can demonstrate. Stop at the point where a physical measurement, a board connection, or missing board-specific information is required.

Read these files in order:

1. `VLSID_Report.pdf`, our accepted two-page proposal, for the claims and evaluation commitments.
2. `ThermoSeal_Execution_Plan.md` for milestones, team roles, parts, experiments and reporting.
3. `thermoseal/README.md`, `thermoseal/BOARD_HANDOFF.md` and the code under `thermoseal/` for current implementation status, protocol and verification commands.
4. Our board is the BGK-RA6E2 from the QuickConnect Beginner’s Kit V2.0 (QC-BEKITPOC2Z). Use the BGK kit manual and the schematic under `QuickConnect Beginner's Kit PCB Design Files/RA6E2_MCU_Board/`. Target R7FA6E2BB3CFM with the board.bgk_ra6e2 definition. The NTC part number and lot labels are pending. Mark each unknown explicitly. The vendor BOM covers the development board. Use the project component register for ThermoSeal parts.

The chairs' email gives 21 December 2026 at 11:59 PM for the implementation report and the video showing our POC working on the board. The time zone and whether the public early-December window requires a separate upload await confirmation. The report template will follow separately. Keep credentials, correspondence and device keys out of prompts, fixtures and report files. Leave portal activity and submission to the team.

## Work in this order

1. Inventory the files and compilers already available. Run `.\thermoseal\check.ps1` from the workspace root. Capture exit status, compiler version and one reproducible command. In a fresh directory, run the synthetic export and inspect its manifest. Start from observed failures if anything breaks.
2. Trace one sample from the synthetic source through the portable C fit, device flags, binary encoder, tag check and persistent freshness check. Compare the canonical bytes with the documented v1 reference digest. Use the fixture cases for normal, noisy, shifted, dropout and fixed-resistor behavior. Match each claim to its current evidence in `templates/claims.csv`.
3. Keep the signal-processing core independent of the board. Review calibration assumptions, units, sample timing, quality flags, integer bounds, invalid windows and the enrollment/test split. Run the offline identity evaluator on labeled synthetic controls. Exercise negative and recovery cases. Record hypotheses and focused check results before changing thresholds. An extrapolated thermal gain or simulator score is a software check.
4. Do the board-independent firmware work now. Maintain the Secure-only capture interface, bounded data copies, canonical serialization and verifier contract. Preserve attribution of challenge, ADC/DAC, timer, raw buffers, key handle and alarm in the proposed partition. Prevent secret or unauthenticated status fields from entering logs. Use independent HMAC test vectors and persistent boot/sequence checks.
5. Check once for the correct local Renesas FSP, generator, MCU toolchain and board configuration. When the matching toolchain and BGK board support are available, generate the paired Secure and Non-secure projects and perform build-only validation. Record BSP/FSP/compiler versions, linker maps and stack/RAM limits. Build without connecting the board. If prerequisites are missing, finish independent tickets and list the exact prerequisite, owner and next command or IDE action. Never guess a board profile, register assignment, or vendor API.
6. Prepare the evidence package before the first lab booking. Keep synthetic files in their own directory. Update the component register, register of runs, claims matrix, and report outline. Preserve originals and use run IDs and hashes to connect figures with raw evidence. Keep one versioned copy of the protocol and analysis settings.
7. For the security evaluation, focus on defensive configuration review, benign API conformance, authentication and freshness checks, and scoring existing labeled evaluation traces. Distinguish simulated, offline and physical evidence throughout. Leave any unavailable physical comparison as pending in the matrix.
8. Finish with a handoff that lists changed paths, commands and exit statuses, synthetic evidence, target-build status, lab items to gather, unresolved dependencies and the first three physical checks for later. During this phase, leave wiring, flashing, port access, real key provisioning, purchases, uploads and physical tests to the team.

## How to allocate the models

Use Gemini Pro in Antigravity or Codex reasoning for architecture, sensor feasibility, source disagreements and debugging that crosses firmware and verifier boundaries. For a hard bug, give the stronger model the expected behavior, minimal input, observed output and last working revision. Ask it for the single experiment that best distinguishes the leading explanations.

Turn that decision into a bounded ticket for DeepSeek or a lighter available model. Specify the files it may edit, the interface, a public fixture and the command that proves the change. Use Claude Free for a short independent review of the protocol, experimental design or draft claims. Bring its findings back as tickets. A student reviews diffs and reproduces results. Use local handoff notes if one of these tools is unavailable.

## Completion standard

Call the host stage ready only when a fresh native build and its tests pass, a second run gives the same reference digest, the verifier rejects invalid/stale records without advancing state, and synthetic output names its origin. Record target firmware as built only when both real FSP projects compile and link. Record a board claim only after a dated physical run. Return the remaining items in dependency order. Work within the pre-hardware boundary even if later dates in the plan describe lab tasks.
