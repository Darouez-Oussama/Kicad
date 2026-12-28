# Reviews of Differential drive controller, revision A

**The whole circuit, 20 blocks and their connections, was checked by an independent reviewer who found a planted fault (9 times over the versions of this board), and what has changed since by 3 more.**

Made by `boardc review`. Every review was done by an agent that had not seen the design conversation or the other reviews. One fault was planted in each
pack: a reviewer who misses it is replaced.

Asked separately about faults of other boards:

- pocket-robot/6.1: applies. Same mechanism, different parts. Not present here: a Li-ion cell, a charger with a battery FET, and any path from VSYS (D401 SS14 blocks VSYS -> VMOT). BAT54S (D1501, D1502) only clamps MOTOR_TRIP and VMOT_SENSE and plays no part. Present here: a 9-12.6 V source on screw terminal J201 -> F201 (0451005, 12.5 mohm, melting I2t 5.57 A2s) -> Q201 AO4407A (D = VMOT_F, S = VMOT, G = VMOT_GATE), with R201 10k gate to GND and D202 12 V gate to source. With the source removed, the gate stays at 0 V and the capacitors on VMOT hold the source up: C201 100u + C1403 100u (27 mohm hybrid) + C301 10u, about 218 uF effective. So Q201 stays on until VMOT falls below its threshold (AO4407A p. 2: 1.7-3 V). Discharge (estimate): the bucks pull VMOT down to their UVLO, about 3.1 V (AP63205 p. 5: 3.5 V rising, 440 mV hysteresis), in roughly 0.1 s or less. Below that the only documented load is R1505+R1506 = 59k, tau about 13 s, so Q201 can stay on for some 4-8 s. The L298N supply current at such a low voltage is not specified (max 4 mA at 42 V with the enables low), so the documents do not settle this time. Own transient model (gate held by Miller charge and 10k; assumed source and lead 50-150 mohm, 0.5-3 uH; C201 ESR assumed): a source reversed at VMOT = 12.6 V gives 80-170 A, at 5 V 48-93 A, against IDM = 60 A (AO4407A p. 1). At the more likely 3.1 V it gives 29-55 A for about 20-30 us, inside the rating, and 77 A with a low threshold and high gain. From 3.1 V, VMOT undershoots to between -0.2 and -1.25 V for up to about 30 us in all runs but the one with a 3 V threshold, mostly beyond the -0.3 V limit of U301 VIN/EN (AP63205 p. 4). F201 does not open (I2t 0.5 A2s or less). CALCULATIONS.md, Power entry, checks only the voltage of a source reversed onto charged capacitors (25.2 V against 30 V), assuming them fully charged; it has no current, no turn-off time and no undershoot, and its fuse inrush line counts 120 uF, without C1403. The severity after a realistic swap time is therefore open, and by the rule of the brief that counts as a fault.

## Review 1, 2026-12-26

Planted: U501 pin 2 (EN) tied to GND. Found: "The enable pin of the 3.3 V buck is tied to GND, so the +3V3 supply never starts."

Made under the first rules, which did not ask for every part. It does not count any more.

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 1.1 | U1101.15, C701, U601.14 | degraded | The PHY reset hangs on the MCU's NRST net, which rises a few milliseconds after the supply, although the LAN8742A must be held in reset for at least 25 ms after its supplies are good. | Microchip LAN8742A datasheet DS00001989A page 109, table 5-11: t_purstd = 25 ms minimum, and nRST 'must not be deasserted before t_purstd'. The STM32F407 datasheet DS8626 Rev 12 releases NRST 0.5 to 3.0 ms (T_RSTTEMPO, page 86) after V_DD passes 1.72 V typical. C701 (100 nF) then charges through the 30 to 50 k internal pull-up (table 51, page 121). Slowest case, ignoring the PHY's own pull-up: 50 k x 100 nF x ln(3.3 / (3.3 - 1.9)) = 4.3 ms. That is about 7.3 ms after power-on reset, or less than 6 ms after 3.0 V is reached (buck soft-start is 4 ms). No GPIO of the MCU reaches U1101.15. | **fixed**: The PHY reset has its own pin with a pull-down: firmware releases it after 25 ms (LAN8742A table 5-11). |
| 1.2 | U601.69, U601.48, SW702 | degraded | PA10, a receive pin that the ROM bootloader listens on, is left floating, and PB11, another one, sits at an undefined level, so 'hold BOOT, tap RESET' for USB DFU can lock onto the wrong interface. | ST AN2606 Rev 71 page 50: keep the RX pins of unused bootloader interfaces at a known level; 'Leaving these pins floating during the detection phase can result in activation of unused interfaces'. Tables 74 and 76 (pages 166 and 170) list PA10 (USART1_RX) as input with no pull. DESIGN.md has U601.69 PA10 not connected, and it lies between PA9 and PA11 (USB D-). PB11 (USART3_RX) gets the bootloader's 30 to 50 k pull-up, but goes to the PHY's TXEN, which has an internal pull-down of about 50 uA (LAN8742A datasheet). That gives about 1.3 to 2.1 V, between V_IL 0.99 V and V_IH 2.31 V. Not proved on hardware. Also, the note 'answers on USB (DFU) and UART' is not usable: no bootloader UART pair reaches a connector. | **fixed**: 10 k from PA10 to +3V3 and 4.7 k from ETH_TX_EN to GND. The note promises USB only. |
| 1.3 | Y1201, U1101.4, C1202 | degraded | The 25 MHz crystal is a small 10 pF part wired straight to XTAL2, but the LAN8742A requires a 500 ohm series resistor there for a 100 uW crystal. | Microchip DS00001989A section 5.7, pages 113 to 115. Without a resistor (table 5-16) the crystal must take 300 uW and have C_L 20 pF typical. A 100 uW crystal with C_L 8 to 12 pF (table 5-17, figure 5-8, page 114) needs R_S = 495 to 505 ohm in series with XTAL2 and C0 of 5 pF at most. Y1201 is 10 pF, and DESIGN.md shows no resistor in ETHX_OUT. The crystal's own datasheet could not be opened. A web search summary gives 100 uW for the 20 pF sibling X322525MSB4SI and 50 ohm ESR for this part, which is why this is not rated high. | **fixed**: 499 ohm in series with XTAL2, as LAN8742A table 5-17 requires for a 100 uW crystal. |

