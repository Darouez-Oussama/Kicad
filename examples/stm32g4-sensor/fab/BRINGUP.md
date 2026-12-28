# First power-up of CAN sensor node, rev A

One step at a time. A reading that surprises you is information: write it down before you change anything.

| Step | Do | Expect | Measured |
|---|---|---|---|
| 1 | Look at Q201, Q202, D201, D202, Q203, D203, D204, U301, U401, D801, D802, D901, D902, U1001, D1001, D1201, D1202 | pin 1 and polarity as in `report.html`, no bridges | |
| 2 | Unpowered: resistance from VIN_IN (J201 pin 1) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 3 | Unpowered: resistance from VIN_F (F201 pin 2) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 4 | Unpowered: resistance from VIN (TP1302) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 5 | Unpowered: resistance from VIN_M (Q201 pin 5) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 6 | Unpowered: resistance from +3V3 (TP1303) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 7 | Unpowered: resistance from +3V3A (C406 pin 1) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 8 | Bench supply on J201 (VIN 9-14.5V): 11.8 V, current limit 100 mA, nothing else plugged in | limit not reached. If it is, switch off and look for what is warm | |
| 9 | Voltage of VIN at TP1302 | 9.00 to 14.50 V | |
| 10 | Voltage of VIN_M at Q201 pin 5 | 9.00 to 14.50 V | |
| 11 | Voltage of +3V3 at TP1303 | 3.23 to 3.37 V | |
| 12 | Voltage of +3V3A at C406 pin 1 | 3.23 to 3.37 V | |
| 13 | Back to normal supply. Raise the current limit to the design value and connect the loads | VIN_IN: up to 0.3 A, 4 mV lost on the way to F201.1; VIN_F: up to 0.3 A, 2 mV lost on the way to Q201.3; VIN: up to 0.15 A, 2 mV lost on the way to U301.2; VIN_M: up to 0.3 A, 1 mV lost on the way to Q203.8; +3V3: up to 0.27 A, 5 mV lost on the way to J1101.2 | |
| 14 | After ten minutes at full load, temperature by camera or touch | board under U401 about 7 K above the room; board under U301 about 7 K above the room | |
| 15 | Connect the debugger, or the bootloader over USB | the chip answers | |

Then one function at a time. These are the paths the wiring tests proved, so a fault here is in assembly or firmware:

| Function | Path | Works |
|---|---|---|
| Input 1 to the converter | AIN1/AIN2:AIN1 -> U401.11 (ADC1_IN4) | |
| Input 2 to the converter | AIN1/AIN2:AIN2 -> U401.16 (ADC1_IN15) | |
| Input 3 to the converter | AIN3/AIN4:AIN3 -> U401.25 (ADC1_IN14) | |
| Input 4 to the converter | AIN3/AIN4:AIN4 -> U401.28 (ADC1_IN5) | |
| CAN high | CAN:H -> U1001.7 (CANH) | |
| CAN low | CAN:L -> U1001.6 (CANL) | |
| Transmit comes from the CAN controller | TCAN3414DR:TXD -> U401.34 (FDCAN1_TX) | |
| Receive goes to the CAN controller | TCAN3414DR:RXD -> U401.33 (FDCAN1_RX) | |
| I2C data | QWIIC:SDA -> U401.46 (I2C1_SDA) | |
| I2C clock | QWIIC:SCL -> U401.39 (I2C1_SCL) | |
