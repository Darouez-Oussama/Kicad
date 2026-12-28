# Reviews of ESP32-S3 RS-485 gateway, revision A

**The whole circuit, 8 blocks and their connections, was checked by an independent reviewer who found a planted fault (12 times over the versions of this board), and what has changed since by 3 more.**

Made by `boardc review`. Every review was done by an agent that had not seen the design conversation or the other reviews. One fault was planted in each
pack: a reviewer who misses it is replaced.

Asked separately about faults of other boards:

- greenhouse/1.1: does not apply. The board has no switched load output: no AO3400A or other low-side MOSFET, and no pump or fan terminal. The shared part 1715721 is J201 here, the power input (pad 1 VIN_IN to F201.1, pad 2 GND). A short across J201 is fed by the adapter through its own cable and does not pass through a part of the board; D301 (K = VSYS, A = VIN) blocks C401 and the USB supply from feeding back into it. The only MOSFET, Q201 AO4407A, is the reverse-polarity switch in series with VIN behind the 1 A fuse F201, not an output switch. Every output that can be shorted outside is limited by a chip: J801.2 (+3V3) by U401 AP63203, high-side limit 2.5 to 3.1 A (datasheet p. 5), hiccup after 2 ms with 16 ms off (p. 11) and thermal shutdown; J701.1/.2 (RS485_A/B) by U701 THVD2450, IOS +-250 mA for -70 to +70 V (p. 6) with fold-back and thermal shutdown (p. 12). J601 VBUS is never driven by the board (D302 blocks).
- greenhouse/1.2: applies. Same block: J201.1 - F201 - Q201 (D to S) - VIN, with D201 SMBJ15A from VIN (pad 1) to GND (pad 2). J201 is a screw terminal that takes the wires of any adapter; only the print 'VIN 9-14.5V' warns, and '12 V, never 24 V' is an assumption in BRIEF.md. Q201 conducts for correct polarity (gate to GND through R201, D202 limits VGS) and nothing disconnects on overvoltage. SMBJ15A p. 2: breakdown 16.7 to 18.5 V, 24.4 V at 24.6 A, so 24 V always, and 19 V as well, drives D201 into conduction. p. 1 and fig. 6: 5 W at a lead temperature of 75 C on an infinite heat sink, i.e. about 0.27 A at 18 V. The difference from the other board is the fuse: F201 is 1 A (0451001), not 5 A. It narrows the fault but does not remove it: Littelfuse 451 p. 1 guarantees at least 4 hours at 100 % and opening within 5 s only at 200 % (2 A). A 24 V adapter limited to 0.5 to 1 A therefore puts about 9 to 19 W into D201 continuously and F201 never opens; between 1 and 2 A opening is not guaranteed. At 2 A, about 37 W may last up to 5 s (up to 185 J), while fig. 2 (p. 4) allows about 0.2 kW for 10 ms (2 J), so D201 can fail before the fuse opens. Only a stiff supply of roughly 10 A opens F201 in milliseconds (melting I2t 0.60 A2s, p. 2). The parts behind D201 would stand 24 V (AP63203 32 V operating, p. 4; C401 and C402 50 V): the part that overheats is D201. CALCULATIONS.md treats 24.4 V only as a surge and has no line for a steady overvoltage.
- greenhouse/3.1: does not apply. The bench asks this of every board now ("a short to ground"), and it is met here in 1 place. No agent was asked.

## Review 1, 2026-12-26

Planted: D302 turned round. Found: "D302 is reversed in the netlist and the schematic: its cathode is on VBUS and its anode on VSYS, so USB cannot feed the board and VIN is driven out of the USB-C connector."