Not checked: HSE crystal margin (Y801): the ST limit is 1 mA/V (DS8626 page 103). With 80 ohm ESR from a web listing and 19 pF load, it holds only if C0 is below about 4.4 pF. The YXC datasheet could not be opened, so C0 is unknown.; HR911105A LED polarity and pinout: the maker's datasheet could not be opened. Pins 9 to 12 agree with a third-party schematic quoted in a web search summary, not with a primary source.; AO4407A, SMBJ15A, BZT52C12, SS14, SS36, SN74LVC14A, KMR231, FNR5040, RVT1V101M0607, 0451005.MRL, HRO USB-C and YXC datasheets: ti.com, aosmd.com, vishay.com and lcsc.com were blocked. Pin orders and ratings for these come from general knowledge.; Motor stall current: the request does not give it, and the design assumes 1 A per motor. The L298N has no current limit and is rated 2 A DC (ST L298 page 3), so a motor that stalls above that depends on firmware reading the sense inputs.; Heatsink fit between J1501 and J1601: no heatsink is specified, so clearance could not be judged.; Land patterns against maker's drawings, other than the L298N lead rows..

## Review 2, 2026-12-26

Planted: U601: LEFT_ENC_B and RIGHT_ENC_B exchanged on pins 92 and 91. Found: "The B channels of the two encoders are swapped between the timers: TIM3 gets RIGHT_ENC_A on CH1 and LEFT_ENC_B on CH2, TIM4 gets RIGHT_ENC_B on CH1 and LEFT_ENC_A on CH2, so neither timer sees both phases of one encoder."

Made under the first rules, which did not ask for every part. It does not count any more.

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 2.1 | U1401, F201, R1501, R1601, J1501, J1601 | degraded | Nothing in hardware limits the motor current: the only fuse (5 A) is above what one L298N bridge survives (2 A DC, 3 A for 100 ms), and a motor lead shorted to GND does not flow through the sense resistor, so firmware cannot see it either. | L298 datasheet DS0218 rev 5 page 3: 2 A DC, 2.5 A repetitive, 3 A non-repetitive (100 ms) per channel; the features list overtemperature protection but no current limit. Page 9: overcurrent protection has to be made from the sense voltage by switching the enable low. R1501/R1601 sit between the lower emitters (pins 1 and 15) and GND, so they carry bridge current but not OUT-to-GND fault current. F201 is one 5 A fast fuse for both bridges. The design is budgeted for 1 A per motor; a stall current is not stated anywhere. | **fixed**: A very fast 2 A fuse in each of the four motor leads. The notes ask the firmware to switch the enables off above 2 A. |
| 2.2 | C201, C1403 | degraded | The two small 100 uF electrolytics carry the PWM ripple of both motors, probably two to four times their ripple rating, and the calculations check only their voltage. | PWM is on the enables, so in the off time the motor current returns to VMOT through the upper Schottkys: supply current swings +I to -I, and both channels are on TIM8 and therefore in phase. My calculation at 8 kHz, 1 A per motor, duty 50 to 80 %, battery loop 0.08 to 0.15 ohm and 0.5 to 1 uH, capacitor ESR 0.5 to 0.8 ohm (assumed) gives 0.22 to 0.46 A RMS in each capacitor. A search result for the LCSC listing of VT1V101M0607 (same maker and size) says 87 mA at 120 Hz. I could not open the maker's datasheet, so rating and ESR are not proven. | **fixed**: The capacitor at the bridge is now a 27 milliohm hybrid with 2.3 A ripple rating, and the ripple is calculated: 1.0 A at most, 1.38 A allowed at 8 kHz. |
| 2.3 | U1401, C1401 | untidy | The heatsink the L298N cannot live without is not a part of the design, and the place where it goes has C1401 with a live VMOT pad in it. | 7.5 W and 35 K/W to air (L298 datasheet page 3) need about 7 K/W; the only trace of it is a schematic note, there is no line in the parts and nothing on the silkscreen. The back of the tab lies at y = 12.6 - 5.08 - 4.55 = 3.0 mm (datasheet page 13, M and M1); C1401 is at x 51.6, y 1.4, right behind it, and the tab is GND (pin 8, page 4). | **fixed**: The tab is flush with the board edge, so the heatsink hangs outside and no part can sit behind it. The heatsink is on the list of parts to fit by hand. |

