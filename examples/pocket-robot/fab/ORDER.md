# Ordering Pocket robot controller, rev A

> **Do not order yet.** A qualified person has to release this first: Lithium charging: a wrong cell, a damaged one or a wrong charge current can start a fire. Circuit checked before the layout: 13 blocks and their connections, each passed by an independent reviewer who found a planted fault (5 checks for this board, the rest on boards before it).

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
| Via covering | Tented | |
| Confirm production file | Yes | a person looks before it is etched |

Limits used in this design, to compare with JLCPCB's capability page today:

> track/space 0.09 mm (we use 0.127), copper to routed edge 0.2 mm (0.3), via hole spacing 0.2 mm (0.25), hole to track 0.2 mm, hole plating 18 um. Holes under 0.2 mm, or of 0.2 to 0.25 mm with a pad under 0.45 mm, cost more: we use 0.3 / 0.5 mm. Text 1.0 mm high, lines 0.15 mm

## Assembly

Top side. Upload `pocket-robot-bom-jlc.csv` and `pocket-robot-cpl-jlc.csv`.

- 43 order codes, 81 placements: 23 basic, 20 extended. Extended parts add a loading fee each.
- 81 placements were replayed on JLCPCB's own footprints: all land on the right pads.

In their preview, check pin 1 and polarity of these. Nothing to add: all were measured.


Measured, but still worth one look because a mistake here is expensive:

- [ ] J201, Q201, Q202, D201, J301, U301, U401, D401, SW501, U601, U701, D801, U901, J1001, J1002, J1101, J1102, J1201, U1301, D1401

Order five boards and assemble two. The first batch is a test: `BRINGUP.md` has the readings to expect.

Built by boardc 0.1.0 from uncommitted files.