Made under the first rules, which did not ask for every part. It does not count any more.

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 1.1 | R704, R705, R703, U701.6, U701.7 | degraded | The 680 ohm bias resistors do not hold a normally terminated idle bus above the receiver's guaranteed 200 mV threshold. | With 120 ohm at each end: 3.3 V x 60 / (60 + 2 x 680) = 139 mV (137 to 142 mV over 3.234 to 3.366 V), before any noise margin. The SP3485 receiver threshold is -0.2 to +0.2 V with 20 mV typical hysteresis (MaxLinear receiver table, read only as a web search extract of maxlinear.com document 22069; the PDF was blocked). TI's RS-485 guidance asks for 200 mV plus noise for such receivers (search extract). CALCULATIONS.md gets the same 139.4 mV but passes it against a 120 mV limit, on the note that parts 'read high above about 50 mV'; that is typical behaviour, not a guaranteed limit. With only this board's own terminator the bias is 268 mV and is fine, so a bench test will not show it. | **fixed**: Bias is now 2 x 390 ohm: 229 mV at the lowest supply with both terminations. The limit is 200 mV instead of 120 mV. |
| 1.2 | J701.1, J701.2, U701.6, U701.7 | degraded | The RS-485 field cable goes straight from the screw terminal to the transceiver with no surge or ESD protection, and the plain SP3485 is only a 2 kV part. | DESIGN.md: RS485_A holds only U701.6, J701.1, R703.1 and R704.2; RS485_B only U701.7, J701.2, R703.2 and R705.1. There is no TVS and no series resistance. The SP3485 is listed at +/-2 kV human body model (search extracts of a copy of the MaxLinear datasheet and of components101; the PDF was blocked, and some listings of other makers' SP3485 parts claim 15 kV). By contrast the VIN and USB connectors each have a clamp. | **fixed**: PSM712 surge protection at the terminal, 7 V and 12 V standoff. |
| 1.3 | R703 | untidy | The 120 ohm terminator is always connected, so the gateway can only be used at one end of the bus. | R703 is directly across RS485_A and RS485_B with no jumper. On a bus already terminated at both ends the load becomes 120/3 = 40 ohm, below the 54 ohm at which RS-485 drivers are specified, and the idle bias falls to 3.3 x 40 / (40 + 1360) = 94 mV. | **fixed**: The 120 ohm resistor is now switched on by a jumper. |

Not checked: Espressif module datasheet and design guidelines (host blocked): pin table, peak current and antenna clearance rest on memory and search extracts; MaxLinear SP3485 datasheet (host blocked): threshold and ESD come from search extracts, and absolute maximum bus voltage and open-input behaviour were not seen; AO4407A, SMBJ15A (Ruilon), SS14 (MDD), BZT52C12, 0451002.MRL and FNR5040S datasheets were not opened: ratings are the usual values for these types; USB-C, JST, Phoenix and KMR2 mechanical drawings: footprints were not compared with the makers' drawings; KT-0603G forward voltage: no datasheet, so LED brightness is not confirmed; Fuse behaviour during a sustained overvoltage: no time-current curve seen.

## Review 2, 2026-12-26

Planted: U701: RS485_RX and RS485_TX exchanged on pins 1 and 4. Found: "RO and DI of the RS-485 transceiver are swapped: the receiver output U701.1 (RO) is on RS485_TX, which is the ESP32 transmit output IO12, and the driver input U701.4 (DI) is on RS485_RX, which is the ESP32 receive input IO21."

Made under the first rules, which did not ask for every part. It does not count any more.

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 2.1 | D302, C601, J601.A4, U601.5 | degraded | While the board runs from VIN, the reverse leakage of Schottky D302 charges the open VBUS pin and nothing discharges it, so a USB-C host that checks for an empty VBUS may refuse to connect. | VSYS is about 14 V at 14.5 V in, 35 % of the SS14's 40 V. Vishay SS12-SS16 datasheet (88746) page 3 fig. 4, read off the curve: about 4 uA typical at 25 C and about 0.13 mA at 75 C; page 2 allows 0.2 mA at 25 C and 6 mA at 100 C at rated voltage. The only parts from VBUS to GND are C601 and U601 (USBLC6-2: 150 nA max at 5.25 V, breakdown from 6 V at 1 mA), so VBUS floats up to several volts. A USB-C source must see VBUS below vSafe0V (0.8 V) before it turns VBUS on. TI TPS25821 datasheet, OUT - DISCHARGE table: 800 mV 'not discharged' threshold and a bleed of only 90 to 250 kohm with no sink attached; 15 uA into 150 kohm is 2.3 V. Limits: the leakage of the fitted MDD part was not checked, the vSafe0V rule comes from search results and not from the USB specification, and hosts with an active discharge will not show the problem. | **fixed**: 4.7 k from VBUS to GND: 0.61 V left at 75 C, a source waits for less than 0.8 V. |
| 2.2 | R704, R705, J701.1, J701.2, D701 | untidy | The 390 ohm bias resistors are 0603, always connected and not protected, so putting the board's own 12 V supply wire on A or B burns them, even though the design notes only warn about 24 V. | R705 from B to GND: 12 V gives 0.37 W and 14.5 V gives 0.54 W. R704 from A to +3V3: 14.5 V gives (14.5 - 3.3)^2 / 390 = 0.32 W and pushes 29 mA into +3V3. An 0603 resistor is normally rated 0.1 W (the maker's rating is not in the pack), reached at 6.2 V on B, which is inside the -7 to +12 V RS-485 common-mode range. J201 and J701 are the same 5.08 mm screw terminal family, and supply and bus often share one cable. The bias also cannot be switched off, although CALCULATIONS.md says to fit it on one board of the bus only. | **fixed**: The bias resistors are gone. THVD1400 reads an idle bus as high by itself (V_IT+ at most -45 mV) and stands +-16 V on the bus pins. |
| 2.3 | J601, +3V3 | untidy | The 0.8 mm wide +3V3 track to the Qwiic connector runs on the top layer directly under the grounded metal shell of the USB-C connector, with only solder mask between them. | layers.pdf page 1: the +3V3 track from TP1003/D901 to R801/J801.2 passes at about x = 73.3 mm, between the front and rear shell slots of J601, whose body covers about x = 71 to 78 mm. J601.SH is GND. The HRO drawing could not be opened, so the clearance under the shell is not known. | **fixed**: The router no longer puts any track but ground on the top layer under the USB-C shell. |

Not checked: SP3485EN datasheet (maxlinear.com blocked): RO/DI pinout taken from equivalent TI parts and search results; bus pin absolute maximum not confirmed; ESP32-S3-WROOM-1 datasheet and hardware guidelines (espressif.com blocked): pin numbers, strapping behaviour and antenna clearance are from memory; AO4407A (aosmd.com blocked): pinout and 25 V gate limit not confirmed; PSM712 (ProTek and Littelfuse copies blocked): clamp voltage, steady-state power and pin 3 as common not confirmed; HRO TYPE-C-31-M-12 drawing: shell clearance and any keep-out under it; MDD SS14 leakage: the Vishay SS14 curve was used instead; USB Type-C specification text: the vSafe0V rule comes from search results and TI datasheets; Fuse, terminal, switch, inductor, resistor and LED maker datasheets; Radio performance, EMC and real temperatures: need a built board.

## Review 3, 2026-12-26

Planted: D201 turned round. Found: "The input TVS D201 (SMBJ15A, unidirectional) is drawn backwards: its cathode (pad 1, K) is on GND and its anode (pad 2, A) is on VIN, so it is a forward-biased diode straight across the 9-14.5 V input."

Made under the first rules, which did not ask for every part. It does not count any more.

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 3.1 | U601.5, U601.3, U601.4, U501.14, R301, J601 | degraded | When the board runs from VIN, the ESP32-S3's D+ pull-up feeds VBUS through the steering diode inside U601 and holds VBUS near 1.9 V, above the 0.8 V below which a USB-C source is allowed to switch its 5 V on. | USBLC6-2 datasheet DS4260 p.1 diagram and p.5 figure 5: a diode runs from each I/O pin to the VBUS pin; here pin 5 is on VBUS. ESP32-S3 datasheet v2.2 p.17-18: GPIO20 has USB_PU at reset and after reset. ESP32-S3 TRM v1.8 p.1257: the pull-up is 2.2 k (or 1.1 k). With R301 = 4.7 k the only load: (3.3 - 0.55) x 4.7 / (4.7 + 2.2) = 1.87 V, and 2.07 V with the designer's own 0.13 mA of D302 leakage. CALCULATIONS.md finds 0.611 V against the 0.8 V limit, but counts the D302 leakage only. ST AN5225 p.36: a source must measure vSafe0V, 'for certification purposes, vSafe0V must be checked'; FUSB303 datasheet p.9: vSafe0V threshold 0.8 V maximum. The USB Type-C specification itself was not opened. Counter-evidence: some source ports discharge VBUS actively while unattached (TPS65994AE), and USB-A to C cables are not affected, so the effect depends on the computer. | **fixed**: The ESD array's supply pin is off VBUS and has its own 100 nF, so the pull-up of D+ no longer reaches the port. |
| 3.2 | D701, U701.6, U701.7, J701 | degraded | The RS-485 TVS clamps above what the transceiver's bus pins survive and nothing limits the current that is left, although the design notes say that the TVS takes the surges on the cable. | THVD1400 datasheet SLLSF78B p.4: A and B absolute maximum +/-16 V. SM712-type TVS: 13.3 V minimum breakdown, 26 V at 17 A (8/20 us) on the +12 V side; these figures come from a web search summary of the Littelfuse and Semtech SM712 data, the ProTek PSM712 datasheet could not be opened. THVD1400 p.19 figure 8-5 and table 8-1 put a 10 ohm pulse-proof resistor in A and in B behind the same type of TVS, and p.20 guideline 7 asks for them when the TVS clamps above the bus rating. U701.6 and U701.7 go to J701 and D701 with no resistor. Also p.20 guideline 3: do not make the transient leave the signal path to reach the TVS; on the board A reaches D701.1 by a branch of about 7 mm by way of R703. ESD alone is covered: the chip has +/-12 kV contact protection of its own (p.4). | **fixed**: 10 ohm in A and B between the TVS and the transceiver, as TI's figure 8-5 shows, and the TVS is held closer to the terminal. |

