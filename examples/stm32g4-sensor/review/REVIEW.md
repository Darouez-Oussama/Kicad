# Reviews of CAN sensor node, revision A

**The whole circuit, 11 blocks and their connections, was checked by an independent reviewer who found a planted fault (11 times over the versions of this board), and what has changed since by 2 more.**

Made by `boardc review`. Every review was done by an agent that had not seen the design conversation or the other reviews. One fault was planted in each
pack: a reviewer who misses it is replaced.

Asked separately about faults of other boards:

- esp32s3-rs485/7.1: applies. SW501 (RESET) is KMR231GLFS, the standard silver-contact version (no ULC in the part number). KMR231GLFS.pdf p.1 (B-11): MINIMUM CURRENT 1 mA for silver and gold; only ULC versions go down to 1 uA at 1.8 VDC. SW501 shorts NRST to GND, and NRST holds only U401.7 (PG10), C501.1 (100n to GND), SW501.1 and J701.5: there is no external pull-up resistor. The only DC current is therefore the STM32G431's internal NRST pull-up, RPU 25/40/55 k (STM32G431CBT6.pdf p.120, table 59). With +3V3 at 3.234 to 3.366 V that is 0.06 to 0.135 mA, 0.08 mA typical: 7 to 17 times below the 1 mA minimum, and lower than on the other board (0.33 to 0.40 mA). Discharging C501 (about 0.33 uC) gives a brief higher current at the first closure but does not bring the steady current to the specified minimum. Only this one button is affected; there is no BOOT button (BOOT0 has only R501 10k to GND). The limit is certainly missed; how often a press would fail in practice is not settled by the datasheet, and is probably rare because 3.3 V is far above the 20 mV minimum voltage and C501 helps at closure. Remedy: the ULC version (KMR231GULCLFS, order code to be checked), or an external NRST pull-up of 3.0 k or less, provided the debug probe and MCU can still pull NRST low.
- esp32s3-rs485/10.1: does not apply. Same circuit, but not the same resistor. DESIGN.md two-pin parts: R1002 120 ohm from CAN_H to CAN_TERM, maker's number RC2512FK-7W120RL, footprint R_2512_6332Metric; JP1001 (CAN_TERM to CAN_L) closes it across J1001.1/J1001.2. RC2512FK-7W120RL.pdf p.2: code '7W' = 7 inch reel and 2 x standard power, F = 1%; p.6 table 3: RC2512 2 W version, 200 V maximum working voltage, -55 to 155 C; p.7: rated power holds up to 70 C ambient (Fig. 10-1), board ambient is 50 C at most. Worst case with the jumper fitted, 14.5 V straight across H and L: 14.5^2/120 = 1.75 W, 1.77 W with R at -1% (118.8 ohm), below 2 W. One wire at 14.5 V with the other held near 1 V by the driver: 13.5^2/120 = 1.5 W (112 mA; TCAN3414DR.pdf p.7 gives up to 115 mA short-circuit current). Continuous rated voltage sqrt(2 W x 120 ohm) = 15.5 V, above 14.5 V. The other parts on the port also stand 14.5 V: U1001 +-58 V to ground and differential (TCAN3414DR.pdf p.4), D1001 24 V standoff (NUP2105LT1G.pdf p.2), JP1001 3 A (PZ254V-11-02P.pdf). Margin is only about 12%: above 15.5 V across the pair with the jumper fitted R1002 is overloaded, so the 24 V 'steady voltage that a bus wire may touch' in CALCULATIONS.md does not hold for the terminated port; the 14.5 V of this fault is covered.
- pocket-robot/6.1: applies. There is no charger, battery FET or VSYS here, but the same situation exists at the supply input, and it was not checked beyond a voltage. Q201 (AO4407A, D=VIN_F, S=VIN, G=VIN_GATE) is the reverse-polarity switch. Behind it sit C301 10 uF (8.8 uF at bias) + C302 on VIN, with only R201 10k to GND and D202 on the gate. After unplugging, the buck runs VIN down to its UVLO (about 3.1 V, AP63203 datasheet: 3.50 V rising, 440 mV hysteresis) in some tens of ms and then stops. From there only 1 to 22 uA (ISHDN / IQ) discharges C301, so VIN stays above the threshold of Q201 (-1.7 to -3 V, AO4407A p. 2) for roughly 0.5 s to several seconds, and Q201 is still on. A source reversed on J201 in that time pulls VIN down through F201 (0.153 ohm) and Q201. The gate follows only through 10k x about 2.1-2.6 nF = 21-26 us, and Crss turns the FET on harder. Own simple transient model, start at 3.06 V, 12 to 14.5 V source, 0.18 to 0.5 ohm: 10 to 41 A for 10 to 20 us, and VIN goes to about -0.9 to -2.7 V, held only by the forward drop of D201 (SMBJ15A: VF up to 3.5 V at 50 A). AP63203 absolute maximum on VIN and EN (U301.3, U301.2) is -0.3 V, so the negative undershoot part of the fault is present. The FET current part is milder: 41 A is below IDM 60 A (AO4407A p. 1). It reaches about 54 to 73 A only if the reversal comes within a few ms, with C301 still at 14.5 V. CALCULATIONS.md checks this situation only for drain-source voltage (29 V of 30 V), not for current or for the undershoot at U301. The model is an estimate and the size of the undershoot is uncertain, but from 3.06 V every variant passed -0.3 V; from 2 V with a high-threshold FET it just did not. BAT54S (D801, D802, D901, D902) plays no part in it.
- greenhouse/1.1: does not apply. The board has no switched load output: the only MOSFET is Q201 (AO4407A), the reverse-polarity switch in series with the input, and DESIGN.md lists no low-side switch and no pump or fan terminal. The shared part 1715721 is J201, which here is the supply INPUT (pad 1 VIN_IN to F201.1, pad 2 GND); a short across it shorts the external supply and passes no part of this board. No other connector carries VIN: J801/J901 go to 22k resistors (R801, R803, R901, R903), J1001 to the CAN transceiver U1001, and the only supply that leaves the board is +3V3 on J1101.2 and J701.1, which U301 (AP63203) limits at 2.5 to 3.1 A peak and then goes into hiccup (datasheet PDF p. 5 IPEAK_LIMIT, p. 11 hiccup mode).
- greenhouse/1.2: applies. Same chain: J201.1 - F201 (0451001, 1 A) - Q201 (AO4407A, conducts with correct polarity) - VIN - D201 (SMBJ15A) to GND, with nothing that disconnects on overvoltage. J201 is a screw terminal instead of a 5.5 x 2.1 mm jack, so the plug argument does not hold, but it accepts the wires of any 19 or 24 V supply; the only barrier is the print 'VIN 9-14.5V', and the 12 V source in BRIEF.md is only assumed. SMBJ15A p. 2: breakdown 16.7 to 18.5 V at 1 mA, 24.4 V at 24.6 A, so a 24 V supply is held at about 17 to 19 V and D201 takes its whole current limit. p. 1: 5 W on an infinite heat sink at TL = 75 C, which is reached at about 0.3 A. F201 is smaller than on the other board (1 A instead of 5 A) and so helps with strong supplies, but Littelfuse 451 p. 1 says it carries 100 % (1 A) for at least 4 hours and opens within 5 s only at 200 % (2 A): a 24 V supply of 0.3 to 1 A never opens it and puts about 5 to 19 W in D201 continuously; between 1 and 2 A the opening time is not specified. The rest of VIN would stand 24 V (U301 32 V, Q201 30 V, gate held by D202); it is D201 that overheats. CALCULATIONS.md treats 24.4 V only as a surge and has no line for a steady overvoltage.
- greenhouse/3.1: does not apply. The bench asks this of every board now ("a short to ground"), and it is met here in 2 places. No agent was asked.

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

