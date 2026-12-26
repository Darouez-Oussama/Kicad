# Reviews of CAN sensor node, revision A

**The design or its copper has changed since the last review. 2 more clean reviews needed.**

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

## Review 4

Packed, waiting for a reviewer.

## Review 5

Packed, waiting for a reviewer.
