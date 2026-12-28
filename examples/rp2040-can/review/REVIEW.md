# Reviews of RP2040 USB-CAN adapter, revision A

**The whole circuit, 7 blocks and their connections, was checked by an independent reviewer who found a planted fault (13 times over the versions of this board).**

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

## Review 5, 2026-12-27

Planted: U701 is a XL1050 instead of a TCAN3414DR. Found: "The CAN transceiver XL1050 is a 5 V part (TJA1050 type) but its VCC pin is on +3V3, and its pin 5, which the drawing calls SHDN, is really the Vref output and is tied straight to GND."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 5.1 | SW401, SW402, R401, R402, R403 | untidy | The ordered buttons are the standard silver version, specified for at least 1 mA, but BOOTSEL and RESET switch only about 0.35 to 0.4 mA. | KMR231GLFS.pdf p.1 (B-11): 'MINIMUM CURRENT 1 mA*; *For ULC version minimum current is 1 uA at 1.8 VDC'; the order code has no ULC. RESET: 3.3 V / 10k = 0.33 mA plus up to 0.07 mA from the 50 to 80k pull-up in the RP2040. BOOTSEL: 3.3 V / (1k + 10k parallel 50 to 80k) = 0.34 to 0.35 mA. | **fixed**: The buttons are now the low-current version KMR232NGULCLFS, specified down to 1 uA. |

Asked about faults of other boards:

- diffdrive-eth/1.2: does not apply: the RP2040 bootrom listens only on USB (RP2040.pdf p.158-159: flash boot, then the USB bootloader), there is no UART or CAN boot input that could float. USB D+/D- are driven by the host and QSPI_SS has a 10k pull-up. The shared part is only the push button.
- esp32s3-rs485/1.2: does not apply: D701 (NUP2105LT1G, IEC 61000-4-2 level 4, 350 W 8/20 us, p.1) sits from each bus wire to GND, 5.9 mm from terminal J701.1.
- esp32s3-rs485/2.1: does not apply: VBUS is the only supply; there is no second input and no diode that could charge VBUS while the USB cable is out.
- esp32s3-rs485/3.1: does not apply: with USB unplugged the RP2040 has no supply, so there is no D+ pull-up that could feed VBUS through U601. The SWD header has no supply pin either.
- esp32s3-rs485/3.2: does not apply as ordered: NUP2105 clamps at 40 V at 5 A and 44 V at 8 A (p.2), and the XL1050 allows +40 V DC and +/-100 V transients (p.3). It would apply to a replacement transceiver with a low bus rating, so choose one with +/-58 V such as the one in the U701 finding.
- stm32g4-sensor/1.1: does not apply: the terminal block carries only CAN_H, CAN_L and GND; no MCU pin goes to a field terminal.
- stm32g4-sensor/1.2: does not apply: JP701 is in series with R702, so the 120 ohm can be removed.
- stm32g4-sensor/4.1: does not apply: the part here is the real 24 V CAN type NUP2105 (VRWM 24 V, breakdown 26.2 V minimum, p.2), and the board's own highest supply is 5.5 V.
- stm32g4-sensor/5.1: does not apply: same reason, 24 V stand-off, and there is no supply wire in the CAN terminal; a 12 V bus supply that touches a wire stays below the stand-off.

Parts accounted for: 12 of 13.

Not checked: 1715734: maker's drawing (hole size, body depth, wire entry side): site blocked from here, no file in the pack; Overshoot on VBUS when a live USB-A to C cable is plugged into 10 uF of ceramic (LDO absolute maximum 6.5 V): depends on the cable, needs a measurement; Crystal start-up margin and frequency over temperature: need a measurement on the finished board; CAN timing of can2040 with the chosen transceiver, and all firmware; Emission and immunity.

## Review 6, 2026-12-27

Planted: a 24 mm cut through the ground on In1.Cu under QSPI_SD1. Found: "The ground plane directly under the parts (layer 2) is cut by a diagonal slot about 0.8 mm wide and 24 mm long that runs under the flash U401 and between it and the RP2040, and QSPI_SD1, QSPI_SD2, QSPI_SS, CAN_TX and CAN_RX on the top layer all cross it."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 6.1 | SW401, SW402, R401, R402, R403 | untidy | The BOOTSEL and RESET switches carry only about 0.3 mA, below the 1 mA minimum that the maker gives for the standard silver contacts of KMR231GLFS. | KMR 2 datasheet p. B-11 (page 1): minimum current 1 mA, except the ULC version, 1 uA at 1.8 V. BOOTSEL: 3.3 V / (10k + 1k) = 0.30 mA; RESET: 3.3 V / 10k = 0.33 mA; the RP2040's own 50 to 80k pull-ups (RP2040 datasheet, table 630) add under 0.07 mA. | **fixed**: The same as 5.1: the low-current version of the button. |