## Review 6, 2026-12-27

Planted: D802 is a BAT54C instead of a BAT54S,215. Found: "D802 on AIN2 is a BAT54C (two diodes with a common cathode on pin 3), but it is wired like the BAT54S on the other three inputs, so its second diode conducts from +3V3 into AIN2 instead of clamping AIN2 to +3V3."

No other findings.

Asked about faults of other boards:

- diffdrive-eth/1.1: does not apply: there is no Ethernet PHY. NRST goes only to U401.7, C501, SW501 and J701.5.
- diffdrive-eth/1.2: does not apply: BOOT0 is held low by R501, there is no BOOT button and programming is over SWD, so the ROM bootloader's choice of interface does not matter.
- diffdrive-eth/2.1: does not apply: no motor or other power output. The board has a 1 A fuse for a 0.3 A load, and U301 limits its output at 2.5-3.1 A peak with hiccup.
- diffdrive-eth/2.2: does not apply: there are no electrolytic capacitors; all are ceramic and the only switching load is the 0.35 A buck.
- esp32s3-rs485/1.2: does not apply: the CAN cable has the TVS D1001 at the terminal, and the analog cables have 22k in series with clamp diodes. The wrong clamp on AIN2 is a separate matter, see finding.
- esp32s3-rs485/3.2: does not apply: NUP2105 clamps at 44 V at 8 A (page 2) and the TCAN3414 bus pins stand +-58 V (TI SLLSFS8A page 4).
- rp2040-can/1.1: does not apply: R1001, 10k to +3V3, holds CAN_TX recessive, and STM32 pins are high impedance in reset without a pull-down on PA12.
- rp2040-can/1.2: does not apply: R1002 is in series with the jumper JP1001, so the termination can be opened.
- rp2040-can/1.3: does not apply: ABM8-272-T3 has 50 ohm max and 10 pF (page 1), matched by 2 x 12 pF, and needs 0.19 mA/V of the 1.5 mA/V the STM32G4 allows.
- rp2040-can/3.1: does not apply: D1001 is a NUP2105 with 24 V stand-off and at least 26.2 V breakdown (page 2), so a 12 V vehicle supply up to 14.5 V does not make it conduct. Steady voltage above 24 V would still burn it, which the schematic says.
- rp2040-can/4.1: does not apply for the same reason: 24 V stand-off, not 12 V. The board's own supply terminal carries at most 14.5 V.

