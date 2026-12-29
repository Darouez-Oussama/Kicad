# Ordering Greenhouse controller, rev A

> **Do not order yet.** The user has to confirm what this board stands or falls with: PUMP: brushed 12 V pump. PUMP starts with 3 A, and the driver is sure to give 3.04 A: the lowest current limit, 1.233 V x 2000 / 665 less 18 %. The whole circuit, 12 blocks and their connections, was checked by an independent reviewer who found a planted fault (2 times over the versions of this board), and what has changed since by 2 more.

## What it was designed for

Read this before the money goes out. Whatever is assumed, nobody has confirmed: compare it with what you will really connect, and say so if it differs.

| Connector | What | In numbers | Who said so |
|---|---|---|---|
| +12V 11.4-12.6V | 12 V adapter with a round 5.5 x 2.1 mm plug, plus in the middle. A smaller one collapses when pump and fan start together. Above 13.4 V the board stays dark, so no battery on a charger | 5 A, 11.4 to 12.6 V | **assumed** |
| PUMP | brushed 12 V pump. A bigger pump needs another adapter and another limit | 1 A, 3 A at the start | **assumed** |
| FAN | 12 V fan with two wires | 0.3 A, 0.6 A at the start | **assumed** |
| SOIL 1, SOIL 2 | capacitive soil probe for 3.3 V, on up to 2 m of cable. Some versions need 5 V, and most come with another plug: put an XH plug on the cable, in the printed order | 0 to 3 V | **assumed** |
| AIR | SHT4x sensor board on a Qwiic cable, away from this board, which warms itself | 0.1 A | **assumed** |
| USB-C | any USB port or charger, for programming | 0.5 A, 4.4 to 5.5 V | given by the standard |

The last reviewer would have asked you:

- [ ] Which adapter exactly: is it regulated, and how many amperes? An unregulated '12 V' adapter gives 15 to 17 V without load, the board then cuts it off and looks dead. An adapter of 1 or 2 A may collapse at each pump start (3 A), which restarts the board again and again.
- [ ] Which pump exactly: running, starting and blocked current? The switch limits at 3.0 to 4.4 A.
- [ ] What limits the damage if the pump is commanded on for too long, for example by a probe that fell out of the soil and reads 'dry', a cut probe cable or an empty tank? Is a tank level switch, a flow signal or a longest running time wanted? The hardware holds the pump off in reset but does not limit how long it runs.
- [ ] Is the box really dry inside? In a greenhouse condensation is likely; should the board be coated, or the box vented?

Upload `greenhouse-revA-gerbers.zip` at jlcpcb.com, then set:

| Field | Value | Why |
|---|---|---|
| Layers | 2 | |
| Dimensions | 84 x 62 mm | the page should read the same from the Gerbers |
| PCB thickness | 1.6 mm | the stackup was calculated for it |
| Outer copper | 1 oz | track widths were calculated for it |
| Min via hole / pad | 0.2 / 0.6 mm | free of charge at this size |
| Surface finish | HASL lead-free | cheapest that solders well at this pitch |
| Via covering | Tented | no via stands in a small pad, so filling them would only cost money |
| Confirm production file | Yes | a person looks before it is etched |

Limits used in this design, to compare with JLCPCB's capability page today:

> track/space 0.10 mm (we use 0.127), copper to routed edge 0.2 mm (0.3), via hole spacing 0.2 mm (0.25), hole to track 0.2 mm, hole plating 18 um. Holes under 0.2 mm, or of 0.2 to 0.25 mm with a pad under 0.45 mm, cost more: we use 0.3 / 0.6 mm. Text 1.0 mm high, lines 0.15 mm

## Assembly

Top side. Upload `greenhouse-bom-jlc.csv` and `greenhouse-cpl-jlc.csv`.

- 39 order codes, 80 placements: 20 basic, 19 extended. Extended parts add a loading fee each.
- 13 placements were replayed on JLCPCB's own footprints: all land on the right pads.

In their preview, check pin 1 and polarity of these. Nothing to add: all were measured.


Measured, but still worth one look because a mistake here is expensive:

- [ ] Q201, Q202, D201, D202, Q203, D203, D204, C201, D301, D302, U401, U501, J601, U601, U701, D701, D702, U801, D801, D802, D901, D1001, D1101, J1201, U1201, D1301

## Solder by hand

Through-hole parts, left out of the assembly files to save the manual-soldering fee. Buy them separately (`greenhouse-solder-by-hand.csv`).

- J201: PJ-102AH (C3096093)
- J701: 1715721 
- J801: 1715721 
- J1001: B3B-XH-A(LF)(SN) (C144394)
- J1101: B3B-XH-A(LF)(SN) (C144394)

Order five boards and assemble two. The first batch is a test: `BRINGUP.md` has the readings to expect.

Built by boardc 0.1.0 from uncommitted files.
