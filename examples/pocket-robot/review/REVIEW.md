# Reviews of Pocket robot controller, revision A

**The whole circuit, 13 blocks and their connections, was checked by an independent reviewer who found a planted fault (3 times over the versions of this board).**

Made by `boardc review`. Every review was done by an agent that had not seen the design conversation or the other reviews. One fault was planted in each
pack: a reviewer who misses it is replaced.

## Review 1, 2026-12-27

Planted: R203 is 2.2k instead of 22k. Found: "R203 (2.2 k, VBAT to BATT_F) bridges the reverse-polarity MOSFET Q201, so a cell plugged in the wrong way round still pulls the charger's BAT pin below its -0.3 V absolute minimum; the clamp D201 is too soft at that current to prevent it."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 1.1 | J1001, J1101 | degraded | The 6-way motor sockets use one fixed pin order (M+, M-, GND, 3V3, A, B), while N20 motors with encoders are sold with ready-made 6-way cables in other orders, so a bought cable that fits can put a motor output on the encoder's supply or ground. | DESIGN.md J1001/J1101. Orders found by web search (result summaries only, the pages themselves were blocked): Pololu M1, M2, VCC, A, B, GND; the GA12-N20 type has the motor wires at the two ends or in another order, depending on the seller. Example M1, GND, C1, C2, VCC, M2: pin 2 puts the encoder's ground on AOUT2 (up to 4.4 V), pin 3 puts output C1 on GND, pin 5 puts its VCC on an input behind 10 k. The bench only tried 3.4 V and 0 V on A and B, never a cable with another order. | **fixed**: A 3-pin plug for each motor and a 4-pin plug for each encoder. A ready-made 6-way cable no longer fits, and neither does the battery. |
| 1.2 | U401.9, U401.7, R801 | untidy | While USB is plugged in the firmware can see neither the cell voltage (VCELL_SENSE shows the 4.4 V of the charger's output) nor the charge state (CHG goes only to the LED). | DESIGN.md: CHG_LED connects U401.9 to R406 only, R801 is on PWR_ON = VSYS, and OUT is regulated to 4.3 to 4.5 V with USB (SLUS810K p. 8). The 2 Hz fault blink (p. 24) is visible only to a person. | **accepted**: The LED shows it. Whether the robot has to report it over Wi-Fi is a question for the user, and it would need a clamp on a third analogue pin. |

Parts accounted for: 14 of 14.

Not checked: Which finding is the planted fault. No pin, value or missing part breaks a datasheet demand outright; R203 is the only new part whose value leads outside an absolute limit; The ESP32-S3 datasheet and the USB parts are not in the pack; checked from memory and only for their connections; KiCad footprint files and symbols are not in the pack; only names and known dimensions were compared; The motor cable orders and stall currents come from search summaries; the makers' pages were blocked; Which GPIOs the layout will choose: MOTOR_EN should not land on IO39 to IO42 (JTAG, possible pull-up after reset), not verified without the datasheet.

## Review 2, 2026-12-27

Planted: C904 is 2.2n instead of 2.2u. Found: "The bypass capacitor on the DRV8833's internal supply VINT is 2.2 nF; the datasheet demands 2.2 uF, so it is 1000 times too small."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 2.1 | U401.9, U401.10, R801 | untidy | While USB is plugged in the firmware cannot know the cell voltage, whether a cell is there, or whether it is charging: ~CHG drives only the LED and the divider measures VSYS, not VBAT. | DESIGN.md: CHG_LED goes only to R406; R801 is fed from PWR_ON, which is VSYS through SW501; OUT is regulated to 4.4 V whenever USB is present (SLUS810K p. 8). BENCH.md known limit: without a cell the board gets 0.475 A and needs 0.7 A. | **accepted**: Looked at again after 1.2: the charge current could be read at the ISET pin with a resistor, a clamp and an analogue pin. Whether the robot has to report it is a question for the user. |
| 2.2 | R404, R402 | untidy | The assumption allows a cell of '1000 mAh or more' without an upper limit, but the 0.4 A charger with its safety timer is only sure to fill about 2.4 Ah. | SLUS810K p. 9 and 23: timer = 10 x K_TMR x 68 k = 6.8 h at the lowest K_TMR (36 s/k), current = 797 / 2.2 k = 0.362 A at the lowest K_ISET, together 2.46 Ah before any constant-voltage tail; typical 9.07 h x 0.405 A = 3.67 Ah. The timer resistor may be 72 k at most (p. 7), so it cannot be made much longer. | **fixed**: The assumption now says 1000 to 2400 mAh, which is what the timer is sure to fill. |

Parts accounted for: 4 of 4.

Not checked: Whether a 2-pin battery plug (housing 5.8 mm wide, A2001 sheet p. 3) can be pushed into the 4-pin encoder header or the 3-pin motor header of the same family. On the encoder header it could put 4.2 V on the 3.3 V rail (limit 3.6 V). The drawings do not settle it: try it with real parts, or keep J201 away from J1002 and J1102.; Pin 1 side of the CJT connectors against KiCad's JST footprints: compared by the 'Circuit 1' mark and from memory only, the JST site was blocked. The printed names help; check with a meter before the first plug.; BAT54S, PCM12 switch, KMR2 buttons, FNR5040S inductor and TYPE-C-31-M-12: their datasheets could not be fetched or were not searched for; pin functions compared from memory; Real behaviour of the DRV8833 with 2.2 nF at VINT: TI gives no minimum value, only the 2.2 uF demand; Layout, heat spreading and antenna clearance: nothing is placed yet.

## Review 3, 2026-12-27

Planted: U601 is a TPS63002DRCR instead of a TPS63001DRCR. Found: "U601 is a TPS63002DRCR, which is the fixed 5.0 V version, but its output and FB pin are the +3V3 rail, so everything on +3V3 gets 5 V."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 3.1 | J1001, J1002, J1101, J1102 | untidy | No pin name is printed beside the pins of the two motor plugs and the two encoder plugs, although the user has to make these cables, and 3.3 V and ground are at opposite ends of the encoder plug. | DESIGN.md, column Printed (the text on the board beside the pin) is empty for all pins of J1001, J1002, J1101 and J1102, while J201 has + and - and SW501 has ON and OFF. Encoder order is 3V3, A, B, GND: a mirrored cable puts -3.3 V across the encoder. A motor lead (VSYS, up to 4.5 V) crimped into encoder pin 1 feeds +3V3 directly, above the 3.6 V limit of the ESP32 module (p. 27). BENCH.md tries at most 3.4 V, and only on the A and B pins. | **fixed**: The names were left off below 1.6 mm of pitch. They are printed now, turned by 90 degrees, and a test holds every plug that a person wires to it. |

Parts accounted for: 2 of 2.

Not checked: Pad sizes and pin 1 of the four ZH footprints against the KiCad files: the footprints are not in the folder and the dimension numbers are missing in both PDFs.; The current and wire order of a real N20 motor with encoder: no part is named, and the maker's page that was tried is blocked.; The final ESP32 pin choice: the layout has not made it yet.; Datasheets of the small parts in the approved blocks (AO3401A, AO3400A, BAT54S, USBLC6-2SC6, PCM12SMTR, USB-C receptacle, LEDs, fuse, inductor) were not opened; their pins were compared from general knowledge only.; CARDS.md holds only a heading and no figures, so there was nothing to compare with the datasheets..

## Review 4, 2026-12-27

Planted: a 24 mm cut through the ground on In1.Cu under LEFT_IN2. Found: "The ground plane has a slot 24 mm long and 0.8 mm wide (x 27.0 to 51.0, y 30.7 to 31.5 mm) between the processor and the motor driver, and all ten tracks between those two areas cross it."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 4.1 | U401.17, U601.11 | untidy | The heat pads of the charger and of the 3.3 V converter have no vias in them, although the charger is the hottest part and its calculated temperature assumes such vias. | layers.pdf pages 1, 2 and 4: no hole inside the pad of U401 (23.7, 28.9) or U601 (30.5, 30.6), while U901 has twelve. U401 leaves its pad through one corner about 0.7 mm wide with a via beside it, U601 through one track about 0.25 mm wide to one via. TI SLUS810K p. 7 note 2: the thermal resistance is for a pad on the plane through a 2 x 3 via matrix; p. 37: the pad should have multiple vias. CALCULATIONS.md gives 123.4 C of 125 C for U401 at 1.08 to 1.20 W. My estimate is 20 to 35 K/W more without the vias, which is over 125 C in that corner. At 5.0 V, 25 C and a cell at 3.4 V it is about 0.7 W and stays below the limit. U601 loses about 0.3 W and stays cool enough. | **fixed**: The router now puts vias into every cooling pad under a chip, 4 under U401 and 8 under U601, and a check counts them for every chip that burns more than 0.2 W. |

Parts accounted for: 20 of 20.

Not checked: Whether SW501 opens before it closes. The C&K sheet does not say. If not, it shorts VSYS to GND while the lever moves; 1 k between SW501.3 and GND would remove the doubt; Pad sizes and the rotation of parts at assembly: not in this pack; The effect of the slot in numbers: that needs a field simulation or a measurement; The extra thermal resistance of U401: my estimate from copper sizes, not a simulation; Rules for copper and vias under the motion sensor: the datasheet refers to ST note TN0018, which is not here. One ground via is under U1301; The real motors, encoders and cell: only assumptions are given.

## Review 5, 2026-12-27

Planted: D801 is a BAT54C instead of a BAT54S,215. Found: "D801 is ordered as BAT54C (two diodes with a common cathode on pin 3), but the circuit needs the series pair BAT54S: with a BAT54C, pin 2 on +3V3 is an anode and feeds VCELL_SENSE through a forward diode, so the battery measurement always reads full scale."

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 5.1 | U401.17, U601.11 | untidy | The exposed pads of the charger U401 and of the converter U601 have no vias in them; they reach the ground planes only through narrow top-side copper and a few vias beside the chip, while U901 and U701 do have vias in their pads. | layers.pdf pages 1 and 2: no drill inside the pad of U401 (23.7, 28.9) or U601 (30.5, 30.6). BQ24074RGTR.pdf p. 7: the 39.5 C/W figure assumes the pad is tied to the ground plane by a 2 x 3 via matrix. CALCULATIONS.md already puts U401 at 123.4 C of 125 C allowed with the datasheet figure, so there is no margin for a worse thermal path. | **fixed**: The router now puts vias into every cooling pad under a chip, 4 under U401 and 8 under U601, and a check counts them for every chip that burns more than 0.2 W. |

Parts accounted for: 20 of 20.

Not checked: Turn of the parts in the pick-and-place file, above all D401 and D1401: that file is not in the pack; Stall current of the motors that will really be used: no motor datasheet in the pack; Order of the wires in the cell's, motors' and encoders' cables: not in the pack; Exact pad sizes against the land patterns: the brief says a machine checked them; Wi-Fi range and noise of the motors on the supply: needs a built board.

## Review 6, 2026-12-27

Planted: D201 is a BAT54C instead of a BAT54S,215. **Missed, so this review proves nothing.**

| | Where | Grade | Finding | Evidence | Answer |
|---|---|---|---|---|---|
| 6.1 | Q201, R201, D201, U401.2, C403, C601, C901, C902 | degraded | A cell plugged in the wrong way round within about 2 s of unplugging a good one, without USB, meets not only C402 but also the 40 uF of VSYS, because the charger's battery FET is on when there is no input; this situation was not simulated. | TI SLUS810N 9.3.1: without input, Q2 between BAT and OUT is ON. Own transient model of Q201/Q202/R201/R202/C402 gives 21.6 A for the USB case, the same as CALCULATIONS.md. With about 34 uF of effective VSYS capacitance behind 60 mohm and a start at 4.2 V it gives 27.7 A (AO3401A p. 1: 27 A pulsed; the designer's own limit is 22.95 A), and BAT goes to about -0.6 V for about 0.3 ms (SLUS810N 8.1: -0.3 V), because the gate of Q201 follows only through R201 = 1 Mohm. From 3.7 V it is 23.6 A. With the switch off the capacitors need about 0.7 s to fall to 3.7 V and 1.8 s to 3.0 V. The model is simple: the size of the undershoot is an estimate. | **fixed**: True, and at the corner of the datasheet the AO3401A even sees 29.6 A. It is an AON7421 now: 200 A pulsed, avalanche tested at 50 A against 36.8 A. experiments/reversed_cell.py computes the pulse. The driver is a BSS138 with 470k, because the leakage of an AO3400A could have opened the gate. |
| 6.2 | U401.5, U401.6, BENCH.md known limit | untidy | BENCH.md counts on 0.475 A from a 4.4 V USB supply without a cell, but in the chosen USB500 mode the charger throttles its input current when IN falls to 4.35 to 4.63 V. | TI SLUS810N 8.5: VIN-DPM 4.35 / 4.5 / 4.63 V for EN2 = LO, EN1 = X; 9.3.4.1.1 describes the reduction. Here EN2 = GND and EN1 = VSYS. | **fixed**: The known limit now says that the charger backs off when USB sags below 4.6 V. |
| 6.3 | SW501.2, R501, U601.6 | untidy | PWR_ON has no capacitor, so a contact of the slide switch that opens for some tens of microseconds on a shaking robot switches the 3.3 V converter off. | C&K PCM p. I-44 gives no bounce, vibration or minimum-current figure, and the contacts are silver with only about 25 uA through them. PWR_ON is held only by 1 Mohm in parallel with 200 kohm, so with some 20 pF it falls below the 0.4 V of EN (TI SLVS520C p. 5) in under 10 us. About 42 uF at 0.1 to 0.35 A then loses 0.3 V in 36 to 126 us. Not proven that the contact opens in use. | **fixed**: 100 nF at PWR_ON hold the converter on for 10 ms while a contact bounces. |