Not checked: HR911105A datasheet (LCSC is blocked): pinout and LED polarity of the jack taken from the schematic symbol only; 0451005.MRL datasheet (Littelfuse returned 403): opening time and breaking capacity of the fuse; RVT1V101M0607 datasheet (LCSC is blocked): ripple rating and ESR, hence the low certainty of that finding; Load capacitance and drive level of X322525MMB4SI and ABM8-272-T3: no datasheet opened; SMBJ15A, SS14, SS36, BZT52C12 and LED makers' datasheets: usual values assumed; Whether the DFU bootloader really tolerates PB11 low and an encoder resting on PB5: only AN2606's general statement supports it, try it on the first board; Motor and encoder data: stall current, encoder supply current and cable length are not given.

## Review 3, 2026-12-26

Planted: U601: ETH_CRS_DV and ETH_RXD1 exchanged on pins 32 and 34. Found: "Two RMII receive signals are swapped at the MCU: PA7 (pin 32), which is the ETH_RMII_CRS_DV input, gets the PHY's RXD1, and PC5 (pin 34), which is the ETH_RMII_RXD1 input, gets the PHY's CRS_DV."

Made under the first rules, which did not ask for every part. It does not count any more.

No other findings.

Not checked: HR911105A magjack: datasheet host blocked. The pin map and the LED polarity (anodes on 9 and 12, cathodes on 10 and 11) come from the symbol in the schematic only; Whether the ROM bootloader reaches USB DFU with PB11 (USART3_RX) held low by R1111, 4.7k. AN2606 Rev 71 page 50 allows a known low or high level and lists no such limitation for the F407, so it is not a finding. Try it on the first board; SWD works in any case; Which row of the L298N leads has the odd pins: the ST text tables do not say. I relied on the KiCad footprint, which has pin 1 and the other odd pins in the row away from the tab; Parts whose datasheets I did not open: SMBJ15A from Ruilon, SS14 and SS36 from MDD, both crystals, the inductors, the fuses, the buttons, the USB-C receptacle and the LEDs; Motor stall current, encoder supply current and cable lengths: the request does not give them. The 2 A fuses and the 1 A motor budget are the designer's assumptions.

## Review 4, 2026-12-26

Planted: a 24 mm cut through the ground on In1.Cu under LEFT_PWM. Found: "A slot 0.8 mm wide and about 24 mm long is cut diagonally through the ground plane between the L298N and the STM32, straight across the L298N control lines, both current-sense nets and the ground return of the right motor bridge."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 4.1 | J1801, J1901 | untidy | The text RIGHT ENC is printed in the 3.4 mm gap between the two identical encoder connectors, so it reads as the name of either one, and the right encoder's connector is the left-hand one of the pair. | top.png: RIGHT ENC stands vertically at x of about 29.4 mm, between J1901 (body about 16 to 28.5 mm, right encoder) and J1801 (about 32 to 44.5 mm, left encoder). Both are B4B-XH-A with the same pinout (5V, A, B, GND). The motors run the other way: LEFT MOTOR J1501 at x = 17.3, RIGHT MOTOR J1601 at x = 76.9 (DESIGN.md, Placement). | **fixed**: Names keep 2.5 mm more distance from other connectors than from their own, and each encoder now sits on the side of its motor. |
| 4.2 | D1501, D1502, D1503, D1504, D1601, D1602, D1603, D1604, U1701, Q201 | untidy | Three order names lead to a datasheet that is not for the part drawn: SS36 to an SMC diode on SMA pads, SN74LVC14ADR to the SN74HC14, and AO4407A to the FDS9435A. | SS36.pdf p. 1 (Vishay): case SMC (DO-214AB), while the footprint is D_SMA. SN74LVC14ADR.pdf is TI SCLS085L for the SN74HC14; p. 4 allows V_I up to V_CC only, and here V_CC is 3.3 V with inputs pulled up to 5 V. AO4407A.pdf is onsemi FDS9435A (5.3 A, 50 mohm at -10 V). The right parts are fine: TI SCAS285AC p. 1 gives the SN74LVC14A inputs up to 5.5 V, and the AOS AO4407A sheet p. 1 gives -30 V, -12 A, +/-25 V gate, 13 mohm at -10 V. The brief says the pads of the order codes were checked by machine, so the codes may be right and only the fetched sheets wrong. | **wrong**: The order codes are right: C16015 is MDD's SS36 in SMA, C133541 TI's LVC14A, C16072 AOS's AO4407A. Only the fetched sheets were wrong, and are now taken by order code. |
| 4.3 | SW702, R701 | untidy | The BOOT button switches less current than its silver contacts are specified for. | KMR231GLFS.pdf p. 1 (B-11): silver contacts need at least 1 mA; only the ULC version goes down to 1 uA. SW702 closes 3.3 V onto R701 = 10 k, which is 0.33 mA. RESET (SW701) is better off, because it discharges C701 (100 nF) at each press. | **fixed**: 3.3 k at BOOT0, so the button switches 1 mA. |

Asked about faults of other boards:

