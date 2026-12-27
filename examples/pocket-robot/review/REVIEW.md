# Reviews of Pocket robot controller, revision A

**Nobody independent has checked Charger, 0.4 A, Left motor and encoder, Right motor and encoder, Connections between the blocks. Run `boardc review --circuit`.**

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

## Review 2

Packed, waiting for a reviewer.
