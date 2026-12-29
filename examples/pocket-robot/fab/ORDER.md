# Ordering Pocket robot controller, rev A

> **Do not order yet.** A qualified person has to release this: Lithium charging: a wrong cell, a damaged one or a wrong charge current can start a fire. The user has to confirm what this board stands or falls with: LEFT MOTOR, RIGHT MOTOR: small gear motor, N20 size, for 3 to 6 V. LEFT MOTOR starts with 0.28 A, and the driver is sure to give 0.286 A: 0.16 V across 0.56 ohm, the lowest corner of its current limit. LiPo 3.7V: one Li-ion or LiPo cell, 1000 to 2400 mAh, with its own protection circuit, plus on the pad printed +. LiPo 3.7V delivers 2 A, and the board takes up to 1.75 A. The whole circuit, 13 blocks and their connections, was checked by an independent reviewer who found a planted fault (3 times over the versions of this board).

## What it was designed for

Read this before the money goes out. Whatever is assumed, nobody has confirmed: compare it with what you will really connect, and say so if it differs.

| Connector | What | In numbers | Who said so |
|---|---|---|---|
| LEFT MOTOR, RIGHT MOTOR | small gear motor, N20 size, for 3 to 6 V. Many N20 windings start with 0.4 to 1.6 A. They turn on this board, but weakly | 0.12 A, 0.28 A at the start, at least 2.4 V | **assumed** |
| LEFT ENC, RIGHT ENC | encoder of that motor, open collector or push-pull. It has to work from 3.3 V, and the wires have to be in the printed order | 0.02 A | **assumed** |
| LiPo 3.7V | one Li-ion or LiPo cell, 1000 to 2400 mAh, with its own protection circuit, plus on the pad printed + | 2 A, 3.2 to 4.2 V | **assumed** |
| USB-C | any USB port or charger | 0.5 A, 4.4 to 5.5 V | given by the standard |
| QWIIC | one distance sensor. A second board with its own 2.2k pull-ups is too much for the bus | 0.1 A | **assumed** |

The last reviewer would have asked you:

- [ ] Which motors exactly, and what is their stall current? The current limit is 0.283 A at its lowest, only 1 % above the assumed 0.28 A, and 0.43 A at its highest. N20 motors of the same size are sold with stall currents from about 0.4 to 1.6 A, and the stronger ones would give only a fraction of their torque.
- [ ] What plugs and which wire order do your motors and encoders have, and will you crimp JST ZH plugs (3-way motor, 4-way encoder)? A ready-made 6-way motor cable does not fit this board.
- [ ] Which cell: capacity, own protection circuit, and which wire is plus in its plug? The board survives a reversed plug but does not work with it. Charging at up to 0.44 A suits 1000 mAh and more.
- [ ] Should the robot also run on USB without a cell, or drive while it charges? The board gets at most 0.475 A then, and the firmware can see neither the cell's voltage nor whether it charges while USB is plugged in.
- [ ] Which Qwiic sensors, and how many on one cable? Many carry their own 2.2k pull-ups; with this board's 2.2k that is 1.1k, just above the 0.97k allowed, so a second such board is too much.

Upload `pocket-robot-revA-gerbers.zip` at jlcpcb.com, then set:

| Field | Value | Why |
|---|---|---|
| Layers | 4 | |
| Dimensions | 76 x 54 mm | the page should read the same from the Gerbers |
| PCB thickness | 1.6 mm | the stackup was calculated for it |
| Outer copper | 1 oz | track widths were calculated for it |
| Specify stackup | JLC04161H-7628 | impedances were solved on this one: another prepreg changes them |
| Min via hole / pad | 0.2 / 0.6 mm | free of charge at this size |
| Surface finish | ENIG | flat pads for the 0.5 mm pitch parts |
| Via covering | Tented | no via stands in a small pad, so filling them would only cost money |
| Confirm production file | Yes | a person looks before it is etched |

Limits used in this design, to compare with JLCPCB's capability page today:

> track/space 0.09 mm (we use 0.127), copper to routed edge 0.2 mm (0.3), via hole spacing 0.2 mm (0.25), hole to track 0.2 mm, hole plating 18 um. Holes under 0.2 mm, or of 0.2 to 0.25 mm with a pad under 0.45 mm, cost more: we use 0.3 / 0.5 mm. Text 1.0 mm high, lines 0.15 mm

## Assembly

Top side. Upload `pocket-robot-bom-jlc.csv` and `pocket-robot-cpl-jlc.csv`.

- 43 order codes, 81 placements: 23 basic, 20 extended. Extended parts add a loading fee each.
- 7 placements were replayed on JLCPCB's own footprints: all land on the right pads.

In their preview, check pin 1 and polarity of these. Nothing to add: all were measured.


Measured, but still worth one look because a mistake here is expensive:

- [ ] J201, Q201, Q202, D201, J301, U301, U401, D401, SW501, U601, U701, D801, U901, J1001, J1002, J1101, J1102, J1201, U1301, D1401

Order five boards and assemble two. The first batch is a test: `BRINGUP.md` has the readings to expect.

Built by boardc 0.1.0 from uncommitted files.
