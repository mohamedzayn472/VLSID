# ThermoSeal execution plan

**7 December handoff.** The original design, four-role addendum and earlier dates below are historical planning records. Use the [7 December tracker](thermoseal/docs/MASTER_PROGRESS_TRACKER.md) for the three-person schedule, bench gates and submission exits.

**Schedule update · 3 December 2026.** The kit is in hand. The analog components are expected 7 December. The dated November plan below records the original sequence. Use the [live tracker](README.md) for current dates. Sunday 6 December is the software and bench-preparation handoff. The physical pilot follows receipt, loopback and fixed-resistor checks.

**VLSID 2027 Design Contest · Platform 2 · Team planning draft · 30 November 2026**

ThermoSeal asks whether the self-heating response of an inexpensive thermistor can identify the sensor and reveal early faults. The RA6E2 would control the excitation and sampling in its Secure world, then authenticate each measurement window for a PC verifier. The first experiment should establish whether the thermal signal survives real board noise and remounting. Everything that depends on that signal follows from this result.

### What the team can do first

The team has the BGK-RA6E2 QuickConnect Beginner’s Kit V2.0, thermistors and college lab access. Begin the host verifier, experiment register and board configuration before wiring anything. In parallel, reserve an oscilloscope and label the thermistors. As soon as one divider and the correct connector are available, capture a genuine response and a fixed-resistor control. Avoid spending the first day collecting every accessory.

### Accepted implementation stage

The Design Contest Chairs accepted this project for implementation. Their email sets 21 December 2026 at 11:59 PM for both deliverables: a video showing the proof of concept working on the board and an implementation report. The chairs will send the report template separately and will select six teams to demonstrate at the conference. The email gives no time zone.

The public call still lists a 30 November–3 December video window and a 4 December final submission [1]. Keep the 21 December deadline as the team's working date. Before the early window closes, check the START entry and ask the chairs whether any preliminary upload is due and which time zone applies. Record their answer in the release checklist. The two-page format in the public call applies to the original proposal.

### Submission priority

Film one end-to-end run on the selected board: a real thermistor window, verifier decision, controlled fault and alarm. Add measured identity and isolation results as evidence becomes available. Track each untested commitment from the proposal in the final limitations table. Use the first measured cycle and recovery times to book the eight-device study. Count calibration, reseating and chamber stabilization in the bench budget.

## Work and handoffs by date

Assign an owner for firmware and integration (F), analog hardware and lab bookings (H), measurement and analysis (V), and documentation and submission (D). With two students, pair F with D and H with V. Ask the faculty mentor to review electrical assumptions and submission claims. A short daily handoff should state the latest usable build, raw run and next decision.

| Internal target | Parallel work and exit evidence |
| --- | --- |
| 30 Nov–2 Dec | F and V run the native preflight and freeze the wire format. H inventories parts, records the BGK board revision and books instruments. D checks the early-upload question and tracks the template. Exit with the host test log, part register and board-toolchain status. |
| 3–6 Dec | As parts arrive and the team opens the bench phase, F and H verify board bring-up, the fixed-resistor control, a thermistor response and recovery after reseating. V estimates uncertainty and time per physical attempt. If assembly is delayed, continue offline analysis and record the lost bench capacity. |
| 7–10 Dec | Integrate Secure acquisition and the PC verifier. Check reset, freshness and alarm behavior. Freeze enrollment and thresholds using development sessions. D captures the first uncut on-board video. |
| 11–15 Dec | Use booked lab slots for held-out sensors and temperature two. Collect fault, clean-monitoring and control runs. Preserve raw data, actual trial counts and baseline comparisons. D drafts the report while V regenerates tables. |
| 16–18 Dec | Repeat ambiguous measurements, reconcile denominators and freeze the demonstration build. Record the board POC and incorporate the organizer template when available. Mentor reviews claims. |
| 19–20 Dec | A second teammate checks the video on another device, regenerates one table and verifies the START upload requirements. Aim to upload both items on 20 Dec and retain the receipt. |
| 21 Dec | Contingency for upload or file corrections under the chairs’ 11:59 PM deadline. Verify the time zone and reopen the submitted files. |
| After submission | Archive the exact release. If selected among the six teams, confirm the slot and rehearse the live demonstration for the 2–6 Jan conference. |

These are team targets and depend on bench access. If the thermal pilot fails, retain the control traces, isolate the physical limitation and continue the authenticated acquisition and fault work. Keep the video grounded in what the board actually demonstrates.

## Start before assembly

### First work session