Parts accounted for: 18 of 18.

Not checked: Phoenix 1715721 and 1715734: no datasheet could be fetched, so drill size, body outline and current rating were not compared with a drawing; FB401 BLM18AG601SN1D and the generic resistors and capacitors: no datasheets in the pack; judged by value and rating only; Loop stability, EMC and temperatures of the finished board: need a measurement; Surge on the supply cable against a named standard such as ISO 7637 or load dump: the request does not ask for one.

## Review 7, 2026-12-27

Planted: R803 is 2.2k instead of 22k. Found: "R803, the series resistor of AIN2, is 2.2k where the other three channels have 22k, so AIN2 is divided by 1.22 instead of 3.2: it is not a 0-10 V input and it does not survive 30 V."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 7.1 | KMR231GLFS | degraded | The two buttons are the standard silver-contact KMR2, specified for at least 1 mA, but the 10 k pull-ups give them only about 0.33 to 0.4 mA. | SW501 (RESET) is KMR231GLFS, the standard silver-contact version (no ULC in the part number). KMR231GLFS.pdf p.1 (B-11): MINIMUM CURRENT 1 mA for silver and gold; only ULC versions go down to 1 uA at 1.8 VDC. SW501 shorts NRST to GND, and NRST holds only U401.7 (PG10), C501.1 (100n to GND), SW501.1 and J701.5: there is no external pull-up resistor. The only DC current is therefore the STM32G431's internal NRST pull-up, RPU 25/40/55 k (STM32G431CBT6.pdf p.120, table 59). With +3V3 at 3.234 to 3.366 V that is 0.06 to 0.135 mA, 0.08 mA typical: 7 to 17 times below the 1 mA minimum, and lower than on the other board (0.33 to 0.40 mA). Discharging C501 (about 0.33 uC) gives a brief higher current at the first closure but does not bring the steady current to the specified minimum. Only this one button is affected; there is no BOOT button (BOOT0 has only R501 10k to GND). The limit is certainly missed; how often a press would fail in practice is not settled by the datasheet, and is probably rare because 3.3 V is far above the 20 mV minimum voltage and C501 helps at closure. Remedy: the ULC version (KMR231GULCLFS, order code to be checked), or an external NRST pull-up of 3.0 k or less, provided the debug probe and MCU can still pull NRST low. | **fixed**: The button is now the low-current version KMR232NGULCLFS, specified down to 1 uA, on the pull-up inside the chip (0.06 mA at least). |

Asked about faults of other boards:

