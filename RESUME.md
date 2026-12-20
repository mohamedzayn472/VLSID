> **Historical notes.** See the [20 December H021 Rev 2 handoff](H021/README.md) for the current circuit, dashboard and tests. The steps below describe earlier revisions.

# ThermoSeal · VLSID 2027 Design Contest

## R22 enclosure and dashboard · 19 December 2026

The team reports the circuit assembled and undergoing a final recheck. Zero PCB soldering and the printed base fit are pending. The [offline dashboard](rev05/cinema/Cinema.html) now shows R22 in exterior, service and exploded views. Download the HTML and open it locally. The nine H017 recordings remain unchanged. They predate this enclosure.

[Print files and fit checks](hardware/R22/README.md) · [Full-size A4 drawings](hardware/R22/R22-dimensioned-sketch.pdf) · [Dashboard setup](rev05/README.md)

![R22 inspection dashboard](rev05/cinema/Exterior.png)

## Previous handoff · 15 December 2026


**Current decision** — continue the dashboard review and offline H018 integration in parallel. The teammate owns core firmware. Keep the installed H017 Rev 2 P3 fixture unchanged, with N03 in place. The last teammate report says no additional flashing, provisioning, enrollment or circuit modification. Reconfirm that state before any bench work.

## First five minutes on another account

Use a fresh clone. The original desktop checkout has uncommitted work and older files with overlapping names. Preserve it. The public repository can be read without a sign-in. Committing upstream requires a GitHub account with write access or a fork and pull request. A new chat does not inherit old conversations, local files or credentials.

```sh
git clone https://github.com/mohamedzayn472/VLSID.git VLSID-resume
cd VLSID-resume
git status --short --branch
git log -1 --oneline
python rev05/check_recordings.py
```

Use Python 3.10 or newer. Expect 13,500 pairs, 27 phase summaries and 9/9 held-out predictions. Open [Cinema.html](rev05/cinema/Cinema.html) from the clone in Chrome or Edge. GitHub's file viewer shows source. The HTML works offline. Try Service, zoom, Pan, Diagnostics and Tour. Review the [16-second preview](rev05/cinema/Tour.mp4) and [mobile layout](rev05/cinema/Mobile.png).

### Paste into a new Codex session

> Continue ThermoSeal VLSID from the latest main in https://github.com/mohamedzayn472/VLSID. Read RESUME.md, thermoseal/docs/PROJECT_STATUS.md and thermoseal/docs/H018_MIGRATION.md first. Check newer commits and local changes before editing. Run python rev05/check_recordings.py. Work on the Rev05 cinema dashboard, H017 mechanical design and 10-minute presentation. Preserve the 3D enclosure, moderate motion, inspection controls and genuine recorded evidence. The dashboard is a preview awaiting approval. The teammate owns the firmware. Check whether their H018 diff, buffer schematic or new bench runs have arrived. If missing, continue offline review and presentation work. Do not flash, provision, enroll, change the fixture or publish private archives. Keep recorded, simulated and live results distinct. Update this handoff with verified outcomes and the next concrete action before finishing.

## What to do next

| Order | Owner | Next action and completion evidence |
|---|---|---|
| 1 | Dashboard and presentation | Review the [cinematic preview](rev05/cinema/README.md) at the filming resolution. Decide whether to approve it. Check motion, legibility, zoom and the N03 cycle 3 calculation. Keep the earlier [Stage 3A viewer](rev05/stage3a/Preview.html) for fallback. |
| 2 | Firmware teammate | Confirm receipt of the offline package below. Return a reviewable H018 diff, pin and interrupt ownership table, both maps, paired hashes, P3 timing tests, flash writer inventory and rollback proposal. Their reported branch is integration/h018-final-demo. It was absent from origin at this checkpoint. Do not assume it has merged. |
| 3 | Hardware owner | Obtain the exact buffer part, both sides of the fixture, supply, feedback, wiring and dimensions. Compare [the carrier](rev05/stage3a/hardware/Assembly.md) with the working circuit. Test fit on a separate template. Defer soldering, gluing and moving N03 until confirmed. |
| 4 | Verification and bench owners | Plan synchronized DAC, buffer output, calibrated reference, ambient temperature and recovery measurements. Repeat controls after any approved change. Check remounting, socket swaps and independent sessions. Preserve source files and run IDs. No thresholds or enrollment from the nine cycles. |
| 5 | Firmware and PC owners | Agree on a versioned telemetry contract before connecting a live dashboard. Preserve measured A0/A1, commanded DAC, sample index, device time, status, source and validity. Keep ancillary HS4001 readings separate from signed fields unless explicitly authenticated. Test gaps, stale data, USB fallback and radio effects on ADC timing. |
| 6 | Evidence and video | Rehearse the [10-minute script](rev05/stage3a/media/Script.pdf) using [the cinema shot changes](rev05/FILMING.md). Prepare the results table and backups now. Capture fresh authenticated SCI0 data, reject duplicates and demonstrate the physical alarm only after those tests succeed on hardware. Reconcile the report and official submission requirements before uploading. |