| Owner and task | Deliverable before any sensor is wired |
| --- | --- |
| F · software build | Select board.bgk_ra6e2 and R7FA6E2BB3CFM with compatible Renesas FSP board support and an Arm compiler. Pin versions. Build the vendor example, then matched Secure and Non-secure projects with their generated interface. Save both build logs, linker maps and the board configuration. |
| V · host verifier | Write the frame specification first. Use a public test key and an RFC 4231 vector. Plan checks for valid windows, changed authenticated fields, duplicate sequence, reboot and truncated input. A deterministic host fixture should give the same verdict on two machines. [6] |
| H · feasibility | Read the thermistor part marking or bag label. Record resistance, tolerance, dissipation factor, time constant, supplier and lot. Predict divider voltage, bead power and ADC counts for the proposed drive. Prepare a labeled pin map, a load check and a sheet for recording room temperature. |
| V · analysis | Generate clearly labeled synthetic normal, noisy, drifting and missing-sample fixtures. Use them to check fit, dropout counter and CUSUM arithmetic. Keep fixtures, expected outputs and plots separate from physical measurements. |
| D · documentation | Set up the proposed evidence register, claim matrix, decision log and report outline. Record the proposal version, registered author spelling, kit status, lab bookings and submission fields. Prepare the video shot list before bench time. |

### Interface the team should freeze

For each window, define a version, device ID, persistently increasing boot count, sequence, sample count and timing, challenge identifier or settings, probe flag, raw ADC values, features, decision and fault flags. Specify byte order, lengths, scaling and which bytes are authenticated. HMAC-SHA-256 covers the complete canonical payload. Keep the tag outside it. One public fixture should give identical bytes and tags in firmware and on the PC.

Use a per-device key held by the Secure world and a separately provisioned verifier. Define enrollment, rotation or reset behavior, and where the verifier stores its last accepted boot and sequence. A lab fixture may use a documented disposable key. Live keys and provisioning material stay outside source, exported logs, model prompts and the submission.

The hardware handoff is a stable interface: synthetic and live readers produce the same record schema, with origin explicit in the run manifest. This lets the team develop once and replace only the input when assembly is ready.

## Components and lab bookings

The team already holds the kit and thermistors. Inventory them first. Use the BGK kit manual and the schematic in the RA6E2_MCU_Board folder for connector and net checks. The project BOM covers the incremental sensor circuit and test fixtures.

| When and quantity | Item and selection decision |
| --- | --- |
| In hand · 1 kit | Confirmed BGK-RA6E2, QuickConnect Beginner’s Kit V2.0 (QC-BEKITPOC2Z), MCU R7FA6E2BB3CFM. Photograph the PCB revision and connector orientation during bench setup. [2–4] |
| Thermistors available · target 8 | Assign N01–N08 to eight identical order codes, ideally four from each documented lot. Record actual count, lot and packaging. Keep 1–2 spares if available. If provenance is missing, report “lot unknown” and show the coverage achieved. |
| First bench slot · 1 set | Data-capable Micro-USB B cable, laptop, breadboard, short jumpers, labeled sensor socket or terminal block, one measured precision divider resistor matched near the NTC nominal resistance, plus a spare. Obtain a 3.3 V logic USB–UART adapter if board serial routing requires one. |
| First bench slot · borrow | Digital multimeter, two-channel oscilloscope with suitable probes, leads and an independent ambient thermometer. Log instrument identifiers and ranges. The kit HS4001 module can serve as an ambient cross-check if it fits the connector plan. [2] |
| For the fault tests | One measured fixed resistor near the enrolled nominal value, a resistor decade box or several measured small series resistors, a manual disconnect switch or removable link, labels and a stable fixture. Reserve a temperature-controlled enclosure and reference thermometer for condition two. |
| Conditional extras | If drive or signal quality fails, borrow a suitable 3.3 V rail-to-rail buffer and decoupling parts for an engineer-reviewed alternative. Record changed circuit, limits and unit cost. For timing characterization, reserve lab timing instruments and any approved stimulus fixture only after securing basic bench time. |

Procurement owner records item, exact part number, quantity held/needed, supplier or lab, written lot evidence, INR unit price, tax/shipping, ETA, replacement and test unlocked. Check the lab store before buying. Calculate the per-node add-on cost separately from the reusable kit, borrowed instruments and full evaluation batch. Use receipts for actuals and date any estimates.

## Bench bring up and the thermal decision

### Confirm signals on the board in hand

The RA6E2 LQFP64 lists P014/DA0 for DAC output and P000/AN000 for ADC input. The BGK kit manual shows P014 on PMOD2 in figure 4 and A0/AN000 and D1/P411/TXD0 in figure 2. Check connector orientation, fitted modules, reference, ground and alarm LED assignment against the BGK configuration before wiring. [2–4]

### Estimate the signal before committing the bench

For an ideal divider, bead power is Vdrive² × Rntc / (Rseries + Rntc)². At 3.0 V with two 10 kΩ elements, bead power is about 0.225 mW. At 7 mW/K dissipation, the equilibrium rise is only about 0.032 °C. With a typical B near 3977 K at 25 °C, the midpoint moves roughly 1.1 mV, about 1.4 ideal ADC counts at 3.3 V/12 bits. Pulses shorter than the thermal time constant yield less. These are illustrative estimates for one candidate family. Recalculate for the actual beads and mounting. [4, 5]

RA6E2 amplified DAC specifications include a 5 kΩ minimum resistive load, 50 pF maximum capacitive load and headroom at each rail. Unbuffered output impedance is typically 8.5 kΩ. Evaluate the worst-case total load, probe capacitance, reference, ADC acquisition time and loaded settling before choosing pulse amplitude or the fast sample instant. [4]

