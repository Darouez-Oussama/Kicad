# Reviews of Pocket robot controller, revision A

**Circuit checked before the layout: 13 blocks and their connections, each passed by an independent reviewer who found a planted fault (3 checks for this board, the rest on boards before it).**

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

## Review 4

Packed, waiting for a reviewer.

## Review 5

Packed, waiting for a reviewer.