- diffdrive-eth/1.1: does not apply: there is no PHY; NRST (U401.7) goes only to C501, SW501 and J701
- diffdrive-eth/1.2: does not apply: no bootloader port reaches a connector and BOOT0 is tied low by R501; programming is by SWD, so a floating PA10 (spare) and PB11 (AIN4, 10k to GND) do not matter
- diffdrive-eth/2.1: does not apply: no motor or bridge. The 1 A fuse F201 is far below what Q201 (9 A steady), J201 and the tracks carry
- diffdrive-eth/2.2: does not apply: no electrolytic capacitors and no PWM load; C301 is a 10 uF 50 V ceramic behind a 0.35 A buck
- esp32s3-rs485/1.2: does not apply: the CAN cable has D1001 at the terminal and U1001 is rated 10 kV IEC on the bus pins; the analog inputs have a series resistor, 10 nF and a BAT54S
- esp32s3-rs485/3.2: does not apply: D1001 clamps 44 V at 8 A (NUP2105L p.2), below the +-58 V of the TCAN3414 (SLLSFS8A p.4)
- rp2040-can/1.1: does not apply: R1001 pulls CAN_TX to 3.3 V with 10k, U1001 has its own pull-up, and STM32 pins float in reset instead of pulling down
- rp2040-can/1.2: does not apply: R1002 is in series with jumper JP1001 (net CAN_TERM), so the termination can be removed
- rp2040-can/1.3: does not apply: ABM8-272-T3 is 50 ohm and 10 pF (datasheet p.1), needs about 0.19 mA/V and the STM32G431 allows 1.5 mA/V (table 42)
- rp2040-can/3.1: does not apply: NUP2105L has 24 V stand-off and 26.2 V minimum breakdown (p.2), so 14.5 V on a bus wire is harmless; only a 24 V system above 26 V would burn it, and the node is for 9-14.5 V
- rp2040-can/4.1: does not apply: same as rp2040-can/3.1, the TVS here is the 24 V CAN type, not the 12 V RS-485 type

Parts accounted for: 18 of 18.