### Sequence for the first bench session

1. Run the vendor blinky example using the on-board debugger. Verify UART with known text. Check the passive circuit with power removed, then measure its supply and ADC reference. Compare static divider readings against the DMM using a fixed resistor.

2. Scope the excitation and ADC node together. Measure electrical settling with the fixed resistor, then record heating and cooling with an NTC. Separate the early electrical check from the slow thermal fit. Hold mounting, leads, airflow and ambient steady. Keep proof of timing and raw samples.

3. Proposed pilot gate: repeat at least five cycles, then reseat and repeat. Compare the late-time change with repeatability and fixed-resistor noise. As an initial screen, seek a repeatable thermal excursion above three baseline standard deviations and a stable fit after reseating. Measure recovery time before the next independent trial.

If the excursion fails this screen, check loading, sample averaging, pulse duration, reference stability and fixture contact. Recalculate limits before changing the drive circuit. If signal remains weak, preserve the data and report the resulting identity limit. Continue signed acquisition, dropout detection and secure alarm work independently.

## Firmware and verifier milestones

| Milestone | Design decision and acceptance evidence |
| --- | --- |
| Secure acquisition | Assign DAC, ADC, timer, measurement buffers, excitation state and alarm to Secure code. Review pin configuration, interrupts, event routing and DTC descriptors/targets individually in generated settings. Match to the hardware manual and FSP. Retain configuration export, maps and on-board observations. [4, 7] |
| Boundary and transport | Expose a small CMSE gateway with explicit lengths and checked Non-secure memory ranges. Return completed, authenticated windows. Keep raw working buffers and credentials private. Non-secure code transports the sealed frame over UART. Review normal, invalid-length and out-of-range API inputs using dummy data and expected error handling. |
| Keys and freshness | Use the supported hardware random source in Secure state, an established HMAC-SHA-256 implementation and controlled per-device provisioning. Store the boot counter durably before emitting frames. Plan for interrupted updates and counter exhaustion. On reset or unverifiable state, surface a diagnostic and fail closed. Verify behavior across power cycles and verifier restart. |
| Features and alarms | Implement low-bias baseline resistance, self-heating gain and thermal time constant from a fit to the challenge and measured response. Save fit residuals and quality flags. Compare standardized feature distance against the enrolled template. Run CUSUM on a defined residual and count dropouts. Drive a Secure GPIO alarm and authenticate its status. |
| Enrollment and adaptation | Enroll with known genuine, stable hardware. Save template version, reference condition and per-feature spread, with a documented minimum variance. Initially freeze the template. Enable the proposed slow adaptation only after testing bounded updates on trusted, clean windows. Freeze updates during faults or uncertain identity. |
| Resource and timing budget | The kit manual lists 256 KB code flash, 40 KB SRAM and 4 KB data flash. Bound buffers and stack on both sides, choose sample rate and record length from the pilot, and budget UART throughput including framing. Save linker sizes, dropped-window count, capture jitter and measured end-to-end latency. [2] |

Release test: from a cold boot, the viewer receives a fresh authenticated sensor window and agrees with the device alarm state. A recorded valid packet presented twice is recognized as stale. A changed fault flag fails verification. Show which verdict came from the physical detector and which came from the message verifier.

Use a resource-by-resource permission table and benign vendor-supported conformance checks for isolation. Distinguish configuration review from board-observed enforcement. Treat restricted production debug access as a deployment assumption. Keep the lab kit recoverable and record its actual debug state.

## Measurement plan and honest claims

Use separate sessions for enrollment, threshold selection and final evaluation. Preserve device identity across sessions, log temperature and randomize run order. Keep adjacent windows from one heating cycle in the same split. Set thresholds and exclusions before opening the held-out data. Retain the failures.

| Proposal item | What to measure and how to report it |
| --- | --- |
| Identity · C2/C3 | Eight same-part sensors from two traceable lots, room ambient and one controlled second temperature. At each condition evaluate 8 genuine identities and 8 × 7 = 56 directed cross-presentations per repeat. Use the same enrolled templates for the primary cross-temperature test. Report actual counts, FAR = false accepts / impostor decisions, FRR = false rejects / genuine decisions, score distributions and EER if estimable. Show per-unit and per-temperature results. |
| Physical controls · E1/E2 | E1 is a matched fixed resistor. For E2, score an approved, independently supplied recorded-response fixture against fresh challenge windows. Count physical attempts separately from packet replay and offline file scoring. Proposal target is zero accepts in at least 500 attempts for each condition E1 and E2; record actual attempts, accepts and dependence. |
| Timing limits · E3/E4 | E3 in the proposal calls for a comparison with reactive responses over measured latency. Use mentor-provided, authorized characterization results where available. Record stimulus source, measured latency bins, repetitions and detector outcomes, including the region of overlap. Offline delayed traces can characterize sensitivity only. Mark a missing physical result explicitly. E4, a model-based comparison, is optional. |
| Health · C2 | Run clean monitoring, then measured series-resistance steps and switched dropouts. Mark onset, amplitude, detection and recovery. Compare CUSUM with fixed thresholds on identical traces and report delay, misses and false alarms / clean windows. Proposal target ≤1 false alarm per 1,000 clean windows. Report observed monitoring time as well. |
| Baselines · C1/C2 | B1 uses a comparison build without TrustZone, B2 authenticates data using HMAC alone, B3 uses fixed thresholds. Hold fixtures, traces and conditions constant where applicable. Compare isolation for B1, physical acceptance for B2 and fault delay for B3. Report the measured behavior and identify omitted comparisons. |

