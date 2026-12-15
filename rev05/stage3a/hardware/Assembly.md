# H017 carrier and enclosure · Rev05 Stage 3A

**Design review only. Keep N03 and the working fixture untouched.** The decoded headers establish the signal path. They do not identify the buffer IC, supply, feedback network, output protection, bypass components or physical connector order. The buffer triangle is a functional block. Obtain a photo of both sides, exact schematic, component markings, supply and measurements from the hardware owner before soldering or powering the replacement. Retain the original topology and reference. No new buffer IC is assumed.

## Connections

Use [the signal drawing](path.svg), [component side](components.svg), [mirrored solder side](solder.svg) and [wire list](nets.csv) together. Use isolated pads on a 70 × 50 mm zero PCB. A1 in a pad coordinate means column A, row 1. The signal named A1 always means AN001. With the PCB face up and its long side horizontal, column A is left and row 1 is at the rear. The first pad centre is 3.25 mm from the left and 3.41 mm from the rear at 2.54 mm pitch. Print SVG at actual size and verify the 50 mm scale mark. Adjust the template if the stock board differs. The solder view flips left to right. Run insulated point-to-point wires. Crossing lines do not join.

| Part | Pads | Function |
|---|---|---|
| J1 keyed harness, 4 contacts on 5.08 mm centres | X5, X7, X9, X11 | P014 DA0, P000 AN000, P001 AN001, common ground respectively |
| BUF signal harness, 3 contacts on 5.08 mm centres | Q4, Q6, Q8 | Existing buffer input, output, reference ground. These are carrier contacts, never assumed IC pin numbers. Preserve original supply separately. |
| Series resistor, axial, 10.16 mm lead spacing | K9 to O9 | Measured 4,720 Ω. K9 faces midpoint and O9 faces drive. Record the actual installed value. |
| Removable two-way terminal, 5.08 mm | D10 and D12 | NTC between A1 and ground |
| Individual insulated test loops | H13, M13, R13 | Ground, A1 midpoint, A0 after buffer respectively |

Use J4 pin 12 for P014, J6 pin 1 for P000 and J6 pin 2 for P001 per H017. Confirm orientation at the board. P014 also appears on Pmod 2 pin 10. Keep that pin isolated from expansion wiring. The older Rev05 3V3 divider, button on P001 and test shunt are absent here. Do not combine those drawings or the old standalone image with this fixture.

Unpowered and disconnected from the MCU and buffer, check each of the ten wire links individually, with no shorts across different nets. With NTC removed expect the series resistance between A0 and A1, and no short to ground. Verify that P014 reaches the input only. The buffer output must never be tied to P014 or to a supply. Test the detached fixture with a known load and repeat the H017 controls before transferring any probe. Photograph both sides and record the new assembly revision. Do not reuse the Stage 3A baselines as acceptance limits for the new layout.

## Mechanical fit

Print all six STL designs in [Print-mm](Print-mm) at 100% mm scale. Print two each of 03 and 04 and one each of the remaining designs. The chassis is 201 × 177 × 53 mm. Print the lid face down, then rotate 180° about X to install. Inspect support for the side opening and tie bridges. The printed shell is a dry demonstration model.

- The front-left corner is the origin. X increases right and Y towards the rear. Fit the carrier over X 14–84, Y 38–88. Drill clearance holes 3.2 mm diameter at (4,4), (66,4), (4,46), (66,46) mm measured from the top left of the board. Check unused copper clearance. Four pilot posts reach Z 12 mm.
- The removable 38 × 46 mm buffer deck starts at X 90, Y 41, Z 10 mm. The deck includes four strap slots and four corner holes. Use insulating pads. The available buffer footprint is unconfirmed. Test with a paper template first. Keep the lid off while probing. The three sight holes show ground, A1 and A0 from left to right. Use eight M3 nylon fasteners of suitable depth for the two assemblies, with tapped posts or inserts sized to the actual print. Pilot diameter is 2.46 mm. Check engagement on scrap first.
- Mount the RA6E2 rear right with USB facing the opening. Keep the HS4001 near the rear left vent and DA16600 by the front right edge with antenna clearance. The two modules, cable routing, LED position and existing MCU outlines are fit references. Leave wiring disconnected until the firmware owner confirms expansion routing, power budget and peripheral ownership. These modules provided no Stage 3A data.
- Keep the dry pipe, supports and sleeve from Rev04. Support centres are 64.5 and 155.5 mm from the left edge. Test fit before bonding. A future pipe mount changes thermal coupling. Record it as a new condition and repeat characterization.
- In the Blender file, inspect frames 1, 100 and 180 for the closed, service and exploded views. The unpopulated white deck is intentional. It represents the pending buffer fit check. The electronics and unshown cables are illustrative.

## Verification after the move

Retain the original setup for comparison. Check buffer input/output headroom with synchronized measurements, reference voltage, phase timing, load and ground. Confirm the three 500-pair phases and compare raw A0 and A1 traces against a control run. Collect ambient temperature, recovery intervals, multiple remounts and radio-off versus radio-on traces. Keep new records separate. Firmware and board programming belong to the integration owner.
