# Reviews of CAN sensor node, revision A

**Review 5 found 1 real problems. They were fixed, and nobody has looked since. 2 more clean reviews needed.**

Made by `boardc review`. Every review was done by an agent that had not seen the design conversation or the other reviews. One fault was planted in each
pack: a reviewer who misses it is replaced.

## Review 1, 2026-12-26

Planted: U1001: CAN_L and CAN_RS exchanged on pins 6 and 8. Found: "CANL and Rs of the CAN transceiver are swapped: pin 6 (CANL) goes to net CAN_RS with R1001 10k to GND, and pin 8 (Rs, the mode input) goes to net CAN_L, the bus terminal and the termination resistor."

Made under the first rules, which did not ask for every part. It does not count any more.

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 1.1 | U401.10, U401.11, U401.16, U401.25, R801, R803, R901, R903, J801, J901 | dead | The four inputs do not survive 30 V within the ratings of the MCU: there is only a 22k/10k divider and no clamp, so 30 V tries to put 9.4 V on ADC pins rated 4.0 V (PA2, PA3, PB0) and 7.3 V (PB11). | 30 V x 10k / 32k = 9.375 V. DS12589 Rev 6 p. 52-54: PA2, PA3, PB0 are TT_a, PB11 is FT_a. Table 14 p. 69: TT_xx maximum 4.0 V, FT_xxx maximum min(VDD, VDDA) + 4.0 V = 7.3 V, or 4.0 V with the board off. Table 15 p. 70: injected current on FT and TT pins is -5/0 mA, and note 3 says positive injection is not possible on these I/Os. CALCULATIONS.md allows 1.2 mA against '5 mA injected current per pin, so no clamp diode is needed'; that 5 mA is only for negative current, the positive limit is 0. The 4.0 V limit is reached at 12.8 V on the terminal, so a 14.5 V supply wire on an input (4.53 V at the pin) is already outside. | **fixed**: BAT54S from each converter pin to GND and +3V3: 3.77 V at most, 4.0 V allowed (DS12589 table 14). The wrong calculation is replaced. |
| 1.2 | R1002, J1001 | degraded | The 120 ohm termination is always connected: there is no jumper, switch or solder bridge, so the node is only correct at one of the two ends of a bus. | R1002 is directly across CAN_H and CAN_L (DESIGN.md two-pin parts, schematic.pdf page 6). Three such nodes load the bus with 40 ohm, four with 30 ohm; high-speed CAN uses two terminations, 60 ohm. Medium because the request does not say where on the bus the node sits. | **fixed**: The 120 ohm resistor is now switched on by a jumper. |
| 1.3 | SW502, U401.45, U401.33, U401.34, U401.10, U401.11 | untidy | The BOOT button leads nowhere: the note says the ROM bootloader answers on USB and UART, but none of its ports can be reached on this board. | AN2606 Rev 71 p. 279-281, Table 116: USB DFU is on PA11/PA12, wired here to the CAN transceiver and there is no USB connector; USART1 PA9/PA10 is not connected; USART2 PA2/PA3 is AIN3/AIN1 behind 22k/10k, where a 3.3 V serial signal arrives as 1.0 V; USART3 PC10/PC11 is not on LQFP48; the listed I2C and SPI pins are not brought out as a port either. FDCAN is not in the table. | **fixed**: BOOT button removed on this board, and the note says SWD only. |
| 1.4 | SW501, SW502, C304, C407, R904 | untidy | The silkscreen does not say which button is RESET and which is BOOT, and several references are printed beside the wrong part. | top.png: only 'SW501' and 'SW502' are printed. 'C304' is printed next to R1202 at (45.5, 24.4), while C304 is at (47.7, 29.0). 'C407' is printed under R904 at (27.7, 30.8), while C407 is at (34.3, 30.7). R1002, R1202, C301, C305, C401, C402, C405, C406, C408, C801, C802, C901 and C902 have no reference. | **fixed**: Buttons and lights are printed with their function. A reference is printed only where no other part is nearer. |