- esp32s3-rs485/2.1: does not apply: R401 (4.7 k, with R1003 + R1004 4.46 k) discharges VBUS. SS14 leakage at 12.6 V is about 0.13 mA typical at 75 C (SS14.pdf fig. 4), so VBUS stays near 0.58 V, below 0.8 V. The margin is on typical leakage, not on a maximum.
- esp32s3-rs485/3.1: does not apply: U1001 pin 5 is on USB_CLAMP with C1001 only, not on VBUS, so the D+ pull-up has no path through the array to VBUS.
- rp2040-can/1.3: does not apply: this is an STM32F407, not an RP2040, and the ordered ABM8-272-T3 is 10 pF and 50 ohm max (datasheet p. 1). Critical gm is at most 0.33 mA/V against 1 mA/V allowed (STM32F407 HSE table).
- stm32g4-sensor/1.1: does not apply: no input here is meant for 30 V. Encoder lines are 5 V into an SN74LVC14A that takes 5.5 V, the current inputs see 0.1 to 0.2 V, and VBUS sensing gives 3.46 V at 5.5 V on a 5 V tolerant pin.

Parts accounted for: 28 of 28.

Not checked: How much noise the slot causes in millivolts: needs measurement or field simulation; Which exact supplier codes will be ordered for SS36, SN74LVC14ADR and AO4407A: they are not in the pack; Datasheet PDFs of 1715721 and EEHZA1V101P: figures come from web search results of the makers' pages; Saturation and heating current of FNR5040S4R7MT in the maker's own table: that page was not read; How the heatsink is held: neither its shape nor the housing is in the pack, and the L298N's leads should not carry it on a moving robot; Impedance of the Ethernet pairs and RMII track lengths: no netlist lengths in the pack, only the designer's figures.

## Review 5, 2026-12-26

Planted: U301 is a AP63203WU-7 instead of a AP63205WU-7. Found: "The 5 V buck U301 is an AP63203WU-7, the fixed 3.3 V version, with FB tied straight to the output, so the rail called +5V regulates at 3.3 V; it should be the AP63205WU-7."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 5.1 | F1501, F1502, F1601, F1602, U1401, R1501, R1601 | degraded | The 2 A motor fuses are far too slow to save the L298N when a motor lead touches ground, and the low-side sense resistors cannot see that fault, so nothing on the board limits it within the bridge's ratings. | 0466002.NRHF.pdf p.1: at 200 % (4 A) it opens within 5 s, at 300 % (6 A) within 0.2 s, melting I2t 0.2326 A2s, i.e. about 6 ms at 6 A. L298N.pdf p.2: 2 A DC, 2.5 A repetitive, 3 A non-repetitive for 100 us only; it lists overtemperature protection but no current limit. A lead shorted to ground runs from VMOT through the upper transistor and the fuse to ground, not through SENSE_A/B (pins 1, 15), so LEFT_CURRENT and RIGHT_CURRENT stay near zero. | **fixed**: A shunt in the bridge's supply and a transistor raise the break input of the PWM timer at 2.6 to 3.8 A. The outputs go off in about 17 us without firmware. The fuses stay for the wires. |
| 5.2 | U601, VMOT | untidy | The MCU cannot measure VMOT, although it can run from USB without it and the board is meant for a 9 to 12.6 V (3-cell) battery. | DESIGN.md: no pin of U601 is on VMOT or on a divider from it; only VBUS is sensed (PE3). U601 is fed from VSYS, which USB alone can supply through D402. L298N.pdf p.7 section 1.2: the enable input must be low before the supply is turned on and before it is turned off, which firmware cannot do without knowing VMOT. | **fixed**: The motor supply is divided to a converter input, so firmware knows the battery and can keep the enables low until it is there. |
| 5.3 | D1501, D1502, D1503, D1504, D1601, D1602, D1603, D1604 | untidy | The order code 'SS36' does not fix the package: the datasheet in the pack is for an SMC part, while the board has SMA pads. | SS36.pdf (Vishay 88751) p.1: case SMC (DO-214AB); p.3: body 6.60 to 7.11 x 5.59 to 6.22 mm, 7.75 to 8.13 mm over the leads. DESIGN.md: footprint D_SMA for all eight. SS36 is also sold in SMA by other makers, and the brief says the pads of the order codes were checked, so this is a purchasing risk and not a proven misfit. | **wrong**: The order code C16015 is MDD's SS36 in the SMA package, and its pads were laid over ours. |

Asked about faults of other boards:

- esp32s3-rs485/2.1: does not apply: R401 (4.7k, in parallel with 89k) discharges VBUS. SS14 leakage at 12.6 V, 31 % of its rating, is typically about 5 uA at 25 C and 0.13 mA at 75 C (SS14.pdf p.3 fig. 4), which leaves about 0.6 V, below 0.8 V.
- esp32s3-rs485/3.1: does not apply: pin 5 of U1001 is not on VBUS but on its own net with C1001, and no other diode leads from D+ to VBUS.
- rp2040-can/1.3: does not apply: this ABM8-272-T3 is 50 ohm and 10 pF (p.1), and it drives an STM32F407, whose oscillator allows a critical gain of 1 mA/V (datasheet p.103) against 0.19 mA/V here.
- stm32g4-sensor/1.1: does not apply: no input here is meant for 30 V. The signals from outside are the encoders (5 V into inputs that take 5.5 V), VBUS (5.5 V divided to 3.46 V on a 5 V tolerant pin) and the current sense (tenths of a volt through 1k).