Parts accounted for: 1 of 1.

Not checked: THE PLANTED FAULT WAS NOT IDENTIFIED. Every pin and every value was compared as listed under 'checked' and no serious, clearly planted fault was found. None of the findings above is claimed to be it.; JST, C&K KMR2, Littelfuse 466, Changjiang inductor, Kento LED and Nexperia BAT54S datasheets: hosts blocked or no PDF served; Footprints against the real parts, including the four shell pads of SW501, which DESIGN.md does not list: no footprint files in the folder; Heat of the finished board: the board rise used in the calculations is not explained.

## Review 7, 2026-12-27

Planted: Q201 is a AON7410 instead of a AON7421. Found: "Q201 is an AON7410, an N-channel MOSFET, in a high-side battery switch that is wired for a P-channel one (source on VBAT, drain on BATT_F, gate pulled to ground by Q202 to switch on): it can never turn on, and its body diode points from the board to the cell, so a cell that is the right way round is blocked and a cell that is the wrong way round is let through."

No other findings.

Parts accounted for: 6 of 6.

Not checked: The footprint of Q201 (TI NexFET VSON-8 3.3 x 3.3 mm) against the AOS DFN 3x3 EP package: the datasheet in the pack has no package drawing, and I could not confirm that the outline I found on the AOS site is the one for this part.; Whether a genuine JST PHR-2 plug fits the CJT A2001WR-S-2P: the CJT datasheet names only its own housing.; KiCad footprint files were not opened, because they lie outside this folder; pad sizes were compared from memory.; The inside of the blocks that were already passed, and the pins of U701 that the layout will choose.; No simulation was run; currents with a reversed cell are estimates from assumed loop resistances.; For openness: one file-name search ran over the whole disk and listed paths outside this folder, one of them in what looks like the source project. No file outside this folder was opened..

## Review 8, 2026-12-28

Planted: R301 is 51k instead of 5.1k. Found: "R301, the pull-down on CC1, is 51 k instead of 5.1 k (R302 on CC2 is right), so a USB-C source sees nothing connected whenever the plug puts its CC wire on A5: serious, to be corrected before ordering."

No other findings.

Parts accounted for: 20 of 20.

Not checked: Footprints against the makers' drawings, except the battery plug: the KiCad files are not in the folder. Look at Q201 in particular (land pattern of a TI part under an AOS part); Pins that the layout will choose, antenna clearance, thermal vias and copper under U401, U601, U901 and Q201: there is no layout yet; The microsecond current pulse through the charger's battery FET when a reversed cell meets a charged board: TI gives only 5 A continuous (SLUS810K p. 6). By my estimate the heat is about 0.2 mJ, so I do not expect damage; The simulation behind BENCH.md and experiments/reversed_cell.py: not in the folder, results taken as given; USB Type-C, USB 2.0 and I2C specifications: not in the folder, limits quoted from knowledge; Stock and exact order codes at the supplier.
