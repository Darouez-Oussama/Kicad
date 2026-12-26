# Reviews of Differential drive controller, revision A

**The design or its copper has changed since the last review. 2 more clean reviews needed.**

Made by `boardc review`. Every review was done by an agent that had not seen the design conversation or the other reviews. One fault was planted in each
pack: a reviewer who misses it is replaced.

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

## Review 4

Packed, waiting for a reviewer.

## Review 5

Packed, waiting for a reviewer.
