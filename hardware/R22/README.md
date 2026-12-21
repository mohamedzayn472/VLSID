# ThermoSeal R22

[21 December · Soldered zero PCB tests and outstanding checks](../../docs/zero-pcb.md)

[Project overview](../../README.md) Â· [Contest report](../../H021/ThermoSeal-433.pdf) Â· [H021 results](../../docs/README.md)

The views below are design renders. The team tested the electronics on a breadboard.

![R22 enclosure concept](Product.png)

The 180 Ã— 128 Ã— 50 mm base holds a 140 Ã— 70 Ã— 20 mm power bank beneath two stands. Both PMOD modules attach directly to the RA6E2. The adhesive deck carries the 70 Ã— 50 mm zero PCB and buzzer, with space for an optional OLED.

![Component layout](Placement.png)

## Print one of each

[Seven individual STLs](Individual/) include both identical saddles in their flat printing orientation. Print at 100% in mm. On three printers, start the base on one, the upright 174 mm pipe with a brim on another, and the deck, stands and saddles on the third if the bed allows. Slice each job for the actual printer and material. For two printers, combine the pipe and small parts with the deck if they fit.

Alternatively use [Plate 1](R22-Plate-1.3mf) and [Plate 2](R22-Plate-2.3mf) once each. The original Ender-3 V3 KE estimates total 6 h 45 min on one printer. The two workflows produce the same set.

**Check the bridge first.** The 88 Ã— 41 mm continuous opening has a 6 mm top strip with no vertical supports. Print the [wall sample](Test/Port-wall.stl) to check sag and the [J8 gauge](Test/J8-height.stl) to check plug height.

## Verification status

[CAD checks](checks.txt) passed for the nominal bank, board positions, jumper access and plug paths. The base print report is pending. Confirm the attached PMOD offsets, real plugs, adhesive thickness, solder clearance and sensor readings before final assembly. The project moved from a separate tray to an internal bank, then to direct PMOD mounting, raised rails and the continuous side opening. The circuit recheck and zero PCB soldering are separate milestones.

[Assembly guide](Guide.md) Â· [Full-size templates](R22-dimensioned-sketch.pdf) Â· [Blender model](ThermoSeal-R22.blend) Â· [Stand layout](Under-boards.png)