Parts accounted for: 26 of 27.

Not checked: Ratings of 1715721 and EEHZA1V101P: no datasheet in the pack, and Panasonic's site is blocked here; Which SS36 (maker and package) would really be ordered: the pack does not say; Load capacitance of X322525MMB4SI from its order code: the datasheet covers a series with 10 pF, 20 pF or 'specify'; Whether the L298N still switches at a 3.3 V logic supply in practice: it is outside the datasheet, so nothing is promised; EMC, heat and USB or Ethernet signal quality on real hardware; What the brief says was already checked by machine (ERC, DRC, voltage drop, track heating, pads of the order codes).

## Review 6, 2026-12-27

Planted: J2001 (RIGHT ENC): the labels 5V and GND exchanged. Found: "The supply legend printed at the encoder connectors is wrong: at RIGHT ENC (J2001) the pin that carries +5V (pin 1) is printed GND, so an encoder wired by the print is connected with its supply reversed."

No other findings.

Asked about faults of other boards:

- esp32s3-rs485/2.1: does not apply: the same diode is there (D402), but R401 4.7k loads VBUS; about 0.1 mA typical at 75 C (SS14 figure 2) gives about 0.45 V, below 0.8 V.
- esp32s3-rs485/3.1: does not apply: U1001 pin 5 goes only to C1001 (net USB_CLAMP), not to VBUS, so the D+ pull-up has no path to VBUS.
- rp2040-can/1.3: does not apply: no RP2040 here; ABM8-272-T3 is 50 ohm and 10 pF (page 1), and with C0 3 pF the needed gain is about 0.19 mA/V, below the 1 mA/V limit of the STM32F4.
- stm32g4-sensor/1.1: does not apply: there are no 30 V inputs; the two pins fed from VMOT (PA3, PA6) have 47k and 22k in series and a BAT54S clamp to +3V3, under 1 mA at 24.4 V.

Parts accounted for: 31 of 31.

Not checked: 1715721 and EEHZA1V101P ratings: no datasheet in the pack.; Which legend is in the silkscreen gerber at J1901.4 and J2001.4: DESIGN.md and top.png disagree, layers.pdf does not show the silkscreen, and there are no gerbers in the pack.; Load capacitance of X322525MMB4SI: the sheet is for the series and does not decode the order code.; Motor stall and inrush current against the 2 A fuses and the 3 A trip: the motors are not specified.; Encoder supply current and output type: the encoders are not specified..

## Review 7, 2026-12-27

Planted: a 24 mm cut through the ground on In1.Cu under ETH_TXN and ETH_TXP. Found: "A straight slot, 24 mm long and 0.8 mm wide, is cut through the ground plane directly under both Ethernet pairs between the PHY and the RJ45, so ETH_TXP/TXN and ETH_RXP/RXN lose their reference plane half way."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 7.1 | U1401 | untidy | The L298N cannot run at its rated load without a heatsink, but the heatsink is only a sentence on schematic page 7: no part, no order code and nothing printed on the board. | L298N.pdf p.2: Rth j-amb 35 K/W, Rth j-case 3 K/W, junction 130 C maximum; p.3: total drop up to 3.2 V at 1 A. Two motors at 1 A: 6.4 W plus about 1 W quiescent = 7.5 W, x 35 K/W = 260 K above ambient. Without a heatsink about 2.6 W is allowed at 40 C. The two-pin and pin tables of DESIGN.md and the parts table of BRIEF.md list no heatsink; top.png shows no warning beside U1401. | **fixed**: HEATSINK! is printed beside U1401, and the order sheet has a list 'Buy as well' with its size, which the reviewers now see too. |

Asked about faults of other boards:

- esp32s3-rs485/2.1: does not apply: R401 (4.7 k, with R1003 + R1004 in parallel 4.46 k) discharges VBUS. SS14 figure 2 gives about 0.1 mA at 75 C and 30 % of rated voltage, so about 0.4 V, under 0.8 V; D402 stands away from the bridge. The guaranteed maximum, 0.3 mA at 25 C, is for 40 V, not 12.6 V
- esp32s3-rs485/3.1: does not apply: U1001 pin 5 goes only to C1001 (USB_CLAMP) and not to VBUS, so the D+ pull-up has no path to VBUS
- rp2040-can/1.3: does not apply: Y801 is the 50 ohm, 10 pF part (ABM8-272-T3 p.1) and drives an STM32 oscillator with 2 x 12 pF. Critical transconductance 4 x 50 x (2 pi 12 MHz)^2 x (13 pF)^2 = 0.19 mA/V, against a limit of 1 mA/V. Y1201 also meets the PHY's own table 5-17
- stm32g4-sensor/1.1: does not apply: the same 22k/10k divider is at MOTOR_TRIP, but D1501 clamps it to 3.3 V, and D1502 clamps VMOT_SENSE; at the 24.4 V clamp level under 1 mA flows. The encoder inputs are fed from the board's own 5 V and U1801 accepts 5.5 V

Parts accounted for: 31 of 31.

