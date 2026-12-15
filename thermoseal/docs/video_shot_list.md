# ThermoSeal On-Board PoC Video Shot List

**15 December 2026.** See [the current checkpoint and task order](../../RESUME.md) before using the earlier material below. H017 Stage 3A is complete. H018 remains offline. Do not follow an older board sequence as current authorization.

Use the [submission coverage plan](SUBMISSION_COVERAGE.md) to map each shot to the report and evidence register. Show one representative run and its measured aggregate separately; mark incomplete tests rather than staging a pass.

**Current exhibit and test scope:** see [Demo and offline E2 resume guide](DEMO_AND_E2_RESUME.md). Film the cutaway motor as the application context, show the real MF52 at the opening, and keep the board’s LED1 visible through the measured sight opening or with the tray accessible. The Blender animation is a rehearsal, not a submitted hardware result. Show archived Gate 4/5 separately from the sensor take. Physical E2/E3 do not block the minimum cut; any E2 software result must be labelled offline and kept separate from USB packet replay.

**Targets:**
- **Minimum demo cut:** Uncut single-take backup showing live NTC window → PC authentication/freshness check passes → replay REJECT → fault → Secure `LED1` (`P104`) alarm.
- **16–18 Dec Submission Cut:** Tight edit following the 15% / 25% / 35% / 25% structure from `ThermoSeal_Execution_Plan.md`, adaptable to the organizers' final duration limit.

---

## Pre-Shoot Bench Checklist (Before Pressing Record)

- [ ] Place a printed/written card visible in frame with: **Firmware Build ID**, **Run ID**, **NTC Part/Lot**, and **Date**.
- [ ] Confirm **zero real device keys** or personal credentials are visible on the laptop screen, terminal, or code editor.
- [ ] Put both the `BGK-RA6E2` board (with `LED1` clearly visible) and the PC verifier terminal in the same continuous frame (or picture-in-picture synchronized to the uncut take).
- [ ] Verify the board runs from a **cold boot** (confirm a genuine cold start separately; do not assume a reset-pin pulse is cold) and recovers cleanly after reconnecting a disconnected sensor.

---

## Shot-by-Shot Plan

| Segment (% Time) | Visuals on Camera | On-Screen / Spoken Points | Source Evidence / Label |
| --- | --- | --- | --- |
| **1. Problem & Hardware Intro (`15%`)** | Close-up of `BGK-RA6E2` (`QC-BEKITPOC2Z`), labeled NTC (`N01`), and `10 kΩ` / `4.7 kΩ` fixed resistor. | Why a signed ADC reading alone cannot stop physical sensor swapping/spoofing, and how self-heating ties identity + drift into one physical signature. | Board photo + label |
| **2. Architecture & Live Excitation Trace (`25%`)** | System block overlay (`Secure` DAC/ADC/GPT/TRNG/HMAC/LED1 vs. `Non-secure` UART), breadboard/socket (`S-A`), and oscilloscope showing `P014` (`DA0`) random bias steps + `P000` (`AN000`) response. | Show TrustZone owns the excitation/sense path; show low-bias baseline vs. high-bias self-heating excursion and `ts_afe_config` oversampling. | Bench Check 2/3 scope trace (labeled `board-measured`) |
| **3. Live End-to-End Demo & Faults (`35%` — Uncut Take)** | Single continuous shot of: **(a)** Cold boot + valid NTC window → PC `verifier.py` returns valid JSON (show origin, boot, sequence and actual flags; verify the healthy `LED1` OFF baseline); **(b)** Re-present same packet → PC prints `Rejected: stale boot or sequence`; **(c)** Flip disconnect switch (`dropout`) or use a separately validated physical control → **Secure `LED1` (`P104`) turns ON** and, if emitted, PC shows the signed fault flag (`dropout` / `poor_fit` / `identity_mismatch`). | Explicitly point out which verdict came from the **on-chip Secure detector (`LED1` + signed flags)** vs. the **PC freshness/HMAC verifier**. If thermal cycle is sped up in the final edit, display elapsed wall-clock timer and label `2×` / `4×` speed. | Live uncut board run (`run_id` logged in `runs.csv`) |
| **4. Quantitative Results & Limitations (`25%`)** | Clean summary slides/plots: **(a)** 8-unit FAR/FRR/EER across room + fridge (`Temp 2`), **(b)** actual `E1` and physical `E2` accept counts / attempts if measured (offline E2 as a separate labelled result), **(c)** CUSUM vs. fixed-threshold (`B3`) drift detection delay, **(d)** `C1` vs. `B1` TrustZone isolation log, **(e)** Honest Limitations & Cost panel. | State exact denominators (`genuine/impostor`, `attempts`, `clean windows`), label every plot (`board-measured` vs. `offline`), and explicitly state any deferred item (e.g., `E3` if unfinished). | `controls` / physical `runs.csv` + `claims.csv` |

---

## Post-Shoot Verification (`19–20 Dec`)

- [ ] Second teammate opens and plays the exported `.mp4` on a **different laptop/phone** (check audio sync and text readability at 1080p/720p).
- [ ] Verify video duration, file size, and filename match the official organizer manifest.
- [ ] Archive raw uncut take, edited export, exact firmware `.elf`/`.srec`, and `runs.csv` snapshot in a second team-controlled backup folder.