Asked about faults of other boards:

- diffdrive-eth/1.2: does not apply: the RP2040 boot ROM offers only USB in BOOTSEL mode and listens on no other receive pin; unused GPIOs have pull-downs in reset (RP2040 datasheet p. 629, 630).
- esp32s3-rs485/1.2: does not apply: D701 (NUP2105L) sits between the terminal and the transceiver, and the TCAN3414 itself stands +-10 kV IEC contact discharge (TCAN341x datasheet p. 4).
- esp32s3-rs485/2.1: does not apply: VBUS is the only supply, there is no VIN and no Schottky that could leak into VBUS.
- esp32s3-rs485/3.1: does not apply: without VBUS the RP2040 has no supply, so no D+ pull-up can feed VBUS through U601.
- esp32s3-rs485/3.2: does not apply: D701 clamps at 44 V at 8 A (NUP2105L datasheet p. 2) and the bus pins stand +-58 V (TCAN341x datasheet p. 4).
- stm32g4-sensor/1.1: does not apply: no terminal goes to an MCU pin; J701 carries only CANH, CANL and GND.
- stm32g4-sensor/1.2: does not apply: R702 is in series with jumper JP701, so the termination can be left out.
- stm32g4-sensor/4.1: does not apply: the TVS is a CAN type with 24 V stand-off and the highest supply on the board is 5.5 V. A 12 V vehicle wire is inside it; a 28 V one is not, which the notes say.
- stm32g4-sensor/5.1: does not apply: same reason, 24 V stand-off and no supply above 5.5 V on the board or on J701.

Parts accounted for: 13 of 13.

Not checked: Phoenix's drawing for 1715734: not fetched, so hole size and body outline were taken from the footprint.; Raspberry Pi's hardware design guide: the host is blocked, so the note that the crystal and the 1k come from it was not confirmed there.; How much margin the QSPI bus really loses through the slot: needs a field solver or a measurement at the clock the firmware will use.; Firmware: none in the pack..

## Review 7, 2026-12-27

Planted: a 24 mm cut through the ground on In1.Cu under QSPI_SD2. Found: "The GND plane on the second copper layer, the only solid reference directly under the top-layer tracks, is cut by a diagonal slot about 24 mm long and 0.8 mm wide, from about (20.5, 37.0) to (37.6, 19.9) mm, straight under the flash U401 and across QSPI_SD1, QSPI_SD2, QSPI_SS, BOOTSEL and CAN_RX."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 7.1 | C310, U301.50 | untidy | C310, the 100 nF capacitor meant for DVDD pin 50, is 3.4 mm away in a straight line but about 9 mm along the copper: from pin 50 back under the chip, down a via, along the bottom layer and up another via. | layers.pdf pages 1 and 4: pin 50 goes to the via at about (20.5, 22.2), then the +1V1 track on B.Cu to the via at about (24.5, 24.7) next to C310, roughly 2.3 + 6.4 + 0.7 mm. RP2040 datasheet 2.9.2 (PDF page 180): 100 nF close to each DVDD pin. DESIGN.md lists 3.4 mm against 2.8 mm wanted. | **fixed**: In the new placement both DVDD capacitors stand within the 2.8 mm that were asked for. |

Asked about faults of other boards:

