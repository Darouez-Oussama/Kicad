# Reviews of RP2040 USB-CAN adapter, revision A

**Review 4 found 1 real problems. They were fixed, and nobody has looked since. 2 more clean reviews needed.**

Made by `boardc review`. Every review was done by an agent that had not seen the design conversation or the other reviews. One fault was planted in each
pack: a reviewer who misses it is replaced.

## Review 1, 2026-12-26

Planted: U301 pin 19 (TESTEN) tied to +3V3. Found: "RP2040 TESTEN (pin 19) is tied to +3V3; it must be tied to GND."

Made under the first rules, which did not ask for every part. It does not count any more.

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 1.1 | U301.7, U701.1, CAN_TX | degraded | CAN_TX has no pull-up, so while the RP2040 is in reset, in BOOTSEL, blank or not yet configured, its default GPIO pull-down holds the transceiver's D input at or near a dominant level. | RP2040 bank 0 pads reset with pull-down enabled (PADS_BANK0 PDE reset value 1; pull-down given as 50 to 80 k, one Raspberry Pi forum report measured about 21 k). SN65HVD230 datasheet SLOS346: D has only about 100 k to VCC inside, VIL max 0.8 V, VIH min 2.0 V, low = dominant, and TI says the internal bias is weak and to use an external 1 k to 10 k resistor. Divider: 3.3 V x 50/150 = 1.10 V, x 80/180 = 1.47 V (undefined band), x 21/121 = 0.57 V (valid dominant). U701.8 is fixed to GND through R701, so the driver is always enabled. From memory, not checked: this part has no TXD dominant time-out. Read through web search excerpts, not the opened PDFs. | **fixed**: 10 k from CAN_TX to +3V3, as TI's SN65HVD230 layout guidelines ask. |
| 1.2 | R702 | degraded | The 120 ohm bus termination is soldered permanently across CANH/CANL with no jumper or switch. | DESIGN.md: R702 pad 1 = CAN_H, pad 2 = CAN_L, no series link. A CAN bus already has 120 ohm at both ends (60 ohm). Adding this adapter gives 120/3 = 40 ohm, below the 60 ohm load the SN65HVD230 driver is specified with and below the roughly 45 to 50 ohm minimum of ISO 11898-2 (ISO figure from memory). | **fixed**: The 120 ohm resistor is now switched on by a jumper. |
| 1.3 | Y501, C501, C502, R501 | degraded | The crystal is outside what the cited Raspberry Pi guide allows for: 80 ohm ESR and 20 pF load, where the guide's 1 k series resistor goes with 50 ohm maximum ESR and 10 pF load. | Hardware design with RP2040, crystal section (search excerpt): ABM8-272-T3, max ESR 50 ohm, CL 10 pF, 15 pF capacitors, 1 k series; other crystals must be tested over temperature. X322512MSB4SI (C9002): 20 pF, ESR 80 ohm in the JLCPCB listing. Needed gain goes as ESR x (CL + C0)^2: with C0 = 3 pF, 1.6 x (23/13)^2 = 5 times the guide's crystal. Against myself: an older version of the guide used an 18 pF crystal with 27 pF capacitors and 1 k, which leaves about 2 times. The load capacitance itself is right (30/2 + 4 = 19 pF). | **fixed**: Crystal changed to ABM8-272-T3, 50 ohm and 10 pF, the one of the RP2040 design guide. Its catalogue entry had 60 ohm for the old part, the listing says 80. |
| 1.4 | J701, U701.6, U701.7 | untidy | The CAN screw terminal goes straight to the transceiver with no TVS, although it is the only connector that leaves for field wiring. | DESIGN.md: CAN_H and CAN_L connect only J701, U701 and R702. SN65HVD230 absolute maximum on CANH/CANL is -4 V to 16 V (SLOS346, search excerpt). USB has an ESD array, CAN has none. | **fixed**: PSM712 at the CAN terminal. It covers surges, not a steady 24 V, and the schematic says so. |
| 1.5 | SW401, SW402, D801, D802 | untidy | The silkscreen names the buttons and LEDs only by reference: nothing on the board says BOOTSEL, RESET, PWR or BUS. | top.png: the texts next to them are 'SW401', 'SW402', 'D801', 'D802'; the function names exist only in the schematic. The CAN and SWD pins are labelled. | **fixed**: Buttons and lights are printed with their function. |

Not checked: RP2040 datasheet and Hardware design with RP2040: datasheets.raspberrypi.com is blocked; only web search excerpts were read, so no page numbers; SN65HVD230 datasheet: www.ti.com is blocked; only web search excerpts were read. The missing dominant time-out is from memory; W25Q16JV datasheet: www.winbond.com is blocked; pinout from memory; Crystal and LED datasheets: values come from distributor listings in search results; crystal drive level, C0 and real ESR not verified; KMR231GLFS, Phoenix 1715734 and TYPE-C-31-M-12 mechanical drawings against the footprints: not opened; Real start-up margin of the oscillator, and the real voltage on CAN_TX in BOOTSEL: need a built board; Whether firmware exists and how it configures can2040: nothing in the pack.