Count budget before promising trial totals. At 30 s per independent physical attempt, 1,000 attempts alone take 8 h 20 min before setup or extra recovery. Replace this example with measured cycle time. Zero accepts in 500 independent trials gives a one-sided 95% binomial upper bound of about 0.60%. Reused traces or overlapping windows do not establish 500 independent trials. Report distinct sensors, sessions, cycles and decisions.

## A report can be assembled from each run

### Records the team should create during execution

| Proposed record | Fields and responsibility |
| --- | --- |
| requirements / claims | D maps each of C1–C3, B1–B3, E1–E4, identity, health and delivery to owner, acceptance criterion, source, status and evidence ID. Track planned, simulated, built, board-tested, inconclusive or deferred. Link each published sentence or number to its evidence. |
| hardware / build | H keeps dated wiring diagrams, photos, connector map, actual BOM, lot evidence and deviations. F saves the release ID, secure and non-secure binaries and maps, BSP/FSP/compiler versions, generated configuration, tool instructions and known-good settings. |
| runs / raw | V assigns an immutable run ID. Include date/time/zone, operator, board and sensor ID, lot, fixture, firmware version, temperature, reference instrument, challenge, sample units/rate, test condition, predeclared outcome and raw-file checksum. Append the observed outcome and deviation after acquisition. |
| analysis / figures | Preserve original raw files. Link each figure or table to input run IDs, analysis version, parameters, units, denominators and regeneration command. Record random seeds for synthetic fixtures. Label synthetic, offline replay and board measurements on the figure itself. |
| decisions / status | Every session ends with what was attempted, observation, change, owner, unresolved question and next test. Record rejected hypotheses and scope changes with dates. Use a contribution and AI-assistance log for credits and organizer disclosures. |
| release / submission | D keeps the project summary, current master report, figures, video sources and export, slide material, organizer brief, exact submitted bundle, manifest and receipts. Back up the release and raw evidence to a second team-controlled location. |

### Example of the link a reviewer should be able to follow

Illustrative only: C2 drift detection → test H-03 → run N04-room-sessionB-02 → immutable ADC log + switch timestamp → analysis version → delay table row → report figure. A teammate should be able to reproduce that row from the raw evidence and explain the comparison baseline.

Before closing the lab each day, D selects one claim and a different student follows it back to the original capture. Missing units, unlabeled conditions and missing control traces are easiest to repair while the rig is still assembled.

## Report formats and the demo

| When asked for | Build it from these records |
| --- | --- |
| Weekly or mentor update | One page covering the objective, working hardware/software, one figure, measured result with denominator, blocker, next experiment, owner and date. Include changes from the proposal. |
| Technical report | Use the accepted title and author order. Write abstract, problem and prior work, threat assumptions, contributions, architecture and circuit, implementation, experimental protocol, baselines, results with uncertainty, failure cases, limitations, costs and references. Append reproducibility details and claim matrix if allowed. |
| Short report or abstract | Extract problem, implemented method, strongest verified result with its denominator, and one limitation. Adapt to the organizer’s format. Cite the original proposal separately from the final measured outcomes. |
| Poster or slide deck | Use the system diagram, annotated board photo, timed acquisition trace, one identity plot, one fault comparison and a limitations panel. Use consistent figure IDs and units. Keep backup slides for pin routing, attribution, sample size and cost. |
| Build or handover report | Include versions, dependency list, board photo and wiring, firmware build/flash order, verifier setup, enrollment, public test vector, expected output and recovery steps. Ask a second student to reproduce one run on a clean checkout. |
| Submission bundle | Follow the actual portal manifest. Prepare the final report, demo video or link, source snapshot and reproducibility notes as applicable. Check license/attribution, author spelling, file size and permissions, remove keys, reopen exports and retain proof of upload. |

### A short video that can be recut to the organizer’s limit

Opening 15%: show the board, labeled NTC and the reason a signed ADC reading alone cannot identify the sensor. Next 25%: show the circuit and one live excitation/response trace. Middle 35%: run the genuine sensor and one controlled fault or substitution, with verifier and alarm visible together. Final 25%: show a measured comparison, conditions and the strongest limitation.

Film a continuous bench take plus close-ups. If a thermal cycle is accelerated in editing, show elapsed time and label the edit. State which data are live, previously measured or synthetic. Keep an offline export and a copy of the firmware used in the film. For a conference demo, rehearse a cold start and recovery from a disconnected sensor.

## How to use the four AI tools