Not checked: ProTek PSM712 datasheet: protekdevices.com and semtech.com are blocked, Littelfuse returned a web page instead of the PDF; pinout and clamp voltage are from general knowledge and a search summary; USB Type-C specification text on when a source may apply VBUS: not opened; ST AN5225 and the FUSB303 datasheet were used instead. How many computers refuse a port held at 1.9 V is not known; Forward voltage of the USBLC6 diode at 0.4 mA: the datasheet gives only 1.1 V maximum at 10 mA, 0.55 V was assumed; at 1.1 V the result is still 1.5 V. An 'ST compatible' copy may differ; Datasheets of the exact brands fitted for D201 (Ruilon), D301/D302 (MDD), D202, L401 and the LEDs: Vishay parts of the same type were read for the TVS and the Schottky; Littelfuse 451 fuse datasheet (web page instead of PDF): time to open and inrush margin not verified; C&K KMR2 and HRO TYPE-C-31-M-12 drawings: footprints and overhang at the board edge not compared with the maker's drawing; Radio effect of the USB pair that runs along the edge of the antenna clearance and under the module: cannot be calculated from this folder; EMC, and supply behaviour under real Wi-Fi transmit bursts: need a built board.

## Review 4, 2026-12-26

Planted: U401 pin 2 (EN) tied to GND. Found: "The enable pin of the 3.3 V buck (U401 pin 2, EN) is wired to GND in DESIGN.md and on schematic page 3, so the regulator is held in shutdown and +3V3 never comes up."