The working upload target was 20 December, with 21 December 2026 at 11:59 PM recorded as the working deadline. Verify the organizer's current deadline, time zone, submission format and disclosure rules before relying on that schedule.

## Evidence and limits

- **Board measurements.** H017 Rev 2 P3 used a 4,720 Ω series resistor. P014 drives the existing buffer. P000/A0 reads the buffer output and P001/A1 reads the midpoint. Resistance is 4,720 × A1 / (A0 − A1). The earlier standalone 3V3 divider with a P001 button conflicts with this fixture. Do not use that circuit, image or old Rev05 ZIP for H018.
- **Study.** Three thermistors, three 30-second cycles each. Every cycle contains 1,500 pairs at 20 ms. All 54,000 reported conversion starts completed with zero reported acquisition errors. All nine serial tables matched CSVs. The original archive review checked 101 manifest entries and 99 logged before/after digest comparisons. The public [recordings](rev05/stage3a/runs.json) contain only the labelled timestamps and A0/A1 pairs with summaries. The original fixed-resistor metadata was inherited. Bench notes supplied labels.
- **Inference.** Exclude the first 25 pairs of each 500-pair phase. Mean low values are N01 5,792.38 Ω, N02 4,414.55 Ω and N03 4,273.77 Ω. The [cycle results](rev05/stage3a/results.csv) show 9/9 nearest-centroid classifications using only the low mean with one cycle held out at a time. This is a small closed set of known probes. It establishes no false-accept rate or formal authentication threshold.
- **Outstanding.** No ambient temperature was recorded. Full recovery, high-drive shortfall, N02/N03 baseline drift and noisy returns remain unresolved. The Wi-Fi and HS4001 positions are CAD references. Live wireless telemetry, physical identity performance, final assembly and the integrated signed demo are unverified.
- **Prior milestones.** H.2 and H.3 recovery evidence belongs to deploy-1536. The H017 diagnostic, the December 12 demo build and H018 are distinct. Use the [history](thermoseal/docs/PROJECT_STATUS.md) for earlier gates and [submission coverage](thermoseal/docs/SUBMISSION_COVERAGE.md) for the report.

## H018 boundary and private files

The audited base is [b5e4b35](https://github.com/mohamedzayn472/VLSID/commit/b5e4b357e0aed80ac7cffb1887696ef480ed8d87). The teammate reported passing portable detector, alarm, crypto, gateway and capture tests. The local December 12 Smart Configurator projects rebuilt from a clean package without the private recovery object. Both code images matched. The IRQ, pin, reset, gateway and SRAM checks passed. The 748-byte gap is linker headroom, not a stack watermark. Rev 2 sources compiled separately. No H018 image has been qualified.

Read the [proposed migration](thermoseal/docs/H018_MIGRATION.md). Preserve 255 sampling states and A0/A0/A1/A1, keeping the second reading from each channel. Review the demo's DAC-command versus measured-drive semantics and five-step 2,400-pair schedule separately from the three-phase P3 diagnostic. SCI9 P109/P110 and I²C P100/P101 are proposed. Preserve USB SCI0, timers, DAC, ADC and LED ownership. Keep Pmod 2 pin 10 isolated.

**No board-write approval is recorded.** The signer slots at 0x08000E00–0x08000EFF overlap the legacy logger and violate Rev 2's blank requirement after provisioning. Keep the journal intact. A tested compatible rollback pair and owner approval are required before transition. Never roll back counter history or assume stock Rev 2 will boot after a signer write.

These files remain with the owner. Transfer separately to authorized teammates if needed. Never paste credentials into the next chat. The public dashboard and analysis check do not need them.

| Local artifact | SHA-256 |
|---|---|
| H017_Stage3A_Complete_fh1fyp7l.zip, original Desktop | 01882c87bf5c2b2bad8c1f3b89cbfb2945c7fa0ae8b285c9ee1a47260f6329ab |
| H018-handoff/ThermoSeal-H018-Dec12-Offline.zip, original project | 87518757d42713193fcb18011d757d8f36671d55889c00a6c7c1778cfcfa2855 |
| December 12 matched Secure code only, 32,768 bytes | 63ba7f4e3bfef6426b5cf46957c93da209539207ee545378dd6172c3eef69da9 |
| December 12 matched Non-secure code only, 2,888 bytes | 663895837e5a08611dcb801349b67c2951127b15d194764aa20d0028f13d28a8 |

For authorized target work follow the README inside the private handoff. Run check_manifest.py, verify_pair.py --matched, rebuild.py and check_rev2.py there, in that order. The ZIP contains the managed projects, frozen build inputs, diagnostic comparison sources, ELF/MAP/BIN pair and migration notes. It excludes private recovery objects and memory backups. Keep the ZIP out of this public repository.

## Working on a new machine

[Rev05 development guide](rev05/README.md) covers reproducible builds. Create a fresh feature branch for changes. Preserve current main and the teammate’s branch. Check the actual remote status and the board owner's latest report at every handoff. Update this file, the project ledger and test outcome with each substantive milestone.