- diffdrive-eth/1.2: does not apply: the RP2040 has no serial bootloader pins to float; the boot choice is QSPI_SS, which has a 10 k pull-up, and the bootloader speaks USB only on its own pins.
- esp32s3-rs485/1.2: does not apply: D701 (NUP2105L, IEC 61000-4-2 level 4, 8 A 8/20 us) is on the cable lines, and the TCAN3414 bus pins stand 10 kV IEC 61000-4-2 themselves (page 4).
- esp32s3-rs485/2.1: does not apply: USB is the only supply, there is no VIN and no diode that could charge an open VBUS.
- esp32s3-rs485/3.1: does not apply: without VBUS the RP2040 has no supply, so its D+ pull-up cannot feed VBUS through U601.
- esp32s3-rs485/3.2: does not apply: the TVS clamps at 44 V maximum at its rated 8 A (NUP2105L page 2), below the +-58 V of the TCAN3414 bus pins (page 4).
- stm32g4-sensor/1.1: does not apply: there are no analogue or 30 V inputs; J701 carries only CAN and GND.
- stm32g4-sensor/1.2: does not apply: R702 is only connected when a cap is on JP701.
- stm32g4-sensor/4.1: does not apply: the NUP2105L has 24 V stand-off (page 2) and the board's own highest supply is 5.5 V.
- stm32g4-sensor/5.1: does not apply: same as 4.1, 24 V stand-off, and no supply above 5.5 V on this board.
- esp32s3-rs485/7.1: does not apply: the buttons are the ULC version, specified from 1 uA (KMR2 page B-17), and carry 0.29 to 0.32 mA.

Parts accounted for: 13 of 13.

Not checked: The effect of the plane slot was not simulated or measured, so how often the flash or CAN fails is not known; 1715734: the maker's data sheet was not opened, only a search summary of it; can2040: its documentation is not in the pack, so limits on pin choice or clock were not checked; USB inrush: 11 uF nominal on VBUS plus about 12 uF behind an LDO without a stated soft start may exceed the 10 uF of USB 2.0; the specification is not in the pack and the capacitors lose value under voltage, so this is not listed as a finding; Overshoot on VBUS when a cable is plugged in, against the 6.5 V maximum of U201: depends on cable and source, needs a measurement; Crystal start-up over temperature: needs a test on the board; Exact land patterns against the package drawings: the brief says a machine did this.

## Review 8, 2026-12-27

Planted: R602 is 51k instead of 5.1k. Found: "The CC2 pull-down R602 is 51 k instead of 5.1 k, so with a USB-C to USB-C cable plugged in one of its two orientations the host does not see a device and never switches VBUS on."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 8.1 | C201, C601, C202, U201 | untidy | The board puts more capacitance on VBUS at plug-in than the 10 uF that USB 2.0 allows a device without inrush limiting. | Directly on VBUS: C201 10 uF + C601 1 uF = 11 uF nominal. Behind U201: C202 10 uF + C311 1 uF + ten 100 nF on +3V3 = 12 uF nominal, about 95 uC in all against 50 uC for 10 uF at 5 V. USB 2.0 section 7.2.4.1 (known from TI and NXP notes that quote it, the specification itself was not opened) limits the load to 10 uF parallel to 44 ohm and counts what is visible through the regulator. U201 has no controlled soft start: start-up time 150 us typical, AP7361C datasheet page 5, current limit 1.5 A, page 1. DC bias lowers the real 25 V 0805 parts, so the true excess is smaller than the nominal one. | **fixed**: 1 uF and 4.7 uF at the regulator, as its datasheet asks. The whole charge behind the plug is now calculated: 32 uC of the 50 that USB allows. |

Asked about faults of other boards:

- diffdrive-eth/1.2: does not apply: that is the STM32 ROM listening on several interfaces. The RP2040 boot ROM is entered through QSPI_SS (SW401) and offers USB only, so no floating receive pin can capture it.
- esp32s3-rs485/1.2: does not apply: the CAN lines have the TVS D701 (NUP2105L, 8 A 8/20 us) and the transceiver itself stands +/-10 kV IEC 61000-4-2 on the bus pins (TCAN3414 page 4).
- esp32s3-rs485/2.1: does not apply: USB is the only supply, there is no second input and no Schottky diode that could charge VBUS.
- esp32s3-rs485/3.1: does not apply: without VBUS there is no +3V3, so the RP2040 cannot pull D+ up and feed VBUS through U601.
- esp32s3-rs485/3.2: does not apply: D701 clamps at 44 V at its rated 8 A (NUP2105L page 2), below the +/-58 V of the TCAN3414 bus pins (page 4).
- stm32g4-sensor/1.1: does not apply: there are no field inputs to ADC or GPIO pins; the terminal carries only CAN_H, CAN_L and GND.
- stm32g4-sensor/1.2: does not apply: the 120 ohm resistor R702 is in series with jumper JP701 and can be taken out of circuit.
- stm32g4-sensor/4.1: does not apply: the TVS is the CAN type NUP2105L with 24 V stand-off, and the highest supply on this board is 5.5 V. Only a bus wire on a 24 V system's supply (above 26 V) would burn it, which the design notes say.
- stm32g4-sensor/5.1: does not apply: same reason, 24 V stand-off against a 5.5 V board supply and a 12 V vehicle.
- esp32s3-rs485/7.1: does not apply: these are KMR232NGULCLFS, the ULC low-current version, specified from 1 uA, and they carry about 0.3 mA.