Not checked: SN65HVD230 datasheet PDF: ti.com is blocked here. The pinout and the Rs modes come from web search results. The absolute maximum of Rs and the state of an open D input were not read; AO4407A datasheet: aosmd.com is blocked. SO-8 pin order 1-3 S, 4 G, 5-8 D and Vgs +-25 V are from memory; YXC crystal, KENTO LED, Changjiang inductor, C&K button, Ruilon TVS, hongjiacheng zener and Littelfuse datasheets were not opened: ESR, forward voltage, saturation current and button pin pairing are assumed. The TVS and zener were checked against the Diodes parts with the same type number; ISO 11898-2 was not opened: the 60 ohm bus load is general knowledge; ERC, DRC, voltage drop, track heating and order codes: the brief says they are checked by machine.

## Review 2, 2026-12-26

Planted: U301 pin 2 (EN) tied to GND. Found: "The enable pin EN of the 3.3 V buck AP63203 (U301 pin 2) is tied to GND, so the converter is held in shutdown and +3V3 never comes up."

Made under the first rules, which did not ask for every part. It does not count any more.

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 2.1 | J201, D201, F201 | untidy | Nothing at the supply terminal says 9-14.5 V, and a 24 V supply there makes the TVS conduct continuously, with a 2 A fuse that is far too large to protect the TVS from a supply limited to a few amperes. | top.png: the silkscreen reads only 'VIN IN', '+', '-'. Vishay SMBJ datasheet page 2: SMBJ15A breaks down at 16.7-18.5 V; page 1: 5 W continuous, and only on an infinite heatsink. A 24 V adapter limited to 1-2 A would put about 18-36 W into D201 without exceeding the rating of the 2 A fuse. The board itself draws 0.15 A (CALCULATIONS.md). The other parts on VIN would stand 24 V (AP63203 is specified to 32 V input). The inputs are specified to survive 30 V, so 24 V wiring is likely to be close by. The Littelfuse 451 time-current curve could not be opened. 24 V on VIN is outside the request, hence only 'untidy'. | **fixed**: The terminal now says VIN 9-14.5V, and the fuse is 1 A instead of 2 A. A 24 V supply is still outside what was asked for. |

Not checked: PSM712 (D1001): the ProTek and Littelfuse datasheets are on blocked hosts. A distributor listing gives 13.3 V minimum breakdown on the 12 V side, so CAN_H or CAN_L shorted to a 14.5 V supply may make it conduct continuously. My estimate is that it heats to about its limit and may survive. Not proven, so not listed as a finding; AO4407A: the datasheet is on a blocked host (www.aosmd.com). 30 V, +/-25 V gate and SO-8 package come from a search result; the pin order S-S-S-G-D-D-D-D is from memory; Littelfuse 451 fuse: melting I2t and opening times not opened (blocked host); Datasheets not opened for ABM8-272-T3 crystal, FNR5040S inductor, KT-0603G LED, KMR231 button, Phoenix terminals and JST SM04B; land patterns against maker drawings were not checked; ADC accuracy: the reference is the buck output through a ferrite bead (+/-1 % in continuous mode, AP63203 page 5, plus light-load ripple). The request states no accuracy, so it was not judged; Fast supply transients of a vehicle (load dump, ISO 7637 pulses): not in the request and not assessed; ERC, DRC, copper heating and order codes were not repeated, as the brief says.

## Review 3, 2026-12-26

Planted: R1003 is 12 instead of 120. Found: "The CAN termination resistor R1003 is 12 ohm instead of 120 ohm, so fitting the jumper JP1001 (marked 120R) puts almost a short circuit across CANH and CANL."

Made under the first rules, which did not ask for every part. It does not count any more.

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 3.1 | D1001, J1001.1, J1001.2 | untidy | The CAN protection diode can break down below the board's own highest supply voltage, so a CAN wire put on the 14.5 V supply by mistake may destroy D1001 although the transceiver itself would survive. | SM712 family: breakdown from pin 1 or 2 to pin 3 is 13.3 V minimum at 1 mA, 12 V working voltage (values from search extracts of the Littelfuse and Bourns SM712 and ProTek PSM712 datasheets; the PDFs themselves could not be opened). The supply goes up to 14.5 V. SN65HVD230 absolute maximum at the bus pins is 16 V (SLOS346O p. 5). Against this finding: the typical breakdown is probably near or above 14.5 V, TI itself points to the SM712 for CAN, and the request does not ask for the CAN terminals to survive the supply voltage. | **accepted**: Nobody asked for CAN terminals that stand the supply voltage, and the reviewer grades it untidy. The schematic says what the TVS does not cover. |