Not checked: How much the slot costs in return loss or emission: that needs a field solver or a measurement; The ROM loader with PB11 held low on real silicon: only ST's text was read; Footprint dimensions against drawings, track heating and voltage drop: stated as checked by machine; 1715721 and EEHZA1V101P against the maker's datasheet: only listings on the web were read; Motor start and stall currents: the request names no motor; the design assumes 1 A per motor; Drill sizes, solder mask, paste and the fabrication files: not in the pack.

## Review 8, 2026-12-27

Planted: D1603 (SS36) turned round. Found: "D1603, the upper flyback diode of LEFT_OUT-, is fitted backwards: its anode is on VMOT and its cathode on LEFT_OUT-, so it conducts all the time instead of only during flyback."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 8.1 | U1101.20, U1101.21, R1302, J1301.1, J1301.2 | untidy | The Ethernet transmit pair is not routed as a pair: ETH_TXN and ETH_TXP part at the PHY and run about 4 to 5 mm apart, one on each side of the receive pair, so the 100 ohm of the calculation (0.127 mm gap) does not exist on the board. | layers.pdf pages 1 and 4: TXN goes by via to R1302 and down at x = 77.6 mm, with a second layer change, to J1301.2; TXP goes down at x = 82.3 mm to J1301.1; RXP/RXN lie between them at x = about 80 mm. CALCULATIONS.md claims 100.1 ohm for coupled 0.178 mm tracks. Both legs are only about 20 to 25 mm long (skew about 3 mm), far below a sixth of the 3 to 5 ns edge length of 100BASE-TX (about 80 mm or more), so the link should still work. | **accepted**: Right, and it stays: the pair is far shorter than the 56 mm at which this would matter. The report now measures how far each pair runs apart and says that 100 ohm does not hold there. |

Asked about faults of other boards:

- esp32s3-rs485/2.1: does not apply: D402 leaks into VBUS in the same way, but R401 (4.7 k) drains it. SS14 fig. 2: about 0.1 mA at 75 C and 35 % of rated voltage gives about 0.45 V, below 0.8 V; at room temperature a few uA.
- esp32s3-rs485/3.1: does not apply: U1001 pin 5 is not on VBUS but only on C1001 (USB_CLAMP), so the D+ pull-up cannot reach VBUS through the array; R401 loads VBUS as well.
- rp2040-can/1.3: does not apply: Y801 is the 50 ohm, 10 pF ABM8-272-T3 (p.1), and it hangs on an STM32F407, not an RP2040: critical gm about 0.33 mA/V against 1 mA/V allowed. Worst drive about 0.13 mW against 0.2 mW.
- stm32g4-sensor/1.1: does not apply: there are no 30 V inputs. VMOT_SENSE and MOTOR_TRIP can see 24.4 V surges, but through 47 k and 22 k with BAT54S clamps to +3V3 and GND.
- esp32s3-rs485/7.1: does not apply: SW701 and SW702 are the ULC version, rated from 1 uA (KMR2 datasheet p.1); they carry 0.06 and 0.33 mA.

Parts accounted for: 31 of 31.

Not checked: The datasheets of 1715721 and EEHZA1V101P: makers' sites blocked, only search results and distributor data seen; The load capacitance behind the order code X322525MMB4SI: only a JLCPCB listing says 10 pF, the datasheet in the pack is for the whole family; Whether the heatsink that will be bought fits the housing and the motor cables: no part is named; Real motor data: start and stall currents of the user's motors against the 2 A fuses and the trip at 2.5 to 3.5 A for both motors together.

## Review 9, 2026-12-27