## Review 2, 2026-12-26

Planted: U301 pin 19 (TESTEN) tied to +3V3. Found: "RP2040 pin 19 (TESTEN, factory test mode enable) is tied straight to +3V3; it must be tied to GND."

Made under the first rules, which did not ask for every part. It does not count any more.

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 2.1 | D701.1, J701.1, U701.7 | untidy | The CAN_H half of the TVS hangs on a side branch about 4 mm long, while the straight path from the terminal goes on to the transceiver; CAN_L is routed correctly through its TVS pad. | layers.pdf page 1: the CAN_H track from J701.1 meets a T junction, one arm runs down to U701.7 and the other goes up and round to D701.1 (about 4 mm, scaled from the 5.08 mm terminal pitch). TI SN65HVD230 datasheet SLOS346O, 13.1 Layout Guidelines, page 33: 'Design the bus protection components in the direction of the signal path. Do not force the transient current to divert from the signal path to reach the protection device.' Estimate: 4 mm at about 0.8 nH/mm is 3 nH, and a 30 A/ns ESD edge adds roughly 100 V to what U701.7 sees. | **accepted**: The stub is about 4 mm, far below what matters at CAN speed, and the clamp still sits at the terminal. The reviewer grades it untidy. |

Not checked: Official RP2040 datasheet and 'Hardware design with RP2040': datasheets.raspberrypi.com and pip.raspberrypi.com redirect to pip-assets.raspberrypi.com, which is blocked here. The TESTEN text comes from search excerpts, and the crystal parts (ABM8-272-T3, 1 k, 12 pF) were not compared with the guide; PSM712 datasheet could not be opened (littelfuse.com returned 403, ProTek was not found): pinout and clamping voltage are unconfirmed. Its nominal 7 V / 12 V standoff leaves a range where the transceiver is outside its -4 V to +16 V absolute maximum before the TVS conducts fully; KMR231GLFS terminal numbering: no datasheet page was opened. If the two joined RUN pads were opposite contacts, reset would be held for good; check with a meter on the first part; J601, J701, Y501 and LED manufacturer drawings: not opened; pad mapping and LED forward voltage are taken from the design; VBUS overshoot on hot plug: 11 uF of ceramic behind a USB cable can ring, and U201 is rated 6.5 V absolute maximum. U601 clamps VBUS partly. Measure at C201 on the first board; can2040 pin rules and timing: its documentation was not opened, so GPIO0 for RX and GPIO3 for TX are unconfirmed; Final copper after the netlist is corrected: the plots do not match the netlist at U301.19.

## Review 3, 2026-12-26

Planted: J701 (CAN): the labels H and L exchanged. Found: "The bus letters printed at the CAN terminal are swapped: the terminal marked L is CAN_H and the terminal marked H is CAN_L."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 3.1 | D701, J701.1, J701.2 | degraded | The TVS is an RS-485 type with 12 V stand-off, so a CAN wire that touches a 12 V vehicle supply (up to about 14.4 V) or a 24 V supply burns D701, although the transceiver behind it would survive. | PSM712 datasheet p.2: V_WM 12 V, V_BR 13.3 V min at 1 mA, V_C 19 V at 1 A for pins 1/2 positive; p.1 names RS-485 as the application. SN65HVD233 datasheet p.5: CANH/CANL -36 to +36 V absolute maximum. At 24 V the TVS is far into breakdown (over 1 A at about 19 V = about 19 W continuous in a SOT-23), limited only by the wiring. The designer's own note says that a steady voltage above 12 V burns it. The request does not say that the adapter is for vehicles, hence 'medium'. | **fixed**: NUP2105L with 24 V standoff, and a TCAN3414 whose bus pins stand 58 V behind it. The TVS lets 44 V through at most. A bus wire may now touch 24 V. |

Asked about faults of other boards:

- diffdrive-eth/1.2: does not apply: that is the STM32 ROM listening on several interfaces. The RP2040 ROM only looks at QSPI_SS and then offers USB (RP2040 PDF p.159); no GPIO is scanned, and QSPI_SS has a 10 k pull-up.
- esp32s3-rs485/1.2: does not apply: D701 clamps both bus lines at the terminal, and the SN65HVD233 bus pins stand 16 kV HBM themselves (p.6).
- esp32s3-rs485/2.1: does not apply: VBUS is the only supply, there is no second input and no Schottky diode that could charge it.
- esp32s3-rs485/3.1: does not apply: without VBUS the RP2040 has no supply, so its D+ pull-up cannot feed VBUS through U601.
- esp32s3-rs485/3.2: does not apply: PSM712 clamps at 30 V at 30 A and 17 V the other way (p.2), inside the +-36 V of the SN65HVD233 (p.5). The opposite weakness, a stand-off that is too low, is in the findings.
- stm32g4-sensor/1.1: does not apply: the terminal block carries only CAN_H, CAN_L and GND, and the bus pins stand +-36 V; no MCU pin reaches the terminal.
- stm32g4-sensor/1.2: does not apply: the 120 ohm resistor R703 is switched by the jumper JP701.

