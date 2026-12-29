# Ordering ESP32-S3 RS-485 gateway, rev A

> The whole circuit, 8 blocks and their connections, was checked by an independent reviewer who found a planted fault (12 times over the versions of this board), and what has changed since by 3 more.

## What it was designed for

Read this before the money goes out. Whatever is assumed, nobody has confirmed: compare it with what you will really connect, and say so if it differs.

| Connector | What | In numbers | Who said so |
|---|---|---|---|
| VIN 9-14.5V | 12 V adapter, never 24 V. 24 V is usual beside RS-485, and it would blow the fuse and the surge clamp | 1 A, 9 to 14.5 V | **assumed** |
| RS-485 | a half-duplex RS-485 bus with other devices, on the same ground |  | given by the standard |
| USB-C | any USB port or charger | 0.5 A, 4.4 to 5.5 V | given by the standard |
| QWIIC | sensor boards on one short Qwiic cable. Each brings its own pull-ups: one or two boards, not five | 0.1 A | **assumed** |

The last reviewer would have asked you:

- [ ] Which adapter exactly will be used, and can another one be plugged in: 15, 16, 18, 19 or 24 V? The board runs to about 15.7 V for certain, is cut off above 18.3 V for certain, and between the two it depends on the individual board.
- [ ] Does the 12 V come from an isolated wall adapter, or from the same supply that feeds the other devices on the RS-485 bus? With a shared ground, reversed VIN wires short that supply through the board's GND, the RS-485 GND wire and USB, and F201 is not in that path.
- [ ] How long are the bus and the cables, and what baud rate is needed? The transceiver has fast edges, which limits the branches.

Upload `esp32s3-rs485-revA-gerbers.zip` at jlcpcb.com, then set:

| Field | Value | Why |
|---|---|---|
| Layers | 2 | |
| Dimensions | 78 x 58 mm | the page should read the same from the Gerbers |
| PCB thickness | 1.6 mm | the stackup was calculated for it |
| Outer copper | 1 oz | track widths were calculated for it |
| Min via hole / pad | 0.2 / 0.6 mm | free of charge at this size |
| Surface finish | HASL lead-free | cheapest that solders well at this pitch |
| Via covering | Tented | no via stands in a small pad, so filling them would only cost money |
| Confirm production file | Yes | a person looks before it is etched |

Limits used in this design, to compare with JLCPCB's capability page today:

> track/space 0.10 mm (we use 0.127), copper to routed edge 0.2 mm (0.3), via hole spacing 0.2 mm (0.25), hole to track 0.2 mm, hole plating 18 um. Holes under 0.2 mm, or of 0.2 to 0.25 mm with a pad under 0.45 mm, cost more: we use 0.3 / 0.6 mm. Text 1.0 mm high, lines 0.15 mm

## Assembly

Top side. Upload `esp32s3-rs485-bom-jlc.csv` and `esp32s3-rs485-cpl-jlc.csv`.

- 32 order codes, 51 placements: 15 basic, 17 extended. Extended parts add a loading fee each.
- 5 placements were replayed on JLCPCB's own footprints: all land on the right pads.

In their preview, check pin 1 and polarity of these. Nothing to add: all were measured.


Measured, but still worth one look because a mistake here is expensive:

- [ ] Q201, Q202, D201, D202, Q203, D203, D204, D301, D302, U401, U501, J601, U601, U701, D701, J801, D901, D902

## Solder by hand

Through-hole parts, left out of the assembly files to save the manual-soldering fee. Buy them separately (`esp32s3-rs485-solder-by-hand.csv`).

- J201: 1715721 
- J701: 1715734 
- JP701: PZ254V-11-02P (C492401)

## Buy as well

Not soldered, so in none of the files.

- [ ] JP701 (120R): needs a 2.54 mm jumper cap, fitted only on the two boards at the ends of the bus.

Order five boards and assemble two. The first batch is a test: `BRINGUP.md` has the readings to expect.

Built by boardc 0.1.0 from uncommitted files.