Not checked: Phoenix 1715721 and 1715734: no datasheet available (maker's site blocked), so drill, wire range and ratings are not confirmed from the source; What the STM32G431 boot ROM does with PA11/PA12 while the flash is blank (AN2606 not in the pack); U1001 has a 1.2-4 ms dominant time-out in any case; Resistors, ceramic capacitors and the ferrite: only the values and ratings in DESIGN.md, no maker's datasheet; capacitance under DC bias is not verified; EMC and ISO 7637 vehicle pulses: not asked for, not calculated.

## Review 8, 2026-12-27

Planted: J701 (SWD): the labels 3V3 and GND exchanged. Found: "The printed legend of the SWD header has its two supply ends swapped: pin 1, which is +3V3, is printed 'GND', and pin 6, which is GND, is printed '3V3'."

No other findings.

Asked about faults of other boards:

- diffdrive-eth/1.1: does not apply: there is no Ethernet PHY; NRST only serves U401, SW501 and J701.
- diffdrive-eth/1.2: does not apply: the ROM bootloader is not a programming path here. BOOT0 has a pull-down and no button, and the board is programmed over SWD.
- diffdrive-eth/2.1: does not apply: no motor driver. J201 feeds one 0.3 A load behind a 1 A fuse, and U301 limits its own current.
- diffdrive-eth/2.2: does not apply: no electrolytic capacitors and no motor ripple; the input capacitors are ceramic, 50 V.
- esp32s3-rs485/1.2: does not apply: the CAN cable has D1001 (NUP2105) between J1001 and U1001, and U1001 is rated 10 kV on the bus pins.
- esp32s3-rs485/3.2: does not apply: NUP2105 clamps at 44 V at 8 A (page 2), below the 58 V of the TCAN3414 bus pins (page 4).
- rp2040-can/1.1: does not apply: R1001 pulls CAN_TX up with 10 k, U1001 has its own pull-up, and STM32 pins float in reset.
- rp2040-can/1.2: does not apply: R1002 is in series with jumper JP1001.
- rp2040-can/1.3: does not apply: this crystal is 50 ohm and 10 pF (page 1), and the STM32G4 oscillator has about 8 times the critical gm it needs.
- rp2040-can/3.1: does not apply: the TVS is the 24 V CAN type, so 14.5 V on a bus wire is below its stand-off. A 24 V system above 24 V would still burn it, which is outside the requested 9 to 14.5 V and is stated on the schematic.
- rp2040-can/4.1: does not apply: same reason as rp2040-can/3.1; D1001 has 24 V stand-off, not 12 V.
- esp32s3-rs485/7.1: does not apply: SW501 is the ULC version (1 uA minimum, page B-17) and carries about 60 uA.

Parts accounted for: 16 of 18.

Not checked: Phoenix 1715721 and 1715734 ratings and drawings: no datasheet in the pack, and phoenixcontact.com is blocked from here; Placement orientation of D1201 and D1202 at the assembler: the LED datasheet numbers the anode 1, the footprint numbers the cathode 1. Compare the cathode mark in the assembler's preview; the printed mark and the nets are right; ESD on the analog inputs: there is no TVS at J801 and J901, only 22 k, a Schottky clamp and 10 nF. The request names no ESD level; Real ripple, EMC and crystal start-up: these need a built board.

## Review 9, 2026-12-27

Planted: D801 is a BAT54C instead of a BAT54S,215. Found: "D801, the clamp of input AIN1, is a BAT54C (common cathode) where the circuit needs the series pair BAT54S used on the other three inputs, so +3V3 feeds through a forward diode into AIN1 and nothing clamps AIN1 upwards."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 9.1 | TP1303 | untidy | The printed name '+3V3' of test point TP1303 stands about 4.7 mm from the test point, behind the text 'D1201' and right beside R1201. | top.png: test pad centre at (513, 518), text '+3V3' at (514, 592), 15.7 px/mm; R1201 is at (564, 586), and its pads are LED_PWR_K and GND (DESIGN.md). | **fixed**: The name of a test point is now only printed where it is nearer to its own point than to any other part. |

Asked about faults of other boards:

- diffdrive-eth/1.1: does not apply: there is no Ethernet PHY; NRST only goes to the MCU, the button, 100 nF and the SWD header.
- diffdrive-eth/1.2: does not apply: BOOT0 is pulled low by R501, there is no BOOT button and no bootloader port reaches a connector; programming is over SWD.
- diffdrive-eth/2.1: does not apply: no motor or bridge; the terminal carries at most 0.3 A behind a 1 A fuse, and the buck limits its own output current.
- diffdrive-eth/2.2: does not apply: no motors and no electrolytic capacitors; all capacitors are ceramic.
- esp32s3-rs485/1.2: does not apply: the CAN terminal has the NUP2105 (D1001) and the transceiver bus pins stand +-10 kV (TCAN3414DR.pdf p.4).
- esp32s3-rs485/3.2: does not apply: the TVS clamps at 44 V at 8 A (NUP2105LT1G.pdf p.2) and the bus pins stand +-58 V (TCAN3414DR.pdf p.4).
- rp2040-can/1.1: does not apply: R1001 (10k to +3V3) holds CAN_TX recessive while PA12 is high impedance.
- rp2040-can/1.2: does not apply: R1002 is in series with jumper JP1001.
- rp2040-can/1.3: does not apply: this crystal has 50 ohm ESR max and CL 10 pF; gm_crit 0.19 mA/V against the 1.5 mA/V allowed by the STM32.
- rp2040-can/3.1: does not apply for this 9 to 14.5 V board: the NUP2105 has 24 V stand-off and 26.2 V minimum breakdown, so 14.5 V on a bus wire is harmless. A steady voltage above 24 V would still burn it, as the design notes say.
- rp2040-can/4.1: does not apply, for the same reason: 24 V stand-off, not 12 V.
- esp32s3-rs485/7.1: does not apply: SW501 is the ULC version, 1 uA minimum (KMR232NGULCLFS.pdf p.1), and carries about 0.06 mA or more.

Parts accounted for: 18 of 18.

Not checked: Phoenix 1715721 and 1715734: no datasheet in the pack, so order code, hole size and current were not confirmed; Resistors, capacitors and FB401 have no maker's datasheet in the pack; checked by value and rating only; Automotive pulses (ISO 7637-2, load dump): not asked for. The TVS sits behind Q201, so a strong negative pulse would be taken by the MOSFET in avalanche; Input accuracy over temperature: only the 25 C leakage of the BAT54S was used and no accuracy was asked for; Crystal start-up and frequency on the real board, because the stray capacitance is an estimate; Pick-and-place rotations of the LEDs and SOT-23 parts: no placement file in the pack.

## Review 10, 2026-12-27

Planted: J201 (VIN 9-14.5V): the labels + and - exchanged. Found: "The polarity printed at the supply terminal is reversed: '-' stands beside J201.1, which is the positive input VIN_IN, and '+' stands beside J201.2, which is GND."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 10.1 | D1001.2, D1001.3, J1001.2, U1001.6 | untidy | The CAN_L half of the bus TVS hangs on a side branch through two vias while the connector runs straight to the transceiver, and the TVS ground pad reaches the plane through a single via. | layers.pdf page 1 and 2: CAN_L from J1001.2 goes directly to U1001.6; D1001.2 is joined only by via - bottom track - via, about 3 mm. DESIGN.md: D1001 to J1001.2 is 9.4 mm, 9 mm wanted. TCAN3414 datasheet page 29, layout guidelines: do not force the transient current to divert from the signal path to reach the protection device, and use at least two vias for the ground of protection devices. My estimate: 5 to 6 nH in the branch, so a fast ESD edge passes the TVS on CAN_L. It is not worse than untidy because the bus pins have their own +-10 kV IEC 61000-4-2 rating (page 4) and slower surges are still clamped at 44 V, below 58 V. | **accepted**: Right, and it stays: the bus pins of the TCAN3414 stand 10 kV by themselves, and slower surges are still clamped at 44 V, below its 58 V. |

Asked about faults of other boards:

- diffdrive-eth/1.1: does not apply: no Ethernet PHY, and nothing but the MCU, the button and the debug header is on NRST.
- diffdrive-eth/1.2: does not apply: the board is programmed over SWD (J701), BOOT0 is tied low by R501 and no bootloader port reaches a connector.
- diffdrive-eth/2.1: does not apply: no motor output; J201 is followed by a 1 A fuse with 0.3 A load, and U301 limits its own current (2.5-3.1 A, AP63203 page 5).
- diffdrive-eth/2.2: does not apply: no electrolytic capacitors and no motor ripple; all capacitors are ceramic.
- esp32s3-rs485/1.2: does not apply: the CAN cable has a TVS (D1001) and the transceiver has +-10 kV IEC 61000-4-2 itself; the analog inputs have 22 k, 10 nF and clamps.
- esp32s3-rs485/3.2: does not apply: D1001 clamps at 44 V at 8 A (NUP2105 page 2), the transceiver stands 58 V (TCAN3414 page 4).
- rp2040-can/1.1: does not apply: R1001 pulls CAN_TX to 3.3 V with 10 k.
- rp2040-can/1.2: does not apply: the termination is switched by JP1001.
- rp2040-can/1.3: does not apply: the crystal has 50 ohm and 10 pF, and its critical gm of 0.19 mA/V (C0 = 3 pF; the designer's cautious figure is 0.33) is below the 1.5 mA/V of the STM32G4.
- rp2040-can/3.1: does not apply: this TVS has 24 V stand-off and breaks down from 26.2 V, so 14.5 V on a bus wire does nothing. More than 24 V steady would burn it, which the designer states; the board's supply is 14.5 V at most.
- rp2040-can/4.1: does not apply: same reason, NUP2105LT1G is the 24 V CAN type and not a 12 V RS-485 type.
- esp32s3-rs485/7.1: does not apply: SW501 is the ULC version, specified from 1 uA at 1.8 V (KMR2 page 1), and it switches about 60-130 uA.

Parts accounted for: 19 of 19.

Not checked: Drawing of the Phoenix terminals 1715721 and 1715734: no datasheet in the pack; only number of poles, pitch and type name confirmed by web search.; Ferrite, resistors and capacitors without a maker's number: no datasheet.; Inductor order code ending MT: the datasheet in the pack lists the 4.7 uH part only as NT (+-30 %); availability of the MT version not verified..

## Review 11, 2026-12-27

Planted: U301 is a AP63205WU-7 instead of a AP63203WU-7. Found: "U301 is ordered as AP63205WU-7, the fixed 5.0 V version of the buck, but its output and its FB pin are the +3V3 rail, so the whole 3.3 V side of the board runs at 5 V."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 11.1 | Q201 | degraded | A cell plugged in the wrong way round within about 2 s of unplugging a good one, without USB, meets not only C402 but also the 40 uF of VSYS, because the charger's battery FET is on when there is no input; this situation was not simulated. | There is no charger, battery FET or VSYS here, but the same situation exists at the supply input, and it was not checked beyond a voltage. Q201 (AO4407A, D=VIN_F, S=VIN, G=VIN_GATE) is the reverse-polarity switch. Behind it sit C301 10 uF (8.8 uF at bias) + C302 on VIN, with only R201 10k to GND and D202 on the gate. After unplugging, the buck runs VIN down to its UVLO (about 3.1 V, AP63203 datasheet: 3.50 V rising, 440 mV hysteresis) in some tens of ms and then stops. From there only 1 to 22 uA (ISHDN / IQ) discharges C301, so VIN stays above the threshold of Q201 (-1.7 to -3 V, AO4407A p. 2) for roughly 0.5 s to several seconds, and Q201 is still on. A source reversed on J201 in that time pulls VIN down through F201 (0.153 ohm) and Q201. The gate follows only through 10k x about 2.1-2.6 nF = 21-26 us, and Crss turns the FET on harder. Own simple transient model, start at 3.06 V, 12 to 14.5 V source, 0.18 to 0.5 ohm: 10 to 41 A for 10 to 20 us, and VIN goes to about -0.9 to -2.7 V, held only by the forward drop of D201 (SMBJ15A: VF up to 3.5 V at 50 A). AP63203 absolute maximum on VIN and EN (U301.3, U301.2) is -0.3 V, so the negative undershoot part of the fault is present. The FET current part is milder: 41 A is below IDM 60 A (AO4407A p. 1). It reaches about 54 to 73 A only if the reversal comes within a few ms, with C301 still at 14.5 V. CALCULATIONS.md checks this situation only for drain-source voltage (29 V of 30 V), not for current or for the undershoot at U301. The model is an estimate and the size of the undershoot is uncertain, but from 3.06 V every variant passed -0.3 V; from 2 V with a high-threshold FET it just did not. BAT54S (D801, D802, D901, D902) plays no part in it. | **fixed**: Resistors empty the capacitors behind the reverse-polarity MOSFET in 1.4 s at most, and it is off below 1.3 V. experiments/reversed_supply.py shows that nothing flows then. The same block on the ESP32 board has it too. |

Asked about faults of other boards:

- diffdrive-eth/1.1: does not apply: there is no Ethernet PHY or other chip on NRST; the net goes only to U401.7, C501, SW501 and J701.5
- diffdrive-eth/1.2: does not apply: PA10 and PB11 are unconnected here too, but the ROM bootloader is not used. BOOT0 is held low by R501, there is no BOOT button and programming goes over SWD on J701
- diffdrive-eth/2.1: does not apply: no motor driver. The 1 A fuse F201 is close to the 0.3 A load and the buck limits its own current (AP6320x p.5)
- diffdrive-eth/2.2: does not apply: no electrolytic capacitors and no motor ripple; the input capacitor is a 10 uF 50 V ceramic at less than 0.35 A output
- esp32s3-rs485/1.2: does not apply: D1001 (NUP2105L) is on CANH and CANL beside the terminal, and the TCAN3414 bus pins stand 10 kV IEC contact discharge (p.4)
- esp32s3-rs485/3.2: does not apply: the TVS clamps at 44 V at its rated 8 A (NUP2105L p.2), below the +-58 V absolute maximum of the TCAN3414 bus pins (p.4)
- rp2040-can/1.1: does not apply: R1001 10 k pulls CAN_TX to +3V3, the transceiver has its own pull-up (TCAN3414 p.3) and the STM32 pin PA12 floats in reset
- rp2040-can/1.2: does not apply: R1002 is in series with the header JP1001, so the termination is only in circuit with the jumper cap fitted
- rp2040-can/1.3: does not apply: this crystal has 50 ohm ESR and 10 pF load (ABM8-272-T3 p.1), 12 pF capacitors fit it and the critical gm of 0.19 mA/V is far below the 1.5 mA/V of the STM32 (p.104)
- rp2040-can/3.1: does not apply: the NUP2105L has 24 V stand-off and at least 26.2 V breakdown (p.2), so a wire at 14.5 V, or at a true 24 V, does not make it conduct
- rp2040-can/4.1: does not apply: same as 3.1, 24 V stand-off. Only a steady voltage above that burns the TVS, more than the 14.5 V this node is supplied with, and the design notes say so
- esp32s3-rs485/7.1: does not apply: the button is the ULC version, good from 1 uA (KMR2 p.B-17), and gets at least 59 uA from the internal pull-up

Parts accounted for: 19 of 19.

Not checked: 1715721 and 1715734: hole size, body outline and wire entry against the Phoenix drawings, because no datasheet is in the pack; the pole count, pitch and order code are from memory; BLM18AG601SN1D and the generic resistors and capacitors: no datasheets in the pack; only values and voltage ratings were judged; Capacitance left at DC bias of C301, C304 and C305: no part number for them; Ripple of +3V3 in the light-load PFM mode of the buck and its effect on the ADC reading: the datasheet shows ripple only at 2 A. No accuracy was asked for; ERC, DRC, schematic against board, voltage drop, heating and pads: done by machine according to the brief, not repeated.

## Review 12, 2026-12-27

Planted: D202 is a BZT52C2V4 instead of a BZT52C12. Found: "The gate clamp D202 is a 2.4 V zener, so the reverse-polarity MOSFET Q201 only ever gets about 1.9 to 2.1 V of gate drive, below its typical threshold of 2.3 V, and it never turns on properly."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 12.1 | J201, F201, Q201, D201 | degraded | A 24 V (or 19 V) adapter with the same 5.5 x 2.1 mm plug fits J201, and then D201 has to carry the adapter's whole current continuously, because nothing on the board disconnects it. | Same chain: J201.1 - F201 (0451001, 1 A) - Q201 (AO4407A, conducts with correct polarity) - VIN - D201 (SMBJ15A) to GND, with nothing that disconnects on overvoltage. J201 is a screw terminal instead of a 5.5 x 2.1 mm jack, so the plug argument does not hold, but it accepts the wires of any 19 or 24 V supply; the only barrier is the print 'VIN 9-14.5V', and the 12 V source in BRIEF.md is only assumed. SMBJ15A p. 2: breakdown 16.7 to 18.5 V at 1 mA, 24.4 V at 24.6 A, so a 24 V supply is held at about 17 to 19 V and D201 takes its whole current limit. p. 1: 5 W on an infinite heat sink at TL = 75 C, which is reached at about 0.3 A. F201 is smaller than on the other board (1 A instead of 5 A) and so helps with strong supplies, but Littelfuse 451 p. 1 says it carries 100 % (1 A) for at least 4 hours and opens within 5 s only at 200 % (2 A): a 24 V supply of 0.3 to 1 A never opens it and puts about 5 to 19 W in D201 continuously; between 1 and 2 A the opening time is not specified. The rest of VIN would stand 24 V (U301 32 V, Q201 30 V, gate held by D202); it is D201 that overheats. CALCULATIONS.md treats 24.4 V only as a surge and has no line for a steady overvoltage. | **fixed**: A second MOSFET in front stays off as soon as the source gives too much, so the clamp never carries a wrong supply. The bench puts 19 and 25.2 V on every screw terminal that takes a supply. |

Asked about faults of other boards:

- esp32s3-rs485/10.1: does not apply: the termination R1002 is a 2512 part, RC2512FK-7W120RL, taken as 2 W in BENCH.md and CALCULATIONS.md, and the worst case of 14.5 V squared / 120 ohm = 1.75 W was simulated with the jumper fitted. The 2 W rating was not checked against a datasheet, because none is in the folder. The margin is 12 %.
- pocket-robot/6.1: does not apply: there is no battery or charger. The nearest case is a supply reversed right after a good one is unplugged, while C301 is still charged and Q201 may be on. R202 discharges 10.1 uF with a time constant of 0.22 s, so VIN falls from 14.5 V to the 1.7 V minimum threshold in about 0.5 s without any load and faster with the buck running. That is quicker than two screw terminals can be swapped. This situation was not simulated.

Parts accounted for: 4 of 5.

Not checked: J201 against a Phoenix datasheet or drawing: none in the folder and the maker's site is blocked.; Datasheet pages of the already passed parts (U301, U401, U1001, Y601, D801-D902, D1001, R1002): not in the folder; checked from the design tables, search results and general knowledge only.; The heat of D201 with a continuous 17 to 24 V supply that limits its current near 1 A: the copper area and the supply are not given.; The power entry block does not appear in CALCULATIONS.md, so there was no designer's arithmetic to check for it..

## Review 13, 2026-12-28

Planted: D201 (1N4148W) turned round. Found: "D201 is the wrong way round: its anode is on VIN_F (emitter of Q202) and its cathode on VIN_CUT_B (base), so it lies parallel to the emitter-base junction in the same direction, takes the base current that should switch the over-voltage cut-off, and does not protect that junction when the input is reversed."

No other findings.

Asked about faults of other boards:

- greenhouse/1.1: does not apply: there is no pump, fan or other switched load output. The only power that leaves the board is +3V3 on QWIIC and SWD, limited by the buck (hiccup, AP63203 datasheet p. 11)
- greenhouse/1.2: applies, see finding: J201 is a screw terminal that takes any adapter. Q201, Q202, D202 and the resistors were added to disconnect a wrong source, but with D201 reversed they do not do it in time, and D203 again carries the adapter's current
- greenhouse/2.1: applies, see finding: D201 is the part meant to clamp the base-emitter junction of Q202 with a reversed input, but it is turned so that it blocks then; 4.4 to 5.2 V at 14.5 V and 7.8 V at 25.2 V against a limit of 5 V. The original path through the TVS is gone, because D203 now sits behind Q203

Parts accounted for: 7 of 8.

Not checked: Terminal block 1715721: no datasheet; Blocks that did not change (CAN, analog inputs, Qwiic, crystal, processor, LEDs): only their supply and what reaches them from VIN and +3V3; The first microseconds after a hot reversed plug: the gate-drain charge of Q203 (10 nC, p. 2) against R205 = 10k can turn it on for some 10 us, and VIN then goes to about -1 V, held by D203 (U301 allows -0.3 V, p. 4). Estimated as harmless, not simulated; look at VIN with an oscilloscope on the first board; How far the cut-off point moves with a 1N4148W of another maker: the maker's curve is typical, so 21.5 to 23.2 V is an estimate. The conclusion does not depend on it.
