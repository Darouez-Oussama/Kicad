# First power-up of CAN sensor node, rev A

One step at a time. A reading that surprises you is information: write it down before you change anything.

| Step | Do | Expect | Measured |
|---|---|---|---|
| 1 | Look at Q201, D201, D202, U301, U401, D801, D802, D901, D902, U1001, D1001, D1201, D1202 | pin 1 and polarity as in `report.html`, no bridges | |
| 2 | Unpowered: resistance from VIN_IN (J201 pin 1) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 3 | Unpowered: resistance from VIN_F (F201 pin 2) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 4 | Unpowered: resistance from VIN (TP1302) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 5 | Unpowered: resistance from +3V3 (TP1303) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 6 | Unpowered: resistance from +3V3A (C406 pin 1) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 7 | Bench supply on J201 (VIN 9-14.5V): 11.8 V, current limit 100 mA, nothing else plugged in | limit not reached. If it is, switch off and look for what is warm | |
| 8 | Voltage of VIN at TP1302 | 9.00 to 14.50 V | |
| 9 | Voltage of +3V3 at TP1303 | 3.23 to 3.37 V | |
| 10 | Voltage of +3V3A at C406 pin 1 | 3.23 to 3.37 V | |
| 11 | Back to normal supply. Raise the current limit to the design value and connect the loads | VIN_IN: up to 0.3 A, 2 mV lost on the way to F201.1; VIN_F: up to 0.3 A, 2 mV lost on the way to Q201.8; VIN: up to 0.15 A, 2 mV lost on the way to U301.2; +3V3: up to 0.27 A, 11 mV lost on the way to J1101.2 | |
| 12 | After ten minutes at full load, temperature by camera or touch | board under U301 about 6 K above the room; board under U401 about 6 K above the room | |
| 13 | Connect the debugger, or the bootloader over USB | the chip answers | |

Then one function at a time. These are the paths the wiring tests proved, so a fault here is in assembly or firmware:

| Function | Path | Works |
|---|---|---|
| Input 1 to the converter | AIN1/AIN2:AIN1 -> U401.28 (ADC1_IN5) | |
| Input 2 to the converter | AIN1/AIN2:AIN2 -> U401.16 (ADC1_IN15) | |
| Input 3 to the converter | AIN3/AIN4:AIN3 -> U401.25 (ADC1_IN14) | |
| Input 4 to the converter | AIN3/AIN4:AIN4 -> U401.11 (ADC1_IN4) | |
| CAN high | CAN:H -> U1001.7 (CANH) | |
| CAN low | CAN:L -> U1001.6 (CANL) | |
| Transmit comes from the CAN controller | SN65HVD233DR:D -> U401.34 (FDCAN1_TX) | |
| Receive goes to the CAN controller | SN65HVD233DR:R -> U401.33 (FDCAN1_RX) | |
| I2C data | QWIIC:SDA -> U401.46 (I2C1_SDA) | |
| I2C clock | QWIIC:SCL -> U401.39 (I2C1_SCL) | |