Give models bounded work packages. Keep the actual project record in team files so a free-tier limit or a model change cannot trap a decision in one chat. Humans own measurements, wiring, key management, technical claims and the final submission.

| Tool or role | Best use for this project |
| --- | --- |
| Codex · stronger reasoning | Use for architecture, cross-file integration, threat assumptions and difficult debugging. Ask for the smallest discriminating test when the firmware and verifier disagree. Use a lower-cost coding mode for a single reviewed change when available. |
| Antigravity with Gemini Pro | Reserve Pro for comparing data sheets, checking the feasibility calculation, reviewing build partitions and explaining difficult scope captures. If a lighter model is available, give it bounded editor work with an explicit file list and test. |
| Claude Free | Spend limited sessions on independent criticism of the experiment design, report logic and overclaims. Supply the relevant excerpt and evidence summary. Record conclusions locally. Choose the strongest mode actually available to the account for hard reviews. |
| DeepSeek or a lighter available model | Use for routine implementation from approved specifications: CSV import, plotting, fixture generation, report formatting, or small parser changes. Give one task at a time, a public example and an acceptance test. A human reviews the diff before integration. |

### Two handoffs to reuse

Implementation ticket: “Implement the versioned frame decoder against the attached spec. Change only the host decoder and its focused checks. Use the public fixture. Return the diff, command, observed output and remaining assumptions.” Assign it after the protocol owner signs off.

Debug packet: “Build and board revision, expected result, observed result, minimal trace and changes since last good run are attached. Give three ranked hypotheses, the observation that separates them, and the least disruptive next test.” Escalate to a stronger model when a timed bench session stalls, two bounded attempts fail or a change affects attribution, keys, electrical limits or statistics.

One student owns each file or interface at a time. Keep real keys and private organizer correspondence out of shared prompts. Use synthetic examples for code checks. Have another student reproduce critical results and verify model-suggested pin names, part limits and citations against the primary sources.

## Release decisions and references

### What counts as ready

The strongest December release has an identifiable board build, repeatable thermal capture, verified frame and freshness checks, measured fault behavior, held-out identity results and an evidence link for each claim. If only part succeeds, submit the measured subset permitted by the organizer and name the missing test, reason and next measurement. A clean failure result can be a defensible finding.

If two lots cannot be documented, report the actual lot coverage. If temperatures shift identity scores, publish each temperature separately. If the thermal fit cannot separate units, show the overlap and preserve the health results. If isolation is only configured, describe it as a design property pending board validation. If a long run cannot finish, report achieved counts and its actual uncertainty.

For the December evaluation, prioritize these measurements in order: repeatability after reseating and temperature change, held-out eight-unit comparison, long clean and E1/E2 series, then timing characterization. Keep optional E4 last. After any circuit or algorithm change, assign a new revision and repeat affected controls and baselines. Preserve the December archive.

### Project and manufacturer sources

VLSID_Report.pdf, pp. 1–2, defines ThermoSeal, its threat assumptions, evaluation and targets. The July 2026 kit manual, REN_QC-BEKITPOC2Z_MAT_20260724.pdf, pp. 3–6, identifies the BGK and connectors. The RA6E2_MCU_Board folder contains the kit schematic, BOM and CAD files. The RA6E2 hardware manual (62049837_1734507648.pdf) and release-matched FSP documentation support firmware implementation.