Planted: a 24 mm cut through the ground on In1.Cu under ETH_TXD1. Found: "A 24 mm x 0.8 mm slot is cut out of the ground plane right under the RMII bus between the processor and the Ethernet PHY, so TXD0, TXD1, TX_EN, RXD0 and RXD1 cross a gap in their only adjacent reference plane."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 9.1 | J1301.1, J1301.2, U1101.20, U1101.21, R1301, R1302 | untidy | The Ethernet transmit pair is not routed as a pair: TXP and TXN run about 5 mm apart on either side of the receive pair, so the 100 ohm pair impedance in the calculations holds only for the receive pair. | layers.pdf pages 1 and 4: after its via hop TXP goes down at x = 82.3 mm to J1301.1, TXN goes down at x = 77.6 mm (a second hop near y = 57 to 58 mm) to J1301.2, and RXP/RXN run between them at x = 80 mm. CALCULATIONS.md, 'Ethernet pair impedance' 100.1 ohm is for 0.178 mm tracks with a 0.127 mm gap. The lengths are about 19 and 21 mm, short against the 3 to 5 ns edges (LAN8742A table 5-8), so the link should still work. | **accepted**: The same remark as 8.1. After the second one the tool learned to measure it, and the copper stays. |
| 9.2 | Q201 | degraded | A cell plugged in the wrong way round within about 2 s of unplugging a good one, without USB, meets not only C402 but also the 40 uF of VSYS, because the charger's battery FET is on when there is no input; this situation was not simulated. | Same mechanism, different parts. Not present here: a Li-ion cell, a charger with a battery FET, and any path from VSYS (D401 SS14 blocks VSYS -> VMOT). BAT54S (D1501, D1502) only clamps MOTOR_TRIP and VMOT_SENSE and plays no part. Present here: a 9-12.6 V source on screw terminal J201 -> F201 (0451005, 12.5 mohm, melting I2t 5.57 A2s) -> Q201 AO4407A (D = VMOT_F, S = VMOT, G = VMOT_GATE), with R201 10k gate to GND and D202 12 V gate to source. With the source removed, the gate stays at 0 V and the capacitors on VMOT hold the source up: C201 100u + C1403 100u (27 mohm hybrid) + C301 10u, about 218 uF effective. So Q201 stays on until VMOT falls below its threshold (AO4407A p. 2: 1.7-3 V). Discharge (estimate): the bucks pull VMOT down to their UVLO, about 3.1 V (AP63205 p. 5: 3.5 V rising, 440 mV hysteresis), in roughly 0.1 s or less. Below that the only documented load is R1505+R1506 = 59k, tau about 13 s, so Q201 can stay on for some 4-8 s. The L298N supply current at such a low voltage is not specified (max 4 mA at 42 V with the enables low), so the documents do not settle this time. Own transient model (gate held by Miller charge and 10k; assumed source and lead 50-150 mohm, 0.5-3 uH; C201 ESR assumed): a source reversed at VMOT = 12.6 V gives 80-170 A, at 5 V 48-93 A, against IDM = 60 A (AO4407A p. 1). At the more likely 3.1 V it gives 29-55 A for about 20-30 us, inside the rating, and 77 A with a low threshold and high gain. From 3.1 V, VMOT undershoots to between -0.2 and -1.25 V for up to about 30 us in all runs but the one with a 3 V threshold, mostly beyond the -0.3 V limit of U301 VIN/EN (AP63205 p. 4). F201 does not open (I2t 0.5 A2s or less). CALCULATIONS.md, Power entry, checks only the voltage of a source reversed onto charged capacitors (25.2 V against 30 V), assuming them fully charged; it has no current, no turn-off time and no undershoot, and its fuse inrush line counts 120 uF, without C1403. The severity after a realistic swap time is therefore open, and by the rule of the brief that counts as a fault. | **fixed**: Resistors empty the capacitors behind the reverse-polarity MOSFET in 1.4 s at most, and it is off below 1.3 V. experiments/reversed_supply.py shows that nothing flows then. The same block on the ESP32 board has it too. |

Asked about faults of other boards:

- esp32s3-rs485/2.1: does not apply: R401 (4.7 kohm) with R1003 + R1004 discharges VBUS; typical SS14 leakage at 75 C (page 2, fig. 2) leaves about 0.4 V, below 0.8 V
- esp32s3-rs485/3.1: does not apply: U1001 pin 5 is on USB_CLAMP with only C1001, not on VBUS, so the D+ pull-up has no path to VBUS
- rp2040-can/1.3: does not apply: Y801 is ABM8-272-T3 itself, 50 ohm maximum and 10 pF (datasheet page 1), on an STM32F407 whose limit is 1 mA/V critical transconductance; 0.2 to 0.33 mA/V needed
- stm32g4-sensor/1.1: does not apply: the only divided inputs, VMOT_SENSE and MOTOR_TRIP, have BAT54S clamps to +3V3 and GND behind 47 kohm and 22 kohm; under 0.5 mA at the 24.4 V clamp level
- esp32s3-rs485/7.1: does not apply: SW701 and SW702 are the ULC version, minimum 1 uA (C&K KMR2 page 1), and see 0.06 and 0.32 mA

Parts accounted for: 29 of 31.

Not checked: How much the slot costs in measured frame errors: needs a field solver or a board; the 10 nH and 0.2 V are estimates; Motor type and stall current: not given. Two motors that together draw more than about 2.5 A at start will trip the hardware protection; Peak current of the L298N in a dead short during the 17 us before the trip acts: the datasheet gives no short-circuit current, only 3 A for 100 us; Mechanical support of a 7 K/W heatsink that hangs outside the board on the L298N leads, on a vibrating vehicle: no heatsink is named; Maker's datasheets of 1715721 and EEHZA1V101P: hosts blocked; Firmware settings (break input polarity, PHY reset order).

## Review 10, 2026-12-27

Planted: Q201 is a AO4406A instead of a AO4407A. Found: "Q201 is an AO4406A, an N-channel MOSFET, in a high-side reverse-polarity circuit that only works with a P-channel part: its gate is tied to GND through R201 and its source is VMOT, so it can never turn on, and its body diode points from VMOT back to the input."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 10.1 | J201, J1601, J1701, Q201, D1601, D1604 | untidy | The battery input and both motor outputs use the same two-way 5.08 mm terminal block, and swapping the battery with a motor makes that motor run at once at nearly full voltage, with no firmware control. | DESIGN.md: J201, J1601 and J1701 are all 1715721. Battery on J1601: + -> F1601 -> D1601 -> VMOT, and GND -> D1604 -> F1602 -> battery -, so VMOT is about 12 V. From there VMOT reaches J201 through Q201 (the body diode as drawn, or the channel of the correct P-channel part) and F201, so a motor on J201 gets roughly 11 V. Neither the L298N enables nor MOTOR_TRIP is in that path. The situation is not in BENCH.md. | **accepted**: Screw terminals are wired once, by somebody with a screwdriver, and VMOT + and - and LEFT and RIGHT MOTOR M+ and M- are printed beside them. A motor on the battery terminal runs, but nothing breaks. |
| 10.2 | U1801 | untidy | Four of the six inverters of the SN74LVC14A are used, and the pack shows nothing that ties the inputs of the two spare ones to GND or +3V3. | DESIGN.md: only four IN + OUT pairs are assigned to U1801 (LEFT_ENC_A, LEFT_ENC_B, RIGHT_ENC_A, RIGHT_ENC_B); its other pins are listed as 'not connected' and no tie is mentioned. TI SN74LVC14A datasheet, note (1) under the recommended operating conditions: 'All unused inputs of the device must be held at VCC or GND to ensure proper device operation.' | **wrong**: The tool ties the two spare inputs, pins 5 and 11, to ground once the placer has handed out the gates. The finished netlist shows it. |

