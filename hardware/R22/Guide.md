# ThermoSeal R22 | Adhesive mounting guide

Face the pipe. X increases to the right and Y toward the back from the front left corner of the base. Z starts at the desk. All dimensions are mm. Colours in Blender show separate parts. Both print projects use a single filament.

## Power bank and USB fit

The 10,000 mAh bank measures 140 × 70 × 20. Place it flat with the indicator face up, USB end on the right, at X32 Y16 on 1 mm removable pads. The locating tabs allow 143 × 72. The bank top is at Z23.4. The rail undersides at Z26.8 leave 3.4 clear. Install the bank before the stands.

The right wall has a single 88 × 41 opening from Y20 to 108 and Z3 to 44 with a 6 mm solid top rail. Both USB-A sockets, the two centre sockets and J8 share it. Test/Port-wall.stl is an optional section. Set the bank on 1 mm pads, 4 from the front cut and 8 inside the outer wall. Check cable seating before fixing the bank. Use removable tape to secure it because the right side is open.

Use the USB-A socket closest to the pipe. Loop a flexible USB-A to Micro-B lead outside the right wall to J8. The reference loop has 128 mm of flexible length plus about 48 mm of plug bodies and extends about 66 mm beyond the wall. Try a 20–25 cm cable with relaxed bends. The rear USB-A socket is an alternative and needs a different loop. Check that the bank keeps supplying power throughout a full demo. Unplug J8 to switch to a laptop.

Test/J8-height.stl reproduces the board wall with a rail at Z29. Add a 3 mm insulating pad, support the board level at Z32 and keep its right edge 4 inside the outside wall and its rear edge 1 beyond the rear cut. The estimated J8 centre is Y93.63 Z34.85. A 20 × 12 plug clears the opening by at least 4.37 sideways with 25.85 below and 3.15 above.

## Assembly order

1. Fit the bank as above. The new base is 180 × 128 × 50. Both printed stands are 25.6 high.
2. Flip both printed stands feet down. Put the crossbars toward the pipe. Place the narrow two-rail stand 08 at X51 Y5 and the three-rail RA6E2 stand 07 at X109 Y5. Use 1 mm removable double-sided tape under all feet. Dry fit before peeling the backing.
3. Connect the radio to PMOD1 and the sensor to PMOD2 as in the photos. Lower the kit together with the main board front left at X91 Y61. Use 3 mm insulating pads on clear underside areas. The main pads are on the three rails at Y76–99. Place a radio pad at X51 Y65 and two narrow sensor edge pads at X68 Y96.5 and Y110.5. These are starting positions. The modeled Wi-Fi and sensor edges are X31 Y59 and X49 Y96. Shift the stand or trim pads to clear solder joints. Adjust pad thickness if the modules sit higher or lower when joined. Never bend a PMOD connector to reach a pad. Leave the sensor and antenna uncovered.
4. Place the 70 × 50 zero PCB at X18 Y5 on the four 6 mm high lands with 2 mm insulating adhesive. The PCB underside is 8 above the deck. The 52 × 32 centre is open. Keep solder clear of the four 7 × 9 lands. No zero PCB screws. Stick the buzzer down by its tabs around X122 Y25 with 2 mm pads. Leave its sound port clear. Route the leads through the 23 × 10 opening behind it or over the deck.
5. The optional OLED area is on the right. The checked envelope is 29 × 29 at X145 Y18 on 3 mm pads with a 26 × 4 wire slot behind it. Feed individual leads through the slot or use the main opening for bulky connectors. The display is omitted from the model. Verify the actual header and board before sticking it down. The four outside screws are only for the removable lid.
6. Fit the lid before adding jumper ends. The large 151 × 63 opening exposes the headers. The central passage widens to 21 at its rear. Keep the 15 mm front notch free for the probe. Allow slack for removal. Fit both pipe saddles at X22 and X155 with the backs against the front wall. Secure the probe near X40.

## Harness

The Rev06 plan uses J2-4 for 3V3, J2-6 for GND, J6-1 for A0, J6-2 for A1 and J4-21 for P104. Check against the tested circuit. J4 may be unpopulated. A bare hole needs a secure termination. The older Rev05 P014 plan differs. The component positions, zero PCB grid, lead paths and colours are visual references only. Check continuity and operation against the team's verified circuit.

## Printing

Use the two 3MF projects separately at 100%. Creality Print 7.3 estimated 5 h 11 min and 139.58 g for plate 1 (base, module stand, pipe, two saddles) and 1 h 34 min and 32.45 g for plate 2 (deck and RA6E2 stand). The saved Ender-3 V3 KE profile uses CR-ABS, 0.4 nozzle and 0.20 layers. Match the actual material. Check the pipe brim. The [seven individual parts](Individual/) are an alternative to the two plate projects. The test parts are separate. No G-code is included.

R22 has no vertical supports in the port opening. The 6 mm top strip bridges 88 mm unsupported. It may sag or fail during printing. Test the full span using Test/Port-wall.stl before committing to the complete base. All other R21 parts are unchanged.

CAD checks cover nominal geometry. The actual connected module offsets, adhesive compression, underside parts, bank, OLED, plug fit, RF and sensor readings have not been physically verified.

[Hirose connector dimensions](https://www.hirose.com/product/p/CL0242-0056-3-30) and [Renesas kit manual](https://www.renesas.com/en/document/mat/qc-bekitpoc2z-manual)