Parts accounted for: 12 of 13.

Not checked: 1715734: no datasheet, so drill, wire range and height were not verified; USB Type-C and USB 2.0 specifications were not opened; their limits are taken from ST AN5225, the onsemi FUSB302T datasheet and maker notes that quote them; Crystal start-up margin over temperature and the real stray capacitance need a measurement on a board; That can2040 accepts GPIO0 for RX and GPIO10 for TX is from memory (it takes any GPIO); firmware is not in the pack; DC bias curves of the 10 uF capacitors, because their exact maker's numbers are not given.

## Review 9, 2026-12-27

Planted: U201 is a AP7361C-18E-13 instead of a AP7361C-33E-13. Found: "The regulator ordered for the +3V3 rail, AP7361C-18E-13, is the fixed 1.8 V version, so the whole 3.3 V rail comes up at 1.8 V."

No other findings.

Asked about faults of other boards:

- diffdrive-eth/1.2: does not apply: that is an STM32 ROM bootloader that listens on several serial pins. The RP2040 boot ROM offers only USB (mass storage and PICOBOOT), entered by QSPI_SS low, and that pin has a pull-up (R401).
- esp32s3-rs485/1.2: does not apply: D701 (NUP2105L) sits on CAN_H and CAN_L between the terminal and the transceiver, and the transceiver itself stands 10 kV on the bus pins (TCAN3414DR.pdf p.4).
- esp32s3-rs485/2.1: does not apply: VBUS is the only supply; there is no second input and no diode that could charge an open VBUS pin.
- esp32s3-rs485/3.1: does not apply: the RP2040 is powered only from VBUS, so its D+ pull-up is dead when VBUS is absent and cannot feed VBUS through U601.
- esp32s3-rs485/3.2: does not apply: NUP2105L clamps at 44 V maximum at 8 A (p.2), and the TCAN3414 bus pins stand +-58 V (p.4).
- stm32g4-sensor/1.1: does not apply: there are no analogue or 30 V inputs; J701 carries only CAN_H, CAN_L and GND.
- stm32g4-sensor/1.2: does not apply: the 120 ohm goes through jumper JP701, and the note says to fit it only at the two ends of the bus.
- stm32g4-sensor/4.1: does not apply: this TVS has 24 V stand-off (NUP2105LT1G.pdf p.2), and the board has no supply above 5.5 V.
- stm32g4-sensor/5.1: does not apply: same reason, 24 V stand-off, and there is no supply wire on the CAN terminal.
- esp32s3-rs485/7.1: does not apply: the ULC version is ordered, specified from 1 uA (KMR232NGULCLFS.pdf p.1); the circuits give about 0.3 mA.

Parts accounted for: 13 of 13.

Not checked: VBUS overshoot when a live cable is plugged in, against the 6.5 V absolute maximum of the AP7361C: it depends on the cable, and the clamp in U601 (up to 11 V at 1 A) does not guarantee 6.5 V. Measure it on the first board.; Crystal start-up margin and frequency: the stray capacitance is an estimate; measure on the first board.; Drawing of the 1715734 (body, wire side, pin length): no datasheet in the pack; only product data from a web search was read.; can2040 pin and clock requirements: its documentation is not in the pack; I know of no restriction that GPIO1 and GPIO4 break.; Pads against the datasheets, clearances, voltage drop and track heating: the brief says these were checked by machine..

## Review 10, 2026-12-27

Planted: C502 is 120p instead of 12p. Found: "The crystal's load capacitor on the XOUT side, C502, is 120 pF, ten times the 12 pF of C501 and far from what a crystal with 10 pF load capacitance needs, so the RP2040's 12 MHz oscillator has too little gain to start reliably, if it starts at all."

No other findings.

Asked about faults of other boards:

