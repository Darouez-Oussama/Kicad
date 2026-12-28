# Ordering CAN sensor node, rev A

> The whole circuit, 11 blocks and their connections, was checked by an independent reviewer who found a planted fault (11 times over the versions of this board), and what has changed since by 1 more.

Upload `stm32g4-sensor-revA-gerbers.zip` at jlcpcb.com, then set:

| Field | Value | Why |
|---|---|---|
| Layers | 2 | |
| Dimensions | 76 x 60 mm | the page should read the same from the Gerbers |
| PCB thickness | 1.6 mm | the stackup was calculated for it |
| Outer copper | 1 oz | track widths were calculated for it |
| Min via hole / pad | 0.3 / 0.6 mm | free of charge at this size |
| Surface finish | HASL lead-free | cheapest that solders well at this pitch |
| Via covering | Tented | |
| Confirm production file | Yes | a person looks before it is etched |

Limits used in this design, to compare with JLCPCB's capability page today:

> track/space 0.10 mm (we use 0.127), copper to routed edge 0.2 mm (0.3), via hole spacing 0.2 mm (0.25), hole to track 0.2 mm, hole plating 18 um. Holes under 0.2 mm, or of 0.2 to 0.25 mm with a pad under 0.45 mm, cost more: we use 0.3 / 0.6 mm. Text 1.0 mm high, lines 0.15 mm

## Assembly

Top side. Upload `stm32g4-sensor-bom-jlc.csv` and `stm32g4-sensor-cpl-jlc.csv`.

- 27 order codes, 57 placements: 11 basic, 16 extended. Extended parts add a loading fee each.
- 59 placements were replayed on JLCPCB's own footprints: all land on the right pads.

In their preview, check pin 1 and polarity of these. Nothing to add: all were measured.


Measured, but still worth one look because a mistake here is expensive:

- [ ] Q201, D201, D202, U301, U401, Y601, D801, D802, D901, D902, U1001, D1001, J1101, D1201, D1202

## Solder by hand

Through-hole parts, left out of the assembly files to save the manual-soldering fee. Buy them separately (`stm32g4-sensor-solder-by-hand.csv`).

- J201: 1715721 
- J701: PZ254V-11-06P (C492405)
- J801: 1715734 
- J901: 1715734 
- J1001: 1715734 
- JP1001: PZ254V-11-02P (C492401)

## Buy as well

Not soldered, so in none of the files.

- [ ] JP1001 (120R): needs a 2.54 mm jumper cap, fitted only on the two boards at the ends of the bus.

Order five boards and assemble two. The first batch is a test: `BRINGUP.md` has the readings to expect.

Built by boardc 0.1.0 from uncommitted files.
