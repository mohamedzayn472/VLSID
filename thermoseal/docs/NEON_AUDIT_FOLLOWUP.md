# Neon audit follow-up

Reviewed against `origin/main` at `bc4575f`, the isolated demo and provisioner through `cc9d952`, and the legacy IDE checkout where cited. The portable fixes are in the `codex/thermoseal-final-demo` worktree. The board, installed firmware, protected storage and original archives were left for the bench team.

## Repository and branch findings

- **1.1** The local `main` checkout is 31 commits behind and has edited and untracked files. The isolated demo worktree already starts from the audited `origin/main` and is the working copy for these fixes. The local checkout needs an owner-approved reconciliation of its changes before a fast-forward.
- **1.2** The authentication branch contains enrollment helpers alongside a different prototype and rehearsal fixtures. Retain it as reference. The current demo already has an enrollment-header path and this change adds a capture-to-feature CSV export. The branch's fitter inputs, record formats and parameter defaults need comparison against the integrated build before taking its profile generator.
- **1.3–1.4** Added ignore rules for verification outputs and known local evidence/CAD directories. The audited `origin/main` tree contains no tracked `.pyc`, so there was no cache file to untrack. Replaced the cited workstation-specific compiler paths.

## Board firmware and configuration

- **2.1** The legacy 1 KiB configuration is real. The revised isolated demo uses 8 KiB Secure SRAM, 1 KiB Flash NSC at `0x00007C00` and a 4,096-byte Secure stack plus its seal. The active acquisition/signing watermark remains open. Recovery watermarks belong to their older build and path.
- **2.2** Block 0 holds the legacy test word and blocks 56–59 overlap the older logger's range. The isolated demo places A/B keys and boot records in blocks 56–59 and excludes legacy persistent writers. Its temporary provisioner only writes blank A slots and compares every protected byte. On-board slot review and migration approval precede provisioning. The original Addendum E layout and TRNG genesis remain plan deviations.
- **2.3–2.5** H‑017 already exercised the isolated Secure ADC/DAC/GPT and Non-Secure SCI0 path for the fixture-disconnected run. The Secure pin initialization and exception handler assert LED1 in the revised demo. Full clock and peripheral attribution, TRNG ownership, physical LED transitions and the fitted-board acquisition and alarm remain pending. The [isolated e² studio project](../demo/E2STUDIO.md) builds both images. On December 12 both managed Smart Configurator projects regenerated and clean-built with the revised alarm logic. Project-owned vector sources provide the four interrupt slots.
- **2.6–2.9** The revised demo classifies all SecureFault causes, invalidates a failed retained binding and prepares reset flags after saving and consuming the current snapshot. Its SecureFault and reset policies passed native tests. Requalify cold, external and software resets on hardware. The legacy isolation harness still needs linker-derived target addresses for its next recovery qualification.
- **2.10–2.11** The isolated CDT project omits the legacy debugger launches. Update the remaining launch settings and old logger comments/reset-test inputs as part of the legacy recovery-project migration.

## Verifier, portable firmware and protocol

- **3.1–3.2** Intake requires an explicit expected device. The authenticated challenge is checked before freshness is advanced. Identity-rejected windows are excluded on ingest and corrected in existing verifier databases by the schema migration.
- **3.3** PC replay evidence is labeled as an identical-packet rejection. Physical recorded-response E2 remains unrun. The unattended simulator runner's boot-state and resume behavior remains open.
- **3.4** A missing isolation probe or target now reports `NOT_RUN`, and incomplete coverage fails the host isolation check.
- **3.5** CLI and GUI capture the run, sensor, socket, session and reseat labels. The identity exporter converts verifier milli-units and applies explicit session splits. The plan's complete AFE configuration and oversampling remain hardware work after the buffered control.
- **3.6–3.11** Corrected TSW1 length and dropout documentation, preserved completed records when a later transport record is malformed, selected binary framing for board serial, aligned the alarm-clear contract, exposed tag/measurement/capture-alarm outcomes, and excluded synthetic data from board-mode defaults. Removed the stale dry-run exception reference, made the schema migration transactional, preserved cycle zero, and required the native C analysis library for signed simulation.

## Evidence and submission

- **4.1, 4.8** The BGK schematic and manual support the A0/AN000 and A1/AN001 labels. The bench sheet uses the BGK connector references and marks ADC sampling timing as source-derived pending target readback. The revision 2 package and analysis inputs are local team artifacts. [Renesas kit manual](https://www.renesas.com/en/document/mat/qc-bekitpoc2z-manual)
- **4.2–4.4** Added Gate 6 and matched the eight board/simulation archive paths to their recorded SHA-256 digests. The `local-archive/` prefix in the run register resolves under the team's validation archive. Added the scoped Gate 4 isolation result to the report and found byte-matching immutable copies for the historical Secure ELF and map. The old detector scripts referenced by the runbook are local handoff prerequisites.
- **4.5** Organizer confirmation still needs the team's follow-up on time zone, submission stages, report template and video limit. The existing [organizer questions](chairs_clarification_email.md) are the draft and record for the reply.
- **4.6–4.9** Updated the component register, clarified NTC provenance and stack scope, recorded 665 observations and five fixtures for the alarm dry run, and corrected the toolchain and H‑017 status references. Full physical evaluation is still tracked in the submission plan.

## Verification

The December 12 portable preflight, 13 PC tests including the unattended simulation, and the simulated end-to-end demo passed. All 11 run-register hashes were compared with their recorded files. The revised paired ARM image linked successfully in `C:/workspace/neon-audit-20261211-thermoseal/demo-build`. Record its image digests and use its own symbol lists for checkout.

The programmed H‑017 build is the baseline for the buffered fixed-resistor run. After the buffered evidence passes, use the [provisioning procedure](../demo/PROVISIONING.md) and [demo bench run card](../demo/BENCH_RUN_CARD.md) for live qualification.