- [1. VLSID 2027 Call for Design Contest](https://vlsid.org/call-for-design-contest/)
- [2. Renesas QuickConnect Beginner Kit manual](https://www.renesas.com/en/document/mat/qc-bekitpoc2z-manual)
- [3. Renesas QuickConnect kit examples and board configuration](https://github.com/Renesas-Software-and-Digitalization/qcs_lab/tree/main/UniversityProgram)
- [4. Renesas RA6E2 datasheet, tables 1.16 and 2.40](https://www.renesas.com/en/document/dst/ra6e2-group-datasheet)
- [5. Vishay NTCLE100E3 series datasheet, document 29049](https://www.vishay.com/docs/29049/ntcle100.pdf)
- [6. IETF RFC 4231 HMAC test vectors](https://www.rfc-editor.org/rfc/rfc4231)
- [7. Renesas FSP TrustZone guidance](https://renesas.github.io/fsp/_s_t_a_r_t__d_e_v.html)
- [8. Renesas FSP RA6E2 board support and attribution options](https://renesas.github.io/fsp/group___b_s_p___m_c_u___r_a6_e2.html)

Inputs still pending are the organizer’s implementation report template, deadline time zone, clarification about an early upload, exact NTC part number and lot labels, and actual board revision. The confirmed kit, thermistors and lab access are sufficient to schedule the first work session.


---

## Revised 4-Role Execution Addendum (30 Nov – 10 Dec)

*Updated `2026-11-30` after LED Blinky passed on the `BGK-RA6E2` kit. Assigns one owner per role (`F`, `H`, `V`, `D`) around a single shared board, handles `4–5 Dec` online part lead times, and gates the `6 Dec` pilot on identity separation (not signal existence alone).*

### A. Market checklist (30 Nov — plain-divider pilot & fault tests)

Check the bag/marking of the in-hand thermistors first to confirm nominal $R_{25}$ (assumed `10 kΩ` below; if `4.7 kΩ`, substitute `4.7 kΩ` / `2.7 kΩ`).

| Category | Exact item & rating | Qty | Purpose |
| --- | --- | --- | --- |
| Divider resistors | `10 kΩ`, `1%` metal film, `1/4 W` + `3.3 kΩ`, `1%` metal film, `1/4 W` | `10` each | Matched divider, optimal $R_{\text{NTC}}/3$ drive (`13.3 kΩ > 5 kΩ` DAC load), **`E1` fixed-resistor control**, spares |
| Drift fault steps (`B3`) | `22 Ω`, `47 Ω`, `100 Ω`, `220 Ω`, `470 Ω`, `1%` metal film, `1/4 W` | `5` each | Stepped series resistance (`+0.2%` to `+4.7%` slow drift if lab decade box unavailable) |
| Disconnect / step switch | `4-Way 2.54 mm DIP switch` (or `2×` `SS-12D00` SPDT slide switches) | `2` | Switched dropout (`C2`) + toggling drift steps cleanly on breadboard |
| Breadboard | `830-point` solderless breadboard (+ `400-point` spare) | `2` | Primary test rig + backup |
| Jumpers | `10 cm` Male-to-Male (`40-pin`) + `10 cm` Male-to-Female (`40-pin`) | `1` pack each | Direct fit into female `PMOD2` (`P014/DA0`) & Arduino `J6` (`P000/AN000`); short leads limit stray capacitance |
| Sensor sockets (8 units + swap) | `2-pin 2.54 mm` screw terminal blocks (or machined 2.54 mm socket strip); label two **`S-A`** and **`S-B`** | `4` blocks | Repeatable remounting of `N01–N08` + mandatory **socket-swap check** |
| USB data cable | Data-capable Micro-USB Type-B cable | `1` spare | `J8` J-Link + VCOM UART (confirm data lines, not charge-only) |
| Fridge test (`Temp 2`) | Zip-lock bags (double-bag), silica gel desiccant packs, `1–2 m` twisted 2-core wire | `4` bags, `4` packs, `1–2 m` wire | Bagged NTC + cable inside refrigerator; `BGK-RA6E2` outside; log reference thermometer |

### B. "Order today" online list (arrives 4–5 Dec — order regardless of pilot)

| Item | Primary choice | Alternative choice | Qty | Notes |
| --- | --- | --- | --- | --- |
| 3.3 V Rail-to-Rail Op-Amp (DIP-8) | `MCP6002-E/P` or `MCP6002-I/P` (`1.8–6 V`, dual RRI/O, DIP-8) | `TLV2372IP` or `MCP6022-I/P` (**avoid `LM358`** — clips around `1.8 V` on 3.3 V supply) | `2–3` | Ch A = unity-gain DAC buffer (removes `5 kΩ` DAC load limit); Ch B = differential/bridge amp (`G = 10–15×`) |
| Bridge trim, decoupling & protection | `10 kΩ` multi-turn trimpot (`3296W`) + `0.1 µF` (`104`) & `10 µF` ceramic caps + `1 kΩ` series protection resistor | Fixed `1%` gain resistors (`10 kΩ` / `100 kΩ` for `G = 10×`) + `BAT54S` Schottky clamp to `3.3 V`/`GND` | `2` trimpots, `10` caps | Keeps `P000/AN000` strictly within `0–3.3 V` even on sensor disconnect |
| Low-$\delta$ NTCs / 2nd lot | `HaiWang MF52 4.7K 3600 1%` ($\delta \approx 2\text{ mW/K}$, $\tau \approx 7\text{–}12\text{ s}$) | `HaiWang MF58 4.7K 3435 1%` — *or same part number as in-hand beads from a 2nd supplier for Lot B* | `10` (`8` + `2` spares) | Solves weak `~1.4 LSB` signal & slow `15 s` recovery simultaneously |
| 3.3 V USB–UART *(conditional only)* | `CP2102` 6-pin 3.3 V USB-TTL | `FT232RL` 3.3 V/5 V USB-TTL (jumper set to **3.3 V**) | `1` | `U3` (J-Link OB) already bridges `P411`/`P410` VCOM on `J8`; buy only if VCOM conflicts with debug |

**Electrical assumptions for faculty mentor review before power-on:**
1. **Open-circuit safety:** Power the op-amp strictly from the board `3.3 V` rail (never `5 V`) with a `1 kΩ` series resistor into `P000/AN000` so an open thermistor rails harmlessly inside `[0, 3.3 V]` and triggers `TS_DROPOUT`.
2. **Fridge-temperature bridge saturation:** At `4–8 °C`, NTC resistance roughly doubles (`10 kΩ` → `~25 kΩ`). A fixed DC-coupled Wheatstone bridge with `G = 15×` will saturate at fridge temperature unless using either a **buffered low-$R$ divider** or **per-temperature bridge trim / AC coupling**. Confirm topology with mentor before wiring.
3. **DAC & scope loading:** Plain divider total load must stay `>= 5 kΩ` across all temperatures and capacitive load `<= 50 pF` (use **10×** scope probes, never 1×).
4. **Fridge cable capacitance:** `1 m` cable adds `~50–100 pF`; verify settling time on the scope with cable attached before fixing `settle_us`.

### C. Revised schedule (30 Nov – 10 Dec, parts arriving 4–5 Dec)

| Dates | Board owner | Parallel work (no-board roles active daily) | Exit gate |
| --- | --- | --- | --- |
| **30 Nov – 2 Dec** *(in-hand only)* | **F** | **F:** UART VCOM (`P411`/`P410`), paired Secure+NS FSP `6.6.0` build (`e² studio 2026-07` + `GCC 13.2.1.arm-13-7`, internal `HOCO`, `>= 4 KB` Secure stack), `SSD` `0x08000000` read check, `R_TRNG` + `r_flash_hp` Data Flash `b`, physical DAC/ADC loopback (`P014` <-> `P000`) + `ts_afe_config`. **H:** Market run + online order today; log NTC specs/DMM $R_{25}$; book lab scope/DMM/fridge. **V:** PC serial receiver + unattended `E1`/`E2` loop logger + pilot variance script. **D:** Non-secure `C1` isolation harness + `B1` (no-TZ) project; email chairs; draft shot list. | Paired S+NS `.elf`/`.map`; UART frame on PC; `SSD` key read verified |
| **3 Dec** | **D + F** (AM), **H + F** (PM) | **AM (no NTC needed):** Run `C1` isolation attack test & `B1` no-TZ build; log faults. **PM:** Bench Check 2 (fixed resistor + scope load/settling) & initial 1-NTC trace. | Real `C1`/`B1` logs saved; Bench Check 2 scope trace saved |
| **4–5 Dec** *(online parts arrive)* | **H + F** | Wire `S-A`/`S-B` socket pair + low-$\delta$ NTCs or mentor-approved AFE. Run **Pilot Gate: `>= 3` sensors × `>= 20` cycles each**, with reseating **and** `S-A`/`S-B` socket swap. **V** scores pilot live; **D** logs runs/hashes. | `>= 60` dated pilot cycles with reseat & socket-swap labels |
| **6 Dec** *(Go/No-Go)* | **All 4** | Pass iff between-sensor spread `>` within-sensor spread (reseat + socket swap included). Freeze NTC + AFE; if identity fails, retain controls, report limit, and continue authenticated acquisition + fault/isolation track. | Go/No-Go decision & frozen AFE logged |
| **7–9 Dec** | **F + V** | Integrate TRNG `K` + Data Flash `b` + `LED1` (`P104`) alarm; run **unattended `E1` (`500×`) & `E2` (`500×`) loops**; start `B3` drift/dropout traces. | `500× E1` + `500× E2` logged; alarm & freshness verified |
| **10 Dec** | **All 4** | **Minimum Demo Freeze:** Real NTC window → HMAC verified on PC → replay rejected → injected fault raises `LED1` alarm. Film uncut backup take. | Working on-board PoC demo locked before `11–15 Dec` study |

### D. Firmware prep for drop-in conditioning (zero wire-format / verifier changes)

- Keep `TSW1` (`thermoseal/PROTOCOL_V1.md`) and `thermoseal/host/verifier.py` unchanged.
- Add a Secure-only `ts_afe_config` struct (`mode`, `r_series_ohm`, `v_ref_v`, `amp_gain`, `amp_offset_v`, `drive_low_code`, `drive_high_code`, `oversample_n` default `64`, `settle_us`) so switching from plain divider to op-amp conditioning changes only configuration, not protocol or PC code.
- Implement `oversample_n` averaging inside `io.acquire()`, prepend a low-bias equilibrium block (`drive_low_code`) before high-bias steps to separate ambient drift from self-heating, and add a Secure-triggered unattended burst mode (`0 s` cooldown) for `E1`/`E2` loops.

### E. Key provisioning step-by-step (literal proposal compliance)

- **Primary (recommended if `SSD` read check passes):** Keep `BGK-RA6E2` in **`SSD` (Secure Software Development)** in the lab (never transition to `NSECSD` or `DPL`; treat `DPL` debug lock as the documented deployment assumption). Attribute 4 KB Data Flash (`0x08000000`) as Secure-only (`r_flash_hp`): block 0 stores `[magic | 32-byte K | CRC]`, remaining blocks store wear-leveled boot counter `b`. On first blank boot, Secure code generates `K` with hardware TRNG, writes Data Flash, and scrubs RAM (`ts_crypto_zeroize`). Outside runtime firmware, halt in Secure state via J-Link and dump `K` once into the PC verifier's gitignored local `.key` file (`halt` → `savebin <local_path>.key 0x08000000 0x20` → `go`). Verify via `C1` that Non-secure code and `ts_gw_copy_frame(..., (uint8_t*)0x08000000, ...)` fault / return `TS_GW_ERR_BAD_PTR`.
- **Fallback (if `SSD` blocks J-Link read of `0x08000000`):** Generate `K` on PC (`os.urandom(32)`), program it at `0x08000000` via `J-Flash Lite` alongside the Secure image, and keep TRNG for excitation seeds/nonces. Test the `SSD` read on Day 1 with 32 dummy bytes before choosing fallback.
- **Verified against FSP `6.6.0` headers (`bsp_feature.h`, `R7FA6E2BB3CFM.rzone`, `bsp_security.c`) & `62049837_1734507648.pdf`:** Data Flash uses `r_flash_hp` (`0x08000000`, `4 KB` total, `64 B` erase block, `4 B` write — keep `K` and `b` in separate `64 B` blocks); hardware TRNG uses `R_TRNG` / `HW_SCE_RNG_Read()` via `FSP_IP_TRNG`; `BSP_FEATURE_TZ_HAS_DLM == 0` with runtime IDAU boundaries configured by `R_BSP_SecurityInit()` (`32 KB` Code Flash NS / `8 KB` SRAM NS / `1 KB` NSC & Data Flash NS alignment); and no internal DAC-to-ADC loopback switch (`BSP_FEATURE_DAC_HAS_DAASWCR_INTERNAL_OUTPUT_CONTROL == 0`, physical `P014` <-> `P000` jumper required). Physical `SSD` J-Link read permission at `0x08000000` still requires the Day-1 board check.

### F. Per-person task matrix (30 Nov – 10 Dec) & board slots

| Role | 30 Nov – 2 Dec | 3 Dec | 4–6 Dec | 7–10 Dec |
| --- | --- | --- | --- | --- |
| **F** | **HAS BOARD:** UART VCOM, S+NS FSP build, `SSD` `0x08000000` test, TRNG+`b`, DAC/ADC + `ts_afe_config` | **BOARD (AM w/ D, PM w/ H):** `C1`/`B1` & Bench Check 2 | **BOARD (w/ H):** Pilot firmware/AFE tuning & `6 Dec` Go/No-Go | **BOARD (w/ V):** Secure HMAC + `LED1` alarm + `E1`/`E2` loops; `10 Dec` demo |
| **H** | Market + Robu order today; NTC specs/DMM $R_{25}$; book scope/DMM/fridge; `S-A`/`S-B` jig + mentor AFE review | **BOARD (PM w/ F):** Bench Check 2 fixed resistor + scope | **BOARD (w/ F):** Assemble AFE; `3×20` pilot + reseat + `S-A`↔`S-B` swap | Build 8-sensor harness (`N01–N08`) & drift DIP jig; prep fridge cable |
| **V** | PC serial receiver → `verifier.py` SQLite runner; unattended `E1`/`E2` counter; pilot variance script | Test serial + `E1`/`E2` scripts on synthetic loopback | Score pilot CSVs live; compute reseat & socket-swap spread for `6 Dec` | **BOARD (w/ F):** Run & verify `500× E1` + `500× E2`; cold-boot & replay checks |
| **D** | Write Non-secure `C1` isolation harness + `B1` (no-TZ) project; email chairs; draft shot list | **BOARD (AM w/ F):** Run `C1` & `B1` isolation evidence (no NTC needed) | Update `claims.csv`, `runs.csv`, `components.csv`, `README.md` | Direct & film `10 Dec` uncut PoC video; verify playback on 2nd device |

### G. Cheapest credible `E3` (reactive emulator) side task (after 10 Dec demo only)

- **Owner:** Free teammate after `10 Dec` (`H` or `D`); zero board time before items 1–6 pass.
- **Cheapest build:** Spare **ESP32** (built-in ADC + DAC) or **Arduino/RP2040 + `MCP4725` 12-bit DAC** (`~₹150–350`), sensing `P014` (`DA0`) and driving `P000` (`AN000`) through a `1 kΩ` series resistor (common GND, `0–3.3 V`) across swept delays (`50 µs` to `500 ms`) to find the detection breakdown latency. *(Alternative: `MCP41010` `10 kΩ` SPI digipot for slow-fit spoofing, noting `~75–125 Ω` wiper resistance limits µs injection.)*
- **If unfinished by submission:** Mark physical `E3` as **deferred** in `claims.csv` and the final Limitations table; if adding offline time-shifted sensitivity, label it explicitly as *"offline sensitivity analysis (not physical reactive hardware)"*.

### H. Daily 10-minute handoff template

```markdown
### Daily Handoff — YYYY-MM-DD (HH:MM)
- **Latest working build:** `<git commit / FSP build ID>`
- **Latest raw run:** `<run_id>` | `<path>` | SHA-256 `<first-12-hex>` | Outcome: `<PASS/FAIL + denominator>`
- **Board owner now → next slot:** `<Owner>` until `<time>` → handoff to `<Next Owner>` at `<time>`
- **Done today (F / H / V / D):** F: ... | H: ... | V: ... | D: ...
- **Top blocker & owner:** `<exact issue + single owner>`
- **Next 24h decision / check:** `<single check before next slot>`
```