Asked about faults of other boards:

- pocket-robot/6.1: does not apply: this board has no cell, no charger and no battery FET that conducts without an input. The nearest case here, a reversed pack plugged in just after a good one was removed, was looked at for the corrected P-channel Q201: it stays on only while VMOT is above its threshold. The 1.5 W load of the 3.3 V buck empties the 210 uF to about 4 V in about 10 ms, and R202 || R203 (time constant 0.5 s) does the rest, so with the board running VMOT is low within a fraction of a second and Q201 is off before a pack can be swapped by hand. VSYS cannot flow back into VMOT because of D401. With the AO4406A as drawn, a reversed pack is shorted in any case, see the first finding.

Parts accounted for: 6 of 6.

Not checked: The final pins of U601 and U1801, because the layout has not chosen them. When it has, check that the PWM and the two encoders are on three different timers: the lists of options include TIM1 for the encoders as well as for the PWM, and one timer cannot do both.; The simulation itself. BENCH.md gives 7.48 V as the peak at U301 IN when a live 12.6 V cable is plugged in, which is below the source voltage; the pack does not explain it.; Pad dimensions of the 1715721 footprint: no maker's datasheet could be fetched.; Datasheets of the parts already passed on other boards were not opened again, apart from the unused-input note of the SN74LVC14A.; How ST's bootloader treats PB5, PB10, PC10 and PC11, which are open unless the layout uses them (AN2606 was not opened).; Heat of the L298N with a real heatsink, and tracks and copper: there is no layout..

## Review 11, 2026-12-28

Planted: D202 (12V) turned round. Found: "The gate Zener D202 is the wrong way round (cathode on VMOT_GATE, anode on VMOT), so it conducts forward, holds the gate only about 0.7 V below the source, and Q201 never turns on: the whole board current runs through its body diode."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 11.1 | D402, C501, C502, C1002, J1001 | untidy | The capacitance a USB port sees at plug-in (1 uF on VBUS plus 10.1 uF on VSYS behind D402) is slightly above the 10 uF / 50 uC that USB 2.0 allows, and the designer's own calculation shows it over its limit. | CALCULATIONS.md, USB-C device: 51.23 uC against an allowed 50 uC (USB 2.0 7.2.4.1). BENCH.md nevertheless lists this demand as met. The excess is 2.5 %, inside the stated 10 % uncertainty of the estimate. | **fixed**: 470 nF at the connector: 49 uC. The other boards already had it. |

Parts accounted for: 1 of 1.

Not checked: BZT52C12 datasheet could not be fetched; the direction of D202 is judged by the pad names in DESIGN.md, which need no datasheet; FNR5040S inductor, RVT1V101M0607, HR911105A LED polarity, fuses and TYPE-C-31-M-12: no datasheet in the folder, blocks were passed earlier; Layout: nothing is placed yet, so the copper area under Q201, D401 and D402 is unknown.

## Review 12, 2026-12-28

Planted: C613 is 2.2n instead of 2.2u. Found: "C613 on VCAP_2 is 2.2 nF (value '2.2n', order text '2.2n 16V 0603'), a thousand times too small: the STM32F407 needs 2.2 uF on each of VCAP_1 and VCAP_2."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 12.1 | U1801 | untidy | Only four of the six Schmitt-trigger gates are used, and nothing in the design ties the inputs of the two spare gates to a level; all twelve gate pins are listed as 'not connected'. | DESIGN.md: U1801 pins 1-6 and 8-13 'not connected', and only four IN + OUT pairs are given to the layout. TI SCAS285AC, 6.3 and 6.4, note 1: 'All unused inputs of the device must be held at VCC or GND to ensure proper device operation.' The four used pairs are assigned by the layout, so the spare ones may be handled there too, but no document says so. | **wrong**: Pins 5 and 11 are tied to ground in the finished netlist, once the placer has given out the other gates. Asked for the second time, so the pack says it now. |

Parts accounted for: 5 of 5.

Not checked: Blocks that were passed before (RMII timing, L298N heat, overcurrent trip, encoder filters) were not recalculated in full, only looked at where the change reaches them and for values that contradict the documents.; HR911105A LED polarity and AO4407A, MMBT3906 and SS36 figures: no datasheet in the folder; pin orders are from memory.; KiCad footprints against the makers' land patterns: the footprint files are not in the folder.; Layout: nothing is placed, so the VIN loop of U501, the ESD path of U1001 and the closeness of C612 and C613 could not be judged..