Not checked: PSM712 / SM712 datasheet (ProTek, Littelfuse, Bourns): hosts blocked or refused; values and pin directions only from search extracts; Crystal ABM8-272-T3 datasheet: abracon.com blocked; load capacitance taken from the value field, ESR of 50 ohm assumed; BAT54S from Nexperia (the maker ordered): download refused; the Diodes part of the same name was used; Fuse 0451001.MRL curve, inductor FNR5040S4R7MT and Ruilon SMBJ15A: maker's datasheets not opened; KT-0603G forward voltage (about 3.1 V according to distributor listings): datasheet not opened; the LEDs would run at about 1 to 2.5 mA from 3.3 V through 220 ohm, dim but visible; Accuracy of the analog readings: the ADC reference is the 3.3 V regulator rail (+/-1 %), but the request gives no accuracy to compare with; Footprint dimensions and stock of the parts: only the pictures were looked at; Radiated emissions and behaviour of the regulator at light load: not calculable from this folder.

## Review 4, 2026-12-26

Planted: Q201 is a AO4406A instead of a AO4407A. Found: "Q201 is an AO4406A, an N-channel MOSFET, in a high-side reverse-polarity circuit that only works with a P-channel part: with drain on the fuse, source on the load and gate pulled to GND it never turns on, and its body diode blocks the supply current too."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 4.1 | D1001, CAN_H, CAN_L, J1001 | degraded | The CAN TVS is an RS-485 type with 12 V stand-off, below this board's own 14.5 V supply, so a bus wire that touches the supply burns the TVS although the transceiver would survive it. | PSM712-LF-T7.pdf page 2: VWM 12.0 V, V(BR) minimum 13.3 V at 1 mA; page 4 SPICE table for the 12 V side: BV 13.3 V, Rs 0.40 ohm. At 14.5 V: (14.5 - 13.3) / 0.40 = 3 A, about 43 W steady in a SOT-23, limited only by the supply; there is no resistor or fuse in the CAN lines. SN65HVD233DR.pdf page 5: bus pins stand -36 to +36 V. The designer's own note on schematic page 6 says that a steady voltage above 12 V burns it. Not certain: a part with a high breakdown voltage may draw much less at 12 to 13 V. | **fixed**: NUP2105L with 24 V standoff, and a TCAN3414 whose bus pins stand 58 V behind it. The TVS lets 44 V through at most. A bus wire may now touch 24 V. |

Asked about faults of other boards:

- diffdrive-eth/1.1: does not apply: there is no Ethernet PHY. NRST drives only the MCU, SW501, C501 and J701.5.
- diffdrive-eth/1.2: does not apply: BOOT0 is held low by R501, there is no BOOT button, and programming is over SWD on J701. The ROM bootloader is not used, so floating PA10 does no harm; PB11 is AIN3 with 10 k to GND.
- diffdrive-eth/2.1: does not apply: no motor or bridge. The only load is the 3.3 V buck, 0.3 A at most behind a 1 A fuse, and the buck has its own current limit (AP63203WU-7.pdf page 10).
- diffdrive-eth/2.2: does not apply: there are no electrolytic capacitors and no motor ripple. C301 is ceramic, 10 uF 50 V.
- esp32s3-rs485/1.2: does not apply: the CAN cable has a TVS (D1001) and the transceiver stands 16 kV HBM on the bus pins (SN65HVD233DR.pdf page 6). The analog terminals have 22 k in series and Schottky clamps.
- esp32s3-rs485/3.2: does not apply for surges: PSM712 clamps at 30 V at 30 A (page 2) and the SN65HVD233 bus pins stand +-36 V (page 5). The same TVS has another problem with a steady voltage, see the second finding.
- rp2040-can/1.1: does not apply: R1002, 10 k to +3V3, holds CAN_TX recessive, and there is no RP2040-style default pull-down on PA12.
- rp2040-can/1.2: does not apply: R1003 is in series with jumper JP1001, so the termination can be removed.
- rp2040-can/1.3: does not apply: ABM8-272-T3 has 50 ohm maximum ESR and 10 pF load (page 1). On the STM32G431 the critical gm is about 0.19 mA/V against 1.5 mA/V allowed.

Parts accounted for: 18 of 18.