- diffdrive-eth/1.2: does not apply: the RP2040 boot ROM offers USB and, through the QSPI pins, flash; no spare GPIO is a boot interface, and GPIOs have pull-downs at reset.
- esp32s3-rs485/1.2: does not apply: D701 (NUP2105L) protects the terminal, and the transceiver itself stands 10 kV to IEC 61000-4-2 (TCAN3414DR.pdf p.4).
- esp32s3-rs485/2.1: does not apply: USB is the only supply; no second source and no Schottky can charge an open VBUS.
- esp32s3-rs485/3.1: does not apply: without VBUS the RP2040 has no supply, so its D+ pull-up cannot feed VBUS through U601.
- esp32s3-rs485/3.2: does not apply: the TVS clamps at 44 V at most at 8 A (NUP2105LT1G.pdf p.2), the transceiver's bus pins stand 58 V (TCAN3414DR.pdf p.4).
- stm32g4-sensor/1.1: does not apply: J701 carries only CAN and GND; no terminal goes to an ADC pin.
- stm32g4-sensor/1.2: does not apply: the 120 ohm resistor R702 is in series with jumper JP701.
- stm32g4-sensor/4.1: does not apply: NUP2105L is a CAN type with 24 V stand-off (p.2), and the board's highest supply is 5.5 V. A 12 V wire on the bus does not burn it; the notes warn above 24 V.
- stm32g4-sensor/5.1: does not apply: same reason, 24 V stand-off and no supply above 5.5 V on the board.
- esp32s3-rs485/7.1: does not apply: these are the ULC version, 1 uA minimum at 1.8 V (KMR232NGULCLFS.pdf p.1), and get about 0.3 mA.

Parts accounted for: 13 of 13.

Not checked: Overshoot on VBUS when a live USB-A to C cable is plugged in: with an assumed 0.6 to 1 uH and 0.3 to 0.5 ohm of cable and port against 1.6 uF of ceramic, a simple RLC estimate gives 7 to 8 V, above the 6.5 V absolute maximum of the AP7361C (p.4); U601 breaks down from 6 V but may clamp as high as 11 V at 1 A. The cable values are assumptions, so measure it at first power-up; a 10 uF electrolytic or a 0.5 ohm resistor would damp it (keep total capacitance on VBUS within the USB limit of 10 uF); Start-up of the oscillator by measurement or with the maker's model: RP2040.pdf gives no transconductance, and Raspberry Pi's hardware design guide could not be fetched; 1715734 hole and body dimensions: no datasheet could be fetched; Firmware.

## Review 11, 2026-12-27

Planted: a 24 mm cut through the ground on In1.Cu under QSPI_SD3. Found: "The GND plane on the first inner layer (layers.pdf page 2) is cut by a 0.8 mm wide, about 24 mm long diagonal slot that runs exactly between the RP2040 and the flash, so all six QSPI tracks, the clock included, cross a gap in their only close reference plane."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 11.1 | D701.2, J701.2, JP701.2, U701.6 | untidy | On CAN_L the TVS sits at the far end of the track: the wire goes from the terminal to the jumper, then to the transceiver pin, and only then another 9 mm to D701.2, so a discharge reaches U701 before the TVS. | layers.pdf page 1: J701.2 to JP701.2 (about 9.4 mm), to U701.6 (about 6 mm), to D701.2 (about 9 mm), some 24 mm in all, while CAN_H reaches D701.1 in a few mm. DESIGN.md: D701 to J701.2 is 9.4 mm against 9 mm wanted, as the crow flies. TCAN3414DR.pdf page 29, 8.5.1: place the protection close to the bus connector, in the direction of the signal path, and do not force the transient current to divert from the path. Against a higher grade: the bus pins of the TCAN3414 stand +-10 kV contact discharge to IEC 61000-4-2 by themselves (page 4), and for slow 8/20 us surges the extra 9 mm do not matter. | **accepted**: Right, and it stays: the bus pins of the TCAN3414 stand 10 kV by themselves, and slower surges do not notice 9 mm of track. After the third such remark every build measures it and warns above 6 mm. |

Asked about faults of other boards:

