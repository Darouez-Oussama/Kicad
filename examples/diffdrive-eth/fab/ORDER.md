# Ordering Differential drive controller, rev A

> **Do not order yet.** The user has to confirm what this board stands or falls with: LEFT MOTOR, RIGHT MOTOR: brushed 12 V gear motor. LEFT MOTOR and RIGHT MOTOR start together with 3 A, and are sure to get 3.48 A: the overcurrent trip sees both and acts from 3.48 A. The whole circuit, 20 blocks and their connections, was checked by an independent reviewer who found a planted fault (9 times over the versions of this board), and what has changed since by 6 more. The copper was drawn by hand, and nobody but the designer has looked at it as it is now: `boardc review --copper`.

## What it was designed for

Read this before the money goes out. Whatever is assumed, nobody has confirmed: compare it with what you will really connect, and say so if it differs.

| Connector | What | In numbers | Who said so |
|---|---|---|---|
| VMOT 9-12.6V | a battery of three Li-ion cells, or an adapter that stands braking energy | 5 A, 9 to 12.6 V | **assumed** |
| LEFT MOTOR, RIGHT MOTOR | brushed 12 V gear motor. Many motors of this size start with 3 to 6 A. Then the overcurrent trip acts, and the firmware has to start them slowly | 1 A, 1.5 A at the start, at least 5.5 V | **assumed** |
| LEFT ENC, RIGHT ENC | encoder with a 5 V supply, open collector or push-pull | 0.05 A | **assumed** |
| ETHERNET | 10/100 Mbit/s network |  | given by the standard |
| USB-C | any USB port or charger | 0.5 A, 4.4 to 5.5 V | given by the standard |
| SWD | a debug probe with 3.3 V levels |  | given by the standard |

The last reviewer would have asked you:

- [ ] What is the stall current of the real motors, from their datasheet or measured? Only 1.5 A is assumed. Above about 1.8 A per motor a stalled wheel, a hard start or a fast reversal trips the board and stops both motors, and above 2 A the L298N is the wrong bridge.
- [ ] Will the robot reverse or spin on the spot at full speed, and should one overloaded motor stop both? The trip always stops both.
- [ ] Is it a battery or an adapter? If a battery: does the pack have its own undervoltage protection? Nothing on the board disconnects three Li-ion cells below 9 V; firmware can only read VMOT_SENSE. If an adapter: which one, and does it stand braking energy?

Upload `diffdrive-eth-revA-gerbers.zip` at jlcpcb.com, then set:

| Field | Value | Why |
|---|---|---|
| Layers | 4 | |
| Dimensions | 100 x 90 mm | the page should read the same from the Gerbers |
| PCB thickness | 1.6 mm | the stackup was calculated for it |
| Outer copper | 1 oz | track widths were calculated for it |
| Specify stackup | JLC04161H-7628 | impedances were solved on this one: another prepreg changes them |
| Min via hole / pad | 0.3 / 0.5 mm | free of charge at this size |
| Surface finish | ENIG | flat pads for the 0.5 mm pitch parts |
| Via covering | Tented | no via stands in a small pad, so filling them would only cost money |
| Confirm production file | Yes | a person looks before it is etched |

Limits used in this design, to compare with JLCPCB's capability page today:

> track/space 0.09 mm (we use 0.127), copper to routed edge 0.2 mm (0.3), via hole spacing 0.2 mm (0.25), hole to track 0.2 mm, hole plating 18 um. Holes under 0.2 mm, or of 0.2 to 0.25 mm with a pad under 0.45 mm, cost more: we use 0.3 / 0.5 mm. Text 1.0 mm high, lines 0.15 mm

## Assembly

Top side. Upload `diffdrive-eth-bom-jlc.csv` and `diffdrive-eth-cpl-jlc.csv`.

- 68 order codes, 167 placements: 36 basic, 32 extended. Extended parts add a loading fee each.
- 172 placements were replayed on JLCPCB's own footprints: all land on the right pads.

In their preview, check pin 1 and polarity of these. Nothing to add: all were measured.


Measured, but still worth one look because a mistake here is expensive:

- [ ] Q201, Q202, D201, D202, Q203, D203, D204, C201, U301, D401, D402, U501, U601, Y801, J1001, U1001, U1101, Y1201, C1403, U1501, U1502, D1501, D1601, D1602, D1603, D1604, D1701, D1702, D1703, D1704, U1801, D2101, D2102, D2103

## Solder by hand

Through-hole parts, left out of the assembly files to save the manual-soldering fee. Buy them separately (`diffdrive-eth-solder-by-hand.csv`).

- J201: 1715721 
- J901: PZ254V-11-06P (C492405)
- J1301: HR911105A (C12074)
- U1401: L298N (C19922)
- J1601: 1715721 
- J1701: 1715721 
- J1901: B4B-XH-A(LF)(SN) (C144395)
- J2001: B4B-XH-A(LF)(SN) (C144395)

## Buy as well

Not soldered, so in none of the files.

- [ ] U1401 (L298N): needs a heatsink of 7 K/W or better bolted to its tab, which is at GND. The tab is flush with the board edge, so that the heatsink stays outside.

Order five boards and assemble two. The first batch is a test: `BRINGUP.md` has the readings to expect.

Built by boardc 0.1.0 from uncommitted files.