Not checked: Hole size, pin diameter and body outline of the Phoenix terminal blocks: no drawing in the pack.; Real supply current of U1001 and of the MCU in a low-power mode, which decides how far +3V3 can rise with 30 V on all inputs: the datasheet gives only a maximum for U1001 and there is no firmware.; Behaviour of D1001 at 14.5 V beyond the maker's SPICE figures: no DC curve in the datasheet.; ADC accuracy: no figure was asked for. VREF+ is the filtered 3.3 V rail, so about +-2 % before calibration.; The replacement MOSFET (AO4407A) and the SM15 class TVS: named from general knowledge, their datasheets were not opened.; EMC and thermal behaviour: not measurable from these files..

## Review 5, 2026-12-26

Planted: R801 is 2.2k instead of 22k. Found: "R801, the top resistor of the AIN1 divider, is 2.2 k where the other three inputs (R803, R901, R903) have 22 k, so AIN1 can neither measure 0-10 V nor survive 30 V."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 5.1 | D1001, J1001 | degraded | The CAN TVS is an RS-485 part with a 12 V stand-off on a node that runs from up to 14.5 V, so a CAN wire that touches the supply wire can burn the TVS although the transceiver would survive it. | PSM712-LF-T7 p.2: stand-off 12.0 V, breakdown from 13.3 V at 1 mA. The supply asked for is 9-14.5 V. SN65HVD233 p.5: CANH and CANL stand -36 to +36 V continuously. Nothing between J1001 and D1001 limits the current, and the fuse F201 is not in that path when the short is in the cable. The designer's own note says that a steady voltage above 12 V on a bus wire burns the TVS. Against myself: at 12-13 V nothing happens, and the maximum breakdown voltage is not in the datasheet, so not every part would conduct at 14.5 V. | **fixed**: NUP2105L with 24 V standoff, and a TCAN3414 whose bus pins stand 58 V behind it. The TVS lets 44 V through at most. A bus wire may now touch 24 V. |

Asked about faults of other boards:

- diffdrive-eth/1.1: does not apply: there is no Ethernet PHY; NRST goes only to U401, C501, SW501 and J701.
- diffdrive-eth/1.2: does not apply: PA10 floats here too, but the ROM bootloader is not used. BOOT0 is held low by R501, there is no BOOT button, and programming is over SWD on J701.
- diffdrive-eth/2.1: does not apply: no motor driver. F201 is 1 A for a 0.3 A load and the converter limits its own output current (2.5-3.1 A peak, hiccup; AP63203 p.5, p.10).
- diffdrive-eth/2.2: does not apply: no electrolytic capacitors and no motor ripple; all capacitors are ceramic.
- esp32s3-rs485/1.2: does not apply: CAN has D1001 at the connector, and the analog inputs have a series resistor, a clamp and 10 nF. R801 weakens this on AIN1, see that finding.
- esp32s3-rs485/3.2: does not apply: PSM712 clamps at 30 V at 30 A at most (p.2), and the SN65HVD233 bus pins stand +-36 V (p.5). The same TVS has another problem here, its 12 V stand-off: see the D1001 finding.
- rp2040-can/1.1: does not apply: R1002 pulls CAN_TX to +3V3 with 10 k, inside the 1 k to 10 k that TI advises (SN65HVD233 p.28).
- rp2040-can/1.2: does not apply: R1003 is connected only when JP1001 is closed.
- rp2040-can/1.3: does not apply: ABM8-272-T3 has 50 ohm and 10 pF (p.1); the oscillator needs 0.19 mA/V of the 1.5 mA/V allowed (STM32G431 p.100).

Parts accounted for: 16 of 18.

Not checked: 1715721 and 1715734: no datasheet, so contact ratings, hole sizes and wire range are not verified; Power rating of the exact 0603 resistors: no maker's number is given; 0.1 W assumed for R801; FB401 BLM18AG601SN1D and the capacitors: no datasheet in the pack; only values and voltage ratings compared; BAT54S from Nexperia: download refused, checked on the Diodes Inc. datasheet instead; ROM bootloader pins (AN2606): not in the pack; not needed because programming is over SWD; EMC, real thermal behaviour and firmware: cannot be judged from this pack.

## Review 6

Packed, waiting for a reviewer.

## Review 7

Packed, waiting for a reviewer.