- diffdrive-eth/1.2: does not apply: the RP2040 boot ROM listens on USB only (RP2040.pdf section 2.8), no UART pin can catch it, and unused GPIOs reset to pull-down
- esp32s3-rs485/1.2: does not apply: D701 (NUP2105L) is fitted on the CAN wires; for its routing see the second finding
- esp32s3-rs485/2.1: does not apply: USB is the only supply, there is no VIN and no Schottky that could charge VBUS
- esp32s3-rs485/3.1: does not apply: without USB the RP2040 has no supply, so its D+ pull-up cannot feed VBUS through U601
- esp32s3-rs485/3.2: does not apply: the NUP2105L clamps at 44 V at 8 A, the TCAN3414 bus pins stand +-58 V
- stm32g4-sensor/1.1: does not apply: the board has no analogue or field inputs besides CAN
- stm32g4-sensor/1.2: does not apply: the termination R702 is switched by jumper JP701
- stm32g4-sensor/4.1: does not apply: the CAN TVS has 24 V working voltage and the connector carries no supply
- stm32g4-sensor/5.1: does not apply: 24 V working voltage, breakdown 26.2 V at least (NUP2105LT1G.pdf page 2), and no supply wire beside the bus on this board
- esp32s3-rs485/7.1: does not apply: the ULC version is ordered, 1 uA minimum, against 0.29 mA and 0.32 mA
- esp32s3-rs485/10.1: does not apply: R702 is a 2 W 2512 resistor; 14.5 V would put 1.75 W into it, and there is no supply on the neighbouring terminal

Parts accounted for: 13 of 14.

Not checked: Phoenix 1715734 against its drawing: no datasheet in the pack; Overshoot on VBUS when a live USB-A to C cable is plugged in: with only 2 uF of ceramic it can come near or above the 6.5 V absolute limit of U201 with a low-resistance cable, and U601 is only specified at 11 V for 1 A. It depends on cable and host, so measure it at the first power-up; Rotation of D801 and D802 and of the ICs in the assembler's placement file: the file is not in the pack; How far the flash clock can really be raised with the slot in place: needs a measurement or a field solver; Start margin of the crystal over temperature: needs a measurement.

## Review 12, 2026-12-27

Planted: C501 is 120p instead of 12p. Found: "C501, the load capacitor on the crystal's XIN side, is 120 pF instead of about 12 pF (its partner C502 is 12 pF), so the 12 MHz oscillator is badly overloaded and lopsided and cannot be relied on to start."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 12.1 | D701.2, U701.6, J701.2, JP701.2 | untidy | The CAN_L track runs from the terminal through JP701.2 to the transceiver pin first and only then on to the TVS, so D701.2 hangs on a stub of roughly 10 mm behind the pin that it should protect (CAN_H is routed correctly past the TVS). | layers.pdf p.1: J701.2 -> JP701.2 -> U701.6 -> D701.2. DESIGN.md: D701 to J701.2 is 9.4 mm against 9 mm wanted. About 10 nH of stub at 30 A/ns is some 300 V for the first nanosecond of a contact discharge. It is not worse than untidy because TCAN3414DR.pdf p.4 gives the bus pins their own +-10 kV IEC 61000-4-2 rating and +-58 V, and the inductance does not matter for an 8/20 us surge. | **accepted**: The same remark as 11.1, with the same answer. |

Asked about faults of other boards:

- diffdrive-eth/1.2: does not apply: the RP2040 enters USB boot through QSPI_SS (R401 pull-up, SW401) and its ROM does not listen on UART pins; spare GPIOs have pull-downs in reset
- esp32s3-rs485/1.2: does not apply: D701 (NUP2105L) protects both bus wires, and the TCAN3414 has +-10 kV IEC of its own. See the untidy finding for the CAN_L routing
- esp32s3-rs485/2.1: does not apply: VBUS is the only supply, there is no second input and no diode that could leak into VBUS
- esp32s3-rs485/3.1: does not apply: without VBUS the RP2040 has no supply, so nothing can pull D+ up and feed VBUS through U601
- esp32s3-rs485/3.2: does not apply: the TVS clamps at 44 V max at 8 A (NUP2105LT1G p.2) and the TCAN3414 bus pins stand +-58 V (p.4)
- stm32g4-sensor/1.1: does not apply: there are no field inputs on MCU pins, only the CAN bus through the transceiver
- stm32g4-sensor/1.2: does not apply: the termination goes through jumper JP701
- stm32g4-sensor/4.1: does not apply: NUP2105L has 24 V stand-off (p.2), and the board has no supply above 5.5 V
- stm32g4-sensor/5.1: does not apply: same as 4.1, 24 V stand-off, above a 12 V vehicle or machine supply
- esp32s3-rs485/7.1: does not apply: the switches are the ULC version, minimum 1 uA (KMR232NGULCLFS p.1), and get about 0.3 mA
- esp32s3-rs485/10.1: does not apply: R702 is a 2 W 2512 part; 14.5 V gives 1.75 W, and the limit is 15.5 V

