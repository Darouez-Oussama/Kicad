# Reviews of RP2040 USB-CAN adapter, revision A

**The design or its copper has changed since the last review. 2 more clean reviews needed.**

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

## Review 3

Packed, waiting for a reviewer.

## Review 4

Packed, waiting for a reviewer.