Made under the first rules, which did not ask for every part. It does not count any more.

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 4.1 | R301, D302, J601 | untidy | With the 9-14.5 V supply connected, the reverse leakage of D302 is held below the 0.8 V that a USB-C source waits for only by a typical curve; a leaky SS14 on a warm board exceeds it through the 4.7 k R301. | 0.8 V / 4.7 k = 170 uA allowed. Vishay SS14 datasheet 88746: page 3 figure 4, typical leakage at about 14 V (35 % of 40 V) and 75 C is roughly 0.13 mA, so 0.61 V. Page 2 guarantees only 0.2 mA at 25 C and 6 mA at 100 C at rated voltage, several times the typical curve at both temperatures. Three times typical at 75 C is 0.39 mA, so 1.8 V. The fitted part is from MDD, whose datasheet I could not open. | **accepted**: Typical leakage at 75 C leaves 0.61 V. A leaky part on a hot board only delays USB while the board already runs from its other supply. |
| 4.2 | R704, R705 | untidy | The 10 ohm resistors between the TVS and the RS-485 transceiver are specified only as '10 1% 0603', while the TI circuit the design cites requires pulse-proof parts. | TI THVD1400 datasheet SLLSF78B page 19, table 8-1: R1, R2 '10-ohm, pulse-proof thick-film resistor, CRCW0603010RJNEAHP', and page 20, layout guideline 7: 'Insert pulse-proof resistors into the A and B bus lines if the TVS clamping voltage is higher than the specified maximum voltage of the transceiver bus pins'. That is the case here: about 26 V (designer's figure) against +/-16 V (page 4). (26 - 16) V / 10 ohm = 1 A, about 10 W peak in a 0.1 W resistor. | **accepted**: The transceiver itself stands 12 kV contact discharge. Order pulse-proof CRCW0603010RJNEAHP when the port has to pass a surge test. |
| 4.3 | U501.13, U501.14, USB_DM, USB_DP | untidy | The USB pair is led diagonally under the module and around pad 40, where the outer track runs about 0.2 mm from the antenna clearance with no ground between them. | layers.pdf page 1: the pair crosses the top right corner of U501 at about y = 6.2 to 6.6 mm, and the copper-free antenna strip ends at y = 6.0 mm; the top ground is interrupted there. Espressif's ESP32 layout guide asks for the USB port and its lines to be as far from the antenna as possible. I read that only as a search extract, because the ESP32-S3 guidelines could not be opened. | **accepted**: USB is used to program the board, not while the radio range matters. The antenna clearance itself is free of copper. |

Not checked: Espressif ESP32-S3 hardware design guidelines: docs.espressif.com is blocked and documentation.espressif.com returned no text, so the antenna clearance and USB routing rules were not read at the source; PSM712 (ProTek): no datasheet opened, Littelfuse SM712 refused the download. Pins 1 and 2 as lines and 3 as common, and the 26 V clamp, rest on search extracts, on the schematic symbol and on the designer's note; SS14 from MDD: datasheet not opened, Vishay's was used instead; F201 (Littelfuse 451): datasheet refused, so inrush against its melting I2t was not verified; KT-0603G LED, FNR5040S4R7MT inductor, KMR231GLFS switches, TYPE-C-31-M-12, SM04B-SRSS-TB and Phoenix terminals: no datasheets opened; footprints judged from the pictures only; Whether a jumper cap for JP701 is ordered: the parts list shows only the header; Radio range, emissions and surge behaviour: need a measurement.

## Review 5, 2026-12-26

Planted: a 24 mm cut through the ground on B.Cu under USB_DP and USB_DM. Found: "The bottom ground plane is cut by a 24 mm long, 0.75 mm wide diagonal slot under the ESP32-S3 module, exactly across the USB D+/D- pair, so the pair has no reference plane where it crosses and its return current must go around the slot."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 5.1 | J601, D302, U401, J801.2 | untidy | From USB alone the 3.3 V budget of 0.7 A needs more than the 0.5 A that the board may take from an ordinary USB port, and the board can neither limit nor detect this because CC1/CC2 go only to 5.1k resistors. | DESIGN.md: +3V3 0.7 A, VBUS 0.5 A at 4.4 to 5.5 V. 0.7 A x 3.3 V / 0.88 = 2.63 W; / 3.96 V (VBUS 4.4 V less D302) = 0.66 A, or 0.58 A at 5.0 V. With 0.5 A the rail can give about 0.53 A at the low end; ESP32-S3 module datasheet p.28 table 6-4 gives 355 mA peak for Wi-Fi TX and the RS-485 driver up to 60 mA (THVD1400 p.5), which leaves about 0.1 A for the Qwiic connector. | **accepted**: The module draws at most 0.36 A at 3.3 V while it transmits, about 0.3 A from USB. Qwiic parts that need more than 0.2 A belong on the 9-14.5 V input. That is for the manual. |
| 5.2 | R704, R705 | untidy | The two 10 ohm resistors that must limit the surge left over by the TVS are ordinary 1% 0603 chips, while the TI circuit they are copied from asks for pulse-proof types. | THVD1400 datasheet p.18 table 8-1 (parts of figure 8-5): R1, R2 = 10 ohm pulse-proof thick film CRCW0603010RJNEAHP; p.19 item 7 says the same. PSM712 datasheet p.2: 30 V at 30 A 8/20 us (19 V at 1 A), more than the 26 V in the designer's note; bus pins stand 16 V (THVD1400 p.4). (30 - 16) / 10 = 1.4 A, about 20 W peak in a 0.1 W part. | **accepted**: Ordinary resistors stand ESD and small surges. Order the pulse-proof CRCW0603010RJNEAHP, same footprint, when the port has to pass a surge test. |
| 5.3 | SW501, SW502, R501, R502 | untidy | The buttons have silver contacts rated for at least 1 mA, but the 10k pull-ups let only 0.33 mA flow. | KMR2 datasheet p.1: silver (LFS) minimum current 1 mA, only the ULC version goes down to 1 uA; KMR231G LFS is the standard silver version. 3.3 V / 10k = 0.33 mA. On SW501 the discharge of C503 (1 uF) cleans the contact at each press; SW502 has no capacitor. | **accepted**: Reset and boot buttons are pressed a few times in a board's life, and a second press costs nothing. |

Asked about faults of other boards:

- diffdrive-eth/1.2: does not apply: that is an STM32 ROM that locks onto the first active interface. Here RXD0 (U501.36) is open but has an internal pull-up at reset (ESP32-S3 series datasheet, pin overview table: U0RXD WPU, IE), and the ESP32-S3 ROM offers UART0 and USB together in Joint Download Boot (module datasheet p.14).
- diffdrive-eth/2.1: does not apply: no motor or bridge. The 1 A fuse is at the input, and an overload on +3V3 is caught by U401 (3.1 A peak limit, then hiccup, AP63203 p.5 and p.11).
- diffdrive-eth/2.2: does not apply: no electrolytic capacitors. The input ripple of 0.7 A at 1.1 MHz is carried by the ceramic C401 (10 uF 50 V 1206) and C402.
- stm32g4-sensor/1.1: does not apply: J701 carries only RS-485. D701 (PSM712) and 10 ohm stand before U701, whose bus pins take +/-16 V; no field wire reaches the ESP32-S3. A steady supply voltage above 12 V on A or B would still destroy D701, which the designer states.
- stm32g4-sensor/1.2: does not apply: R703 (120 ohm) is in series with header JP701, open unless a jumper cap is fitted. The cap itself is not in the parts list.

Parts accounted for: 18 of 18.

Not checked: VBUS left by leakage of D302: 0.13 mA x 4.7k = 0.61 V uses the TYPICAL curve of the SS14 (p.3 fig. 4, 75 C). The guaranteed figure is 0.2 mA at 25 C and 6 mA at 100 C at 40 V (p.2), so a leaky diode on a hot board could pass the 0.8 V at which a USB-C source refuses to switch on. No maximum at 14.5 V is published. 2.2k for R301 would double the margin; Behaviour of U401 at 3.96 V in and full load (duty about 87 %, off time about 120 ns): the datasheet gives no minimum off time; Phoenix 1715721 and 1715734: drawing and wire range not seen, phoenixcontact.com is blocked from here; The datasheets of AO4407A and KT-0603G in the pack are for other parts (FDS9435A, KT-CITAPG): check that the order codes really fetch the parts named; Espressif's layout guide for the USB pair: docs.espressif.com is blocked from here; Radiated emission and actual USB error rate with the slot: needs a field solver or a built board; Real pulse rating of the 10 ohm 0603 that would be bought: no order code beyond '10 1% 0603'.

## Review 6, 2026-12-26

Planted: D301 (SS14) turned round. Found: "D301 is in backwards: its cathode (pad 1) is on VIN and its anode (pad 2) on VSYS, so the 9-14.5 V input is blocked and can never feed the buck converter."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 6.1 | R704, R705 | untidy | The 10 ohm resistors that must take what the TVS leaves of a surge are ordered as ordinary 1% 0603 parts, while the TI circuit they are copied from asks for pulse-proof ones. | THVD1400DR.pdf p.18, table 8-1: R1 and R2 are '10 ohm pulse-proof thick film', CRCW0603010RJNEAHP; p.19 layout rule 7 says the same. DESIGN.md orders '10 1% 0603'. With the designer's figures, (26 V - 16 V) / 10 ohm = 1 A, so about 10 W for some 20 us in a 0.1 W part. No pulse curve of the part that would be fitted is in the pack, so whether it survives is open. | **accepted**: The same remark as 5.2, with the same answer: a part choice for boards that must pass a surge test. |

Asked about faults of other boards:

- diffdrive-eth/1.2: does not apply: that was an STM32 bootloader. Here the ROM also listens on UART0 (module datasheet p.14), and RXD0 (pin 36) is not connected, but the chip has a weak pull-up on U0RXD at and after reset (ESP32-S3 series datasheet v2.2, table 2-1, p.17), so it idles high. IO0 has an outside 10k pull-up.
- diffdrive-eth/2.1: does not apply: no motor or other power output. J201 is only an input, 0.5 A behind a 1 A fuse; a short on 3.3 V is limited by U401 (peak 3.1 A at most, AP63203WU-7.pdf p.5).
- diffdrive-eth/2.2: does not apply: no electrolytic capacitors and no PWM load. C401 is a 10 uF 50 V ceramic that carries about 0.35 A rms at most, half of the 0.7 A load.
- stm32g4-sensor/1.1: does not apply: J701 goes to a transceiver, not to MCU pins. A and B have a TVS and 10 ohm in series, and U701 stands -16 to +16 V (THVD1400DR.pdf p.4). A steady 30 V would still destroy D701, but it is outside RS-485 and was not asked for.
- stm32g4-sensor/1.2: does not apply: R703 (120 ohm) is in series with jumper JP701, so termination can be left off on nodes that are not at the end of the bus.

Parts accounted for: 16 of 18.

Not checked: Phoenix 1715721 and 1715734: no datasheet could be fetched, so pin diameter, drill and order code are not confirmed; Pulse rating of the 10 ohm resistors: no maker is named; Radio performance, EMI and heat on the real board: need a prototype; DESIGN.md lists GND, 3V3, SDA, SCL as printed beside J801, but top.png shows only 'QWIIC' there; harmless because the plug is keyed.

## Review 7, 2026-12-27

Planted: D201 (SMBJ15A) turned round. Found: "The input TVS D201 is fitted backwards: its cathode is on GND and its anode on VIN, so the unidirectional SMBJ15A is a forward-biased diode straight across the supply."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 7.1 | SW501, SW502, R501, R502 | degraded | The two buttons are the standard silver-contact KMR2, specified for at least 1 mA, but the 10 k pull-ups give them only about 0.33 to 0.4 mA. | KMR231GLFS.pdf p.1 (B-11): minimum current 1 mA for silver and gold; only the ULC versions go down to 1 uA at 1.8 V. EN: 3.3 V / 10 k = 0.33 mA (the discharge of C503 helps for a moment). BOOT: 0.33 mA plus 3.3 V / 45 k of internal pull-up = 0.40 mA, with no capacitor. The limit is certainly missed; how often a press fails in practice is my estimate (rarely, since 3.3 V is far above the 20 mV minimum voltage). | **fixed**: The buttons are now the low-current version KMR232NGULCLFS, specified down to 1 uA. The pull-ups of 10 k stay. |
| 7.2 | U701, J701 | untidy | The THVD2450 is the 50 Mbps version with 5 ns edges, ten times faster than the UART of the ESP32-S3 can go; the pin-compatible, slew-limited THVD2410 suits a gateway on field wiring better. | THVD2450DR.pdf p.5: 50 Mbps against 500 kbps for the THVD2410; p.7: rise time 5 ns typical, 7 ns maximum, against 240 to 600 ns; p.3: same pinout. ESP32-S3 datasheet, UART controller section: 5 Mbps maximum. Stub that may be ignored = t_r / 10 x 0.2 m/ns = about 0.1 m at 5 ns, about 5 m at 280 ns. | **accepted**: The slew-limited THVD2410 in this package is out of stock at JLCPCB. The edges only matter for branches longer than 10 cm, and the schematic says to keep them short. |
| 7.3 | D302, J601, J801.2 | untidy | The 0.7 A the 3.3 V rail is designed for cannot be drawn from a default USB port, and nothing says how much a Qwiic device may take when the board runs from USB alone. | DESIGN.md budgets VBUS at 0.5 A and +3V3 at 0.7 A. 0.7 A x 3.3 V / 0.88 = 2.6 W, which is 0.66 A at VSYS 3.96 V (CALCULATIONS.md shows the same 0.66 A) and 0.58 A at 4.5 V, all of it through D302 from VBUS. 5.1 k on CC gives only the default 500 mA for certain, and CC is not measured. The board itself needs at most about 0.42 A at 3.3 V (module 355 mA peak, ESP32-S3-WROOM-1-N8R2.pdf p.17, plus about 60 mA for the RS-485 driver and the LEDs), about 0.36 A of VBUS, so only about 0.1 A is left for J801. | **accepted**: The schematic now says to leave 100 mA for the Qwiic connector when the board runs from USB alone. |

Asked about faults of other boards:

- diffdrive-eth/1.2: does not apply: the only other port that download mode listens on is UART0, and U0RXD (IO44, unconnected) has its internal pull-up on during and after reset (ESP32-S3 datasheet, table 2-1, PDF p.17), so it idles high.
- diffdrive-eth/2.1: does not apply: there is no motor or bridge. F201 is 1 A, U401 limits its own peak current at 3.1 A and goes into hiccup.
- diffdrive-eth/2.2: does not apply: there are no electrolytic capacitors and no motor ripple; C401, C402, C404 and C405 are ceramic.
- stm32g4-sensor/1.1: does not apply: J701 carries only the RS-485 bus into U701, which stands +-70 V (THVD2450DR.pdf p.4); no field wire reaches a pin of the ESP32-S3.
- stm32g4-sensor/1.2: does not apply: the 120 ohm R703 is in series with the header JP701 and is off without a jumper.
- rp2040-can/3.1: does not apply: D701 is the 24 V NUP2105L (26.2 V minimum breakdown, p.2), so 14.4 V is harmless. A 24 V system that runs up to 28 V would still burn it, which is outside what was asked for.
- rp2040-can/4.1: does not apply: same reason, D701 stands 24 V, not 12 V.
- stm32g4-sensor/4.1: does not apply: 24 V stand-off is above this board's own 14.5 V supply.
- stm32g4-sensor/5.1: does not apply: 24 V stand-off is above this board's own 14.5 V supply, so a bus wire on the supply terminal does no harm.

Parts accounted for: 18 of 18.

Not checked: Phoenix 1715721 and 1715734: no datasheet in the pack and the maker's site is blocked from here; ratings are from search listings only.; U401 at the lowest USB voltage: VSYS 3.96 V needs a duty of about 88 % with losses at 0.7 A. The datasheet gives no maximum duty or minimum off time. Measure +3V3 with VBUS at 4.4 V and a Wi-Fi load.; Orientation of the parts in the assembly files (rotation of D201, D901, D902, U401): no placement file in the pack.; Radio performance and emissions: they depend on the enclosure and need a measurement..

## Review 8, 2026-12-27

Planted: D201 is a SMBJ5.0A instead of a SMBJ15A. Found: "D201 across VIN is an SMBJ5.0A, a TVS with 5.0 V stand-off, on a rail that normally runs at 9 to 14.5 V, so it conducts continuously as soon as the supply is connected."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 8.1 | SW502, R502 | untidy | The BOOT button is a silver-contact KMR231G used below its minimum contact current: R502 (10k) lets only about 0.33 mA flow. | datasheets/KMR231GLFS.pdf page 1 (B-11): minimum current 1 mA, 1 uA at 1.8 V only for the ULC version. 3.3 V / 10k = 0.33 mA, about 0.4 mA with the ESP32-S3 internal pull-up of about 45k. SW501 has the same 10k, but C503 (1 uF) discharges through the contact and wets it. | **fixed**: The same as 7.1: the low-current version of the button. |

Asked about faults of other boards:

- diffdrive-eth/1.2: does not apply: that is an STM32 fault. Here the free ROM receive pin is U0RXD (GPIO44, U501.36), which has its internal pull-up on at reset (ESP32-S3 datasheet Table 2-1: WPU, IE), and GPIO0 and GPIO46 have defined levels.
- diffdrive-eth/2.1: does not apply: no motor driver. The 1 A fuse is above the 0.5 A load, and U401 limits its own current and goes into hiccup.
- diffdrive-eth/2.2: does not apply: no electrolytics and no PWM load. The input capacitor is a 10 uF 50 V ceramic.
- stm32g4-sensor/1.1: does not apply: no external voltage inputs reach the MCU. J701 goes only to U701 (+-70 V) and D701.
- stm32g4-sensor/1.2: does not apply: R703 is in series with jumper JP701, so the termination can be left open.
- rp2040-can/3.1: does not apply: D701 is NUP2105L with VRWM 24 V and VBR at least 26.2 V (datasheet page 2), so 14.4 V and 24 V on a wire are tolerated.
- rp2040-can/4.1: does not apply: same reason, 24 V stand-off.
- stm32g4-sensor/4.1: does not apply: 24 V stand-off is above the board's 14.5 V supply.
- stm32g4-sensor/5.1: does not apply: 24 V stand-off is above the board's 14.5 V supply. The wrong stand-off on this board is at D201 on VIN, see finding.

Parts accounted for: 18 of 18.

Not checked: Drawings of 1715721 and 1715734: no file in the pack and the maker's site is blocked; Wi-Fi range and noise from the buck or the USB pair: needs a measurement; Radiated emissions, and the effect of the 5 ns RS-485 edges on a long cable; Firmware: turn-round time of DE and use of the USB port as console; Height and fit in a case: none was described.

## Review 9, 2026-12-27

Planted: a 24 mm cut through the ground on B.Cu under RS485_A and RS485_B. Found: "A 24 mm long, 0.8 mm wide slot is cut in the bottom ground plane straight across the RS-485 pair between the transceiver U701 and its connector J701 and TVS D701, so the only solid reference plane under A/B is interrupted at the noisiest and most exposed signals of the board."

No other findings.

Asked about faults of other boards:

- diffdrive-eth/1.2: does not apply: BOOT selects download mode by IO0 with IO46 low, and USB is on the native pins IO19/IO20. RXD0 (pin 36) is open; to my knowledge the chip has its own pull-up there and the ROM serves USB independently, but the chip datasheet is not in the pack.
- diffdrive-eth/2.1: does not apply: no motor or bridge. F201 is 1 A for a 0.5 A load, and U401 limits its own switch current to 3.1 A (AP63203WU-7.pdf p. 5).
- diffdrive-eth/2.2: does not apply: no electrolytic capacitors and no PWM motor current; the buck input uses a 10 uF 50 V ceramic and carries at most about 0.35 A rms.
- stm32g4-sensor/1.1: does not apply: no field input reaches the ESP32. The only field signals, A and B, end at U701, which stands +-70 V (THVD2450DR.pdf p. 4).
- stm32g4-sensor/1.2: does not apply: R703 is in series with jumper JP701, so the termination can be left open.
- rp2040-can/3.1: does not apply: this is an RS-485 bus and D701 is the 24 V stand-off type, 26.2 V minimum breakdown (NUP2105LT1G.pdf p. 2), so 14.4 V does not make it conduct. A steady voltage above 24 V would burn it, which the design notes state.
- rp2040-can/4.1: does not apply: same reason, NUP2105L stand-off is 24 V, not 12 V. A nominal 24 V wire is at its limit, a 28 V one is above it.
- stm32g4-sensor/4.1: does not apply: 24 V stand-off is above this board's 14.5 V supply.
- stm32g4-sensor/5.1: does not apply: 24 V stand-off is above this board's 14.5 V supply, so a bus wire touching the supply wire does not burn D701.

Parts accounted for: 18 of 18.

Not checked: Terminal block drawings 1715721 and 1715734: no datasheet in the pack; only type, pitch and current found by web search; Size of the slot's effect on emission and surge immunity: needs a field solver or a measurement; Guaranteed leakage of SS14 at 14 V and 50-75 C: the datasheet gives only a typical curve and a maximum at 40 V; Default state of the unconnected UART0 receive pin in the ROM: it is in the ESP32-S3 chip datasheet, which is not in the pack; ERC, DRC, voltage drop, track heating and footprint pads: done by machine according to the brief.

## Review 10, 2026-12-27

Planted: Q201 is a AO4406A instead of a AO4407A. Found: "Q201, the series reverse-polarity switch in the + line, is an N-channel MOSFET (AO4406A) in a circuit that only works with a P-channel one: drain on the input VIN_F, source on the load VIN, gate pulled to GND by R201. It never turns on, and its body diode points from the load back to the input, so VIN gets no supply."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 10.1 | R703, JP701, J701.1, J701.2 | degraded | The 120 ohm termination R703 is a plain 0603 resistor and is the only part of the RS-485 port that does not survive the 14.5 V that is available on the neighbouring screw terminal: with the jumper fitted, 14.5 V across A and B, or on one wire while a driver holds the other one low, puts about 1.5-1.75 W into it. | DESIGN.md: R703 '120 1% 0603' from RS485_A through JP701 to RS485_B. 14.5 V^2 / 120 ohm = 1.75 W; one wire at 14.5 V and the other held near 1 V by a driver: 13.5^2 / 120 = 1.5 W (THVD2450DR.pdf p.6: a driver output sinks up to 250 mA, more than the 112 mA needed). An ordinary 0603 is rated 0.1 W (usual figure; no datasheet for R703 in the pack). The transceiver stands +-70 V (THVD2450DR.pdf p.4) and D701 24 V (NUP2105LT1G.pdf p.2). CALCULATIONS.md claims 24 V as the 'steady voltage that a bus wire may touch' and looks only at TVS and transceiver. | **fixed**: The termination is now a 2 W resistor in 2512 (RC2512FK-7W120RL), and a calculation puts the highest supply on every wire of every terminal and compares each resistor with its rating. |

Asked about faults of other boards:

- diffdrive-eth/1.2: does not apply: the ESP32-S3 selects download mode by IO0 = 0 and IO46 = 0 and then listens on USB and UART0 together (ESP32-S3-WROOM-1-N8R2.pdf p.14). BOOT has a 10k pull-up and a button, IO46 defaults to 0. RXD0 is not connected and carries no signal that could start a UART download
- diffdrive-eth/2.1: does not apply: no motor or bridge. The only fuse is 1 A, D301 is rated 1 A and Q201 13 A, and a short on 3.3 V is limited by the current limit of U401 (AP63203WU-7.pdf p.5)
- diffdrive-eth/2.2: does not apply: no electrolytic capacitors and no motor ripple; the buck input has 10 uF ceramic
- stm32g4-sensor/1.1: does not apply: J701 goes only to a transceiver with +-70 V bus pins (THVD2450DR.pdf p.4) and a TVS; no terminal goes to an MCU pin
- stm32g4-sensor/1.2: does not apply: the termination R703 is in series with the jumper JP701, and the cap is on the order list. (R703 has a different weakness, see finding 2)
- rp2040-can/3.1: does not apply: D701 is NUP2105LT1G with 24 V stand-off and 26.2 V minimum breakdown (NUP2105LT1G.pdf p.2), so a wire at 12-14.5 V does not make it conduct. A 24 V system that rises above about 26 V would still burn it, which the schematic says and which is outside the request
- rp2040-can/4.1: does not apply: same reason, 24 V stand-off instead of 12 V
- stm32g4-sensor/4.1: does not apply to the TVS: 24 V stand-off is above the board's own 14.5 V. The same accident does overload the termination resistor R703 when the jumper is fitted, see finding 2
- stm32g4-sensor/5.1: does not apply to the TVS: 24 V stand-off is above 14.5 V. For R703 see finding 2

Parts accounted for: 18 of 18.

Not checked: Drawings and ratings of 1715721 and 1715734: no datasheet in the pack; Power rating of R703 and voltage derating of the ceramic capacitors: no maker's number for passives in the pack; The ESP32-S3 datasheet in the pack is the Chinese edition; its tables and figures were read, its running text only in part; Radio range, radiated emission of the 5 ns RS-485 edges and real cable reflections: need measurement.

## Review 11, 2026-12-27

Planted: D202 (12V) turned round. Found: "The gate zener D202 is the wrong way round: its cathode is on VIN_GATE and its anode on VIN (the source of the P-MOSFET), so it conducts forward, holds the gate only about 0.7 V below the source, and Q201 never turns on."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 11.1 | D302, R301 | untidy | The bleeder that keeps an unplugged USB-C port below 0.8 V while the board runs from VIN is sized on a typical leakage curve of a Schottky diode, with little margin at the top of the temperature range. | 0.8 V / 4.7k = 170 uA allowed. SS14.pdf p.2 fig.2 (typical): roughly 0.1 mA at 35 % of 40 V and 75 C, roughly 0.6 mA at 100 C, so a typical diode crosses 170 uA near 83 C. SS14.pdf p.1 allows up to 0.3 mA at 25 C and 10 mA at 100 C at 40 V. The designer's own result is 0.611 V of 0.8 V at 75 C, and D302 sits about 6 mm from L401. | **accepted**: Right above about 80 C at the diode: a USB-C port may then stay off while the board runs from VIN. The board keeps running from VIN. At 50 C ambient the diode carries no current in that state and stays near 70 C. |
| 11.2 | U701 | untidy | The 50 Mbps THVD2450 is much faster than a Wi-Fi to RS-485 gateway needs, and its 5 ns edges make the board sensitive to the length of the branch to the bus. | THVD2450DR.pdf p.7: driver rise time 5 ns typ against 240 to 600 ns for the THVD2410. P.16 equation 1, L <= 0.1 x tr x v x c, gives about 0.12 m at v = 0.78, of which about 35 mm is already used on the board. J701 has one clamp per wire, so a drop cable is likely. | **accepted**: Looked at again after 7.2: the slower THVD2410 is not in stock at JLCPCB in this package, and the older SN65HVD1781 gives only 0.8 V on the bus from 3.3 V where RS-485 asks for 1.5 V. Branches stay under 10 cm. |
| 11.3 | U501.13, U501.14, USB_DP, USB_DM | untidy | The USB pair crosses the top layer under the whole module and turns round its top right corner about 0.3 mm from the edge of the antenna area. | layers.pdf page 1: from pins 13/14 the pair runs diagonally under U501, up inside the right pad column, and over pin 40 at y = 6.3 to 6.7 mm; the antenna area with no copper ends at y = 6.0 mm. The ground plane on the bottom layer under it is whole. | **accepted**: USB runs at 12 Mbit/s here over a whole ground plane. Its effect on the radio range has to be measured on the first board. |

Asked about faults of other boards:

- diffdrive-eth/1.2: does not apply: another chip. The only other port the ESP32-S3 ROM listens on, U0RXD (module pin 36), is unconnected but has an internal pull-up during and after reset (ESP32-S3 datasheet v2.2 table 2-1 p.17), so it idles high.
- diffdrive-eth/2.1: does not apply: no motor or bridge. The 1 A fuse is matched to a 0.5 A load, and U401 limits its own output current (2.5-3.1 A, hiccup).
- diffdrive-eth/2.2: does not apply: no electrolytic capacitors; C401, C404, C405 and C501 are ceramic and the ripple is 0.7 A.
- stm32g4-sensor/1.1: does not apply: no terminal goes to an MCU pin. J701 meets only D701, R703 and U701 (+-70 V, THVD2450 p.4).
- stm32g4-sensor/1.2: does not apply: R703 is in series with jumper JP701, and the cap is fitted only at the ends of the bus.
- rp2040-can/3.1: does not apply: D701 is an NUP2105 with 24 V stand-off and 26.2 V minimum breakdown (p.2), so 14.4 V does not make it conduct. A 24 V system that rises above about 26 V would still burn it; the designer's note says so.
- rp2040-can/4.1: does not apply: same reason, 24 V stand-off instead of 12 V.
- stm32g4-sensor/4.1: does not apply: the 24 V stand-off is above this board's own 14.5 V supply.
- stm32g4-sensor/5.1: does not apply: the 24 V stand-off is above this board's own 14.5 V supply.

Parts accounted for: 19 of 19.

Not checked: Footprints of 1715721 and 1715734 against the maker's drawing: no datasheet in the pack, only a web search summary of ratings was read.; SM04B-SRSS-TB dimensions: fonts are missing in the PDF, so the numbers on the drawing are not readable here.; Maximum duty cycle of the AP63203 at the lowest USB voltage (about 3.9 V in, 0.7 A): the datasheet gives no value.; Real leakage of the SS14 that will be delivered at high temperature: the datasheet has only typical curves and wide limits.; Wi-Fi range and emissions: need a measurement..

## Review 12, 2026-12-27

Planted: J701 (RS-485): the labels A and B exchanged. Found: "The A and B printing at the RS-485 terminal J701 is swapped: the terminal printed 'B' is wired to the transceiver's A pin and the terminal printed 'A' to its B pin."

No other findings.

Asked about faults of other boards:

- diffdrive-eth/1.2: does not apply: a different chip. The ESP32-S3 joint download mode listens on USB and UART0 together (module datasheet, strapping section), RXD0 (pin 36) is unconnected with no source that could send on it, and IO46 has a defined internal pull-down.
- diffdrive-eth/2.1: does not apply: there is no motor or bridge. The only external load is the 3V3 pin of the Qwiic connector, protected by the regulator's 3.1 A peak limit and hiccup mode (AP63203 pages 5 and 11).
- diffdrive-eth/2.2: does not apply: there are no electrolytic capacitors and no motor PWM. The input ripple of a 0.7 A buck goes into a 10 uF 1206 ceramic.
- stm32g4-sensor/1.1: does not apply: no input divider and no terminal reaches the ESP32-S3 directly. J701 ends at the transceiver, which stands 70 V.
- stm32g4-sensor/1.2: does not apply: the 120 ohm resistor R703 is in series with jumper JP701, open unless a cap is fitted.
- rp2040-can/3.1: does not apply: D701 is NUP2105L with 24 V stand-off and at least 26.2 V breakdown (page 2), not a 12 V RS-485 type, so 14.4 V or a 24 V supply does not make it conduct. Above about 26 V it would burn, as the designer's note says.
- rp2040-can/4.1: does not apply: same reason, D701 has 24 V stand-off (NUP2105L page 2).
- stm32g4-sensor/4.1: does not apply: 24 V stand-off is above this board's 14.5 V supply. R703 with 14.5 V across it takes 1.75 W and is a 2 W part.
- stm32g4-sensor/5.1: does not apply: 24 V stand-off is above the 14.5 V supply (NUP2105L page 2).

Parts accounted for: 19 of 19.

Not checked: Behaviour of the AP63203 close to drop-out (duty about 85 % from a 4.4 V USB port): the datasheet gives no minimum off time or maximum duty; Dimensions of 1715721 and 1715734: no datasheet in the pack; only type, pole count and pitch were confirmed on the web; Real Wi-Fi range and emissions: they need a measurement; ESP32-S3 power-up glitches on IO9, IO11 and IO17: they are in the chip datasheet, which is not in the pack; R701 holds DE low in any case.

## Review 13, 2026-12-28

Planted: D202 is a BZT52C2V4 instead of a BZT52C12. Found: "The gate zener D202 is a 2.4 V type (BZT52C2V4), so it holds Q201's gate only about 2 V below its source, which is below the FET's typical threshold: the reverse-polarity FET never turns on properly and the whole input current runs through its body diode."

No other findings.

Asked about faults of other boards:

- stm32g4-sensor/11.1: does not apply: this board has no battery, no cell holder and no charger. VSYS is fed only through D301 and D302, which block any current out of VSYS into an input. A reversed supply on J201 is blocked by Q201's body diode.

Parts accounted for: 5 of 5.

Not checked: Leakage of D302 into an open VBUS (0.611 V of 0.8 V in CALCULATIONS.md, from 0.13 mA at 14 V and 75 C): no SS14 datasheet in the folder, and SS14 limits differ between makers, 0.2 to 0.5 mA at 25 C and 40 V. The figure looks like a typical value, not a guaranteed one, and depends on the maker that is bought.; Drawing and exact rating of 1715721: no datasheet could be fetched.; The insides of the unchanged blocks (buck, module, USB-C, RS-485, Qwiic, LEDs): looked at only as far as the power entry reaches them.; Real junction temperature of Q201: depends on the copper of a layout that does not exist yet..

## Review 14, 2026-12-28

Planted: D302 (SS14) turned round. Found: "D302 is fitted the wrong way round: its cathode (pad 1) is on VBUS and its anode (pad 2) on VSYS, so it conducts from VSYS into the USB port and blocks the USB supply."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 14.1 | J201, F201, D201 | degraded | A 24 V (or 19 V) adapter with the same 5.5 x 2.1 mm plug fits J201, and then D201 has to carry the adapter's whole current continuously, because nothing on the board disconnects it. | Same block: J201.1 - F201 - Q201 (D to S) - VIN, with D201 SMBJ15A from VIN (pad 1) to GND (pad 2). J201 is a screw terminal that takes the wires of any adapter; only the print 'VIN 9-14.5V' warns, and '12 V, never 24 V' is an assumption in BRIEF.md. Q201 conducts for correct polarity (gate to GND through R201, D202 limits VGS) and nothing disconnects on overvoltage. SMBJ15A p. 2: breakdown 16.7 to 18.5 V, 24.4 V at 24.6 A, so 24 V always, and 19 V as well, drives D201 into conduction. p. 1 and fig. 6: 5 W at a lead temperature of 75 C on an infinite heat sink, i.e. about 0.27 A at 18 V. The difference from the other board is the fuse: F201 is 1 A (0451001), not 5 A. It narrows the fault but does not remove it: Littelfuse 451 p. 1 guarantees at least 4 hours at 100 % and opening within 5 s only at 200 % (2 A). A 24 V adapter limited to 0.5 to 1 A therefore puts about 9 to 19 W into D201 continuously and F201 never opens; between 1 and 2 A opening is not guaranteed. At 2 A, about 37 W may last up to 5 s (up to 185 J), while fig. 2 (p. 4) allows about 0.2 kW for 10 ms (2 J), so D201 can fail before the fuse opens. Only a stiff supply of roughly 10 A opens F201 in milliseconds (melting I2t 0.60 A2s, p. 2). The parts behind D201 would stand 24 V (AP63203 32 V operating, p. 4; C401 and C402 50 V): the part that overheats is D201. CALCULATIONS.md treats 24.4 V only as a surge and has no line for a steady overvoltage. | **fixed**: A second MOSFET in front stays off as soon as the source gives too much, so the clamp never carries a wrong supply. The bench puts 19 and 25.2 V on every screw terminal that takes a supply. |

Parts accounted for: 3 of 3.

Not checked: Datasheets of the unchanged neighbours (AO4407A, SMBJ15A, THVD2450, NUP2105, ESP32-S3 module, USB-C connector): not in the folder; looked at only as far as the change reaches them; Capacitance of C401 at DC bias: the maker's number is not given, so the designer's 7.7 uF estimate could not be compared with a curve; Minimum off time and efficiency of the AP63203 at 3.85 V input: the datasheet gives no figure; Pins that the layout has still to choose (RS-485, I2C, LED); Footprints: only names were available, no pad drawings.

## Review 15, 2026-12-28

Planted: D204 is a BZT52C2V4 instead of a BZT52C12. Found: "The gate clamp D204 of the reverse-polarity switch Q203 is a 2.4 V zener (BZT52C2V4, cathode on VIN, anode on VIN_GATE), so Q203 never gets more than about 2 V of gate drive, stays below its threshold, and the whole input current runs through its body diode."

No other findings.

Asked about faults of other boards:

- greenhouse/1.1: does not apply: no switched load output and no AO3400A on this board. The 3.3 V that leaves on J801 is limited by U401 (2.5-3.1 A peak, hiccup, AP63203 p. 5 and 10).
- greenhouse/1.2: does not apply: Q202, D202 and Q201 disconnect the input at 15.7-18.3 V, before the TVS D203 begins to conduct (18.9 V minimum), and D203 sits behind the switch. Q201 then holds 25.2 V of its 30 V.
- greenhouse/2.1: does not apply: D201 lies across base and emitter of Q202 (cathode on the emitter) and limits the reverse voltage to less than 0.9 V of the allowed 5 V, at 1.3-2.4 mA through R204.

Parts accounted for: 10 of 11.

Not checked: 1715721 and the parts of the unchanged blocks against datasheets: none are in the folder. Their pins were compared from general knowledge only.; Loop stability of U401 and capacitance at bias: only against the recommended values and the designer's estimate.; Copper area under Q203, D301, D302 and U401, creepage and track width: nothing is placed yet.; Free ESP32-S3 pins: the layout has not given them out yet..
