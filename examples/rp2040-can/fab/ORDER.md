# Ordering RP2040 USB-CAN adapter, rev A

> Reviewed by 2 independent reviewers on exactly this design, after 12 reviews in all. Each found the planted fault and nothing else that matters. No reviewer could check 1715734: compare these with a datasheet or the part itself.

Upload `rp2040-can-revA-gerbers.zip` at jlcpcb.com, then set:

| Field | Value | Why |
|---|---|---|
| Layers | 4 | |
| Dimensions | 62 x 40 mm | the page should read the same from the Gerbers |
| PCB thickness | 1.6 mm | the stackup was calculated for it |
| Outer copper | 1 oz | track widths were calculated for it |
| Specify stackup | JLC04161H-7628 | impedances were solved on this one: another prepreg changes them |
| Min via hole / pad | 0.3 / 0.5 mm | free of charge at this size |
| Surface finish | ENIG | flat pads for the 0.5 mm pitch parts |
| Via covering | Tented | |
| Confirm production file | Yes | a person looks before it is etched |

Limits used in this design, to compare with JLCPCB's capability page today:

> track/space 0.09 mm (we use 0.127), copper to routed edge 0.2 mm (0.3), via hole spacing 0.2 mm (0.25), hole to track 0.2 mm, hole plating 18 um. Holes under 0.2 mm, or of 0.2 to 0.25 mm with a pad under 0.45 mm, cost more: we use 0.3 / 0.5 mm. Text 1.0 mm high, lines 0.15 mm

## Assembly

Top side. Upload `rp2040-can-bom-jlc.csv` and `rp2040-can-cpl-jlc.csv`.

- 20 order codes, 43 placements: 8 basic, 12 extended. Extended parts add a loading fee each.
- 45 placements were replayed on JLCPCB's own footprints: all land on the right pads.

In their preview, check pin 1 and polarity of these. Nothing to add: all were measured.


Measured, but still worth one look because a mistake here is expensive:

- [ ] U201, U301, U401, Y501, J601, U601, U701, D701, D801, D802

## Solder by hand

Through-hole parts, left out of the assembly files to save the manual-soldering fee. Buy them separately (`rp2040-can-solder-by-hand.csv`).

- J501: PZ254V-11-03P (C2937625)
- J701: 1715734 
- JP701: PZ254V-11-02P (C492401)

## Buy as well

Not soldered, so in none of the files.

- [ ] JP701 (120R): needs a 2.54 mm jumper cap, fitted only on the two boards at the ends of the bus.

Order five boards and assemble two. The first batch is a test: `BRINGUP.md` has the readings to expect.

Built by boardc 0.1.0 from uncommitted files.