Parts accounted for: 13 of 14.

Not checked: 1715734 body, drill and pin position: no datasheet in the pack and the maker's site is blocked; Real gain of the RP2040 oscillator: the datasheet gives no transconductance, so whether a given board starts with 120 pF can only be measured. The hardware design guide could not be fetched; Firmware: can2040 timing and pin choice were only considered in principle; Order codes given only by value (capacitors, 0603 resistors).

## Review 13, 2026-12-27

Planted: R601 is 51k instead of 5.1k. Found: "R601, the pull-down on CC1, is 51k instead of 5.1k (R602 on CC2 is the correct 5.1k), so a USB-C source does not recognise the adapter when the plug connects CC1 and never switches VBUS on."

No other findings.

Parts accounted for: 1 of 1.

Not checked: RP2040, W25Q16JV, ABM8-272-T3, NUP2105L and connector datasheets are not in the folder; the RP2040 hardware guide could not be downloaded (network rule). Their pins were compared from memory only; The USB Type-C specification itself was not opened; the CC limits are taken from the TI TUSB320 datasheet; Stability of the LDO at 3.3 V output: the datasheet shows the stability plan only for 5 V and 1.2 V (p. 14); 4.7 uF is inside both; Layout: copper area at the LDO tab, distance of C201 and C202, and the GPIO choice for CAN_TX, CAN_RX and LED_BUS do not exist yet.

## Review 14, 2026-12-28

Planted: Y501 is a 25MHz crystal instead of 12MHz. Found: "Y501 is a 25 MHz crystal, but the RP2040 oscillator takes 1 to 15 MHz only and its USB boot ROM needs exactly 12 MHz."

No other findings.

Asked about faults of other boards:

- diffdrive-eth/1.2: does not apply: that is an STM32 boot ROM listening on several serial pins. The RP2040 boot ROM tries the flash, then USB (RP2040.pdf 2.8.1), and unused GPIOs are not boot interfaces. The buttons here are the ULC type.
- esp32s3-rs485/1.2: does not apply: D701 (NUP2105LT1G) sits between J701 and U701 on both wires.
- esp32s3-rs485/2.1: does not apply: there is no second supply and no Schottky; VBUS is the only input.
- esp32s3-rs485/3.1: does not apply: the RP2040 is powered only from VBUS, so there is no D+ pull-up while VBUS is absent. A debug probe left connected without USB is listed under not_checked.
- esp32s3-rs485/3.2: does not apply: D701 clamps at 44 V at its rated 8 A (NUP2105LT1G p. 2), below the 58 V of the bus pins (TCAN3414DR p. 4).
- stm32g4-sensor/1.1: does not apply: J701 carries only CAN_H, CAN_L and GND. No connector wire goes to an ADC pin.
- stm32g4-sensor/1.2: does not apply: JP701 switches the termination R702.
- stm32g4-sensor/4.1: does not apply: D701 is the CAN type with 24 V stand-off, and the board's supply is 5.5 V at most.
- stm32g4-sensor/5.1: does not apply: 24 V stand-off, 26.2 V minimum breakdown (NUP2105LT1G p. 2), above 14.5 V.
- esp32s3-rs485/7.1: does not apply: KMR232NGULCLFS is the ULC version, 1 uA minimum, and carries about 0.3 mA.
- esp32s3-rs485/10.1: does not apply: R702 is a 2 W 2512 resistor; 14.5 V across it gives 1.75 W.

Parts accounted for: 14 of 14.

Not checked: Crystal ESR, drive level and tolerance: no maker's number is given; Phoenix 1715734 against its own datasheet: only a search summary was seen; Whether KT-0603G and KT-CITAPG are the same LED; The boot ROM's own PLL settings: taken to be the same as the SDK's 12 MHz settings. The datasheet's 12 MHz requirement does not depend on this; Debug probe connected while USB is unplugged: it could feed +3V3 through the RP2040's pins, and VBUS through the regulator. Not calculated, needs a measurement; 24 V vehicle systems: a steady voltage above 24 V on a CAN wire burns D701, as the design notes say. The request does not mention such a system; Firmware: can2040 pin choice and timing were not tried.