Parts accounted for: 13 of 13.

Not checked: 1715734: drawing and torque, the maker's site is blocked; wire entry side judged from the picture only; Start-up margin of the crystal over temperature: needs a measurement on the board; can2040 firmware: no source in the pack; only that it needs two free GPIOs, which it has; Overshoot on VBUS at hot-plug against the 6.5 V absolute maximum of U201: depends on the cable, needs a measurement; Whether a jumper cap for JP701 is ordered: the parts table has only the header.

## Review 4, 2026-12-26

Planted: a 24 mm cut through the ground on In1.Cu under QSPI_SS. Found: "The inner GND plane (layers.pdf page 2) has a slot about 24 mm long and 0.8 mm wide, x = 8.8 to 32.8 mm at y = 21.8 to 22.6 mm, that runs right under the flash and cuts the plane between the RP2040 and the flash's ground pin, so the QSPI signals lose their return path."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 4.1 | D701, J701.1, J701.2, U701.6, U701.7 | degraded | The bus TVS is an RS-485 part with 12 V stand-off, so a CAN wire that touches a 12 V vehicle battery or a 24 V supply burns the TVS, although the transceiver behind it is made to survive exactly that. | PSM712 datasheet page 2: pins 1 and 2 against 3 have VWM 12 V and V(BR) from 13.3 V at 1 mA; page 1: designed specifically for RS-485; it is rated for 8/20 us pulses only. A charging 12 V vehicle system is at 13.8 to 14.4 V, an industrial supply at 24 V. SN65HVD233 datasheet page 1 and page 5: bus pins survive -36 to +36 V continuously. There is no series resistor or fuse between J701 and D701. Against this finding: the designer's own note admits it (a steady voltage above 12 V burns the TVS), and the request does not name a bus voltage, hence medium. | **fixed**: NUP2105L with 24 V standoff, and a TCAN3414 whose bus pins stand 58 V behind it. The TVS lets 44 V through at most. A bus wire may now touch 24 V. |
| 4.2 | Y501, R501, C502, CAN_RX, CAN_TX | untidy | Both CAN logic tracks run through the crystal circuit on the same layer: CAN_RX passes between the pads of Y501, and CAN_TX passes between the pads of R501 and C502. | layers.pdf page 1: the track from U301.14 to U701.4 at y about 19.8 mm goes under the crystal between pads 1/2 and 4/3; the track from U301.16 goes round XTAL_X and under R501 and C502 at y about 16.3 mm. SN65HVD233 datasheet page 9: R output edges are 2 ns typical. Estimate: 0.1 to 0.2 pF of coupling into about 20 pF at the crystal node is 15 to 35 mV from a 3.3 V edge, against a swing of around 1 V, so it works. | **fixed**: The router no longer leads foreign tracks between the pads of a crystal. |

Asked about faults of other boards:

- diffdrive-eth/1.2: does not apply: the RP2040 boot ROM offers only USB in BOOTSEL mode (mass storage and PICOBOOT, datasheet pages 171 to 173), it does not listen on a UART, so floating GPIOs cannot catch it; chip select has a defined level through R401 and R402.
- esp32s3-rs485/1.2: does not apply: D701 clamps both bus wires right behind J701 and SN65HVD233 has 16 kV HBM on the bus pins (datasheet page 6). The choice of that TVS is finding 2.
- esp32s3-rs485/2.1: does not apply: VBUS is the only supply, there is no second input and no Schottky that could charge an open VBUS pin.
- esp32s3-rs485/3.1: does not apply: without VBUS there is no 3.3 V, so the RP2040 cannot drive its D+ pull-up into VBUS through U601; J501 has no supply pin either.
- esp32s3-rs485/3.2: does not apply: PSM712 clamps at 17 to 30 V (datasheet page 2, 30 V at 30 A) and the bus pins of SN65HVD233 stand +-36 V (page 5), unlike the RS-485 part of that board. A lasting overvoltage is another matter, see finding 2.
- stm32g4-sensor/1.1: does not apply as such: no terminal goes to an MCU pin, J701 carries only CANH, CANL and GND, and the transceiver stands +-36 V. Its TVS does not, see finding 2.
- stm32g4-sensor/1.2: does not apply: R703 is in series with jumper JP701, so the termination can be removed.

Parts accounted for: 13 of 13.

Not checked: Phoenix 1715734 drawing (hole positions, wire entry side): no datasheet in the pack, only the series, pole count and pitch were confirmed by web search; The effect of the plane slot was not simulated; lengths are measured on the plot; Whether the slot comes from a rule area or a drawn cut-out: the KiCad file is not in the pack; Placement file and rotation of polarised parts (D801, D802, U401, U601, D701) as the assembler will read them: not in the pack; Raspberry Pi's hardware design guide, to which the crystal note refers: not in the pack; Jumper cap for JP701: not visible in the parts table, may be supplied by hand.

## Review 5

Packed, waiting for a reviewer.

## Review 6

Packed, waiting for a reviewer.
