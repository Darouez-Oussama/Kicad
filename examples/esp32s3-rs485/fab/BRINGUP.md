# First power-up of ESP32-S3 RS-485 gateway, rev A

One step at a time. A reading that surprises you is information: write it down before you change anything.

| Step | Do | Expect | Measured |
|---|---|---|---|
| 1 | Look at Q201, D201, D202, D301, D302, U401, U501, U601, U701, D701, D901, D902 | pin 1 and polarity as in `report.html`, no bridges | |
| 2 | Unpowered: resistance from VIN_IN (J201 pin 1) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 3 | Unpowered: resistance from VIN_F (F201 pin 2) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 4 | Unpowered: resistance from VIN (TP1002) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 5 | Unpowered: resistance from VBUS (C601 pin 1) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 6 | Unpowered: resistance from VSYS (C401 pin 1) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 7 | Unpowered: resistance from +3V3 (TP1003) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 8 | Bench supply on J201 (VIN 9-14.5V): 11.8 V, current limit 100 mA, nothing else plugged in | limit not reached. If it is, switch off and look for what is warm | |
| 9 | Voltage of VIN at TP1002 | 9.00 to 14.50 V | |
| 10 | Voltage of VSYS at C401 pin 1 | 3.96 to 24.20 V | |
| 11 | Voltage of +3V3 at TP1003 | 3.23 to 3.37 V | |
| 12 | Switch off and unplug the first supply. Feed only J601 (USB-C): 5.0 V, current limit 100 mA | limit not reached, and the supplies that this input feeds read the same as before | |
| 13 | Back to normal supply. Raise the current limit to the design value and connect the loads | VIN_IN: up to 0.5 A, 6 mV lost on the way to F201.1; VIN_F: up to 0.5 A, 2 mV lost on the way to Q201.8; VIN: up to 0.37 A, 14 mV lost on the way to D301.2; VSYS: up to 0.66 A, 6 mV lost on the way to U401.2; +3V3: up to 0.66 A, 26 mV lost on the way to U501.2 | |
| 14 | After ten minutes at full load, temperature by camera or touch | board under U401 about 24 K above the room; board under D301 about 24 K above the room; board under U501 about 21 K above the room | |
| 15 | Connect the debugger, or the bootloader over USB | the chip answers | |

Then one function at a time. These are the paths the wiring tests proved, so a fault here is in assembly or firmware:

| Function | Path | Works |
|---|---|---|
| USB D+ to the module | USB-C:D+ -> U501.14 (USB_D+) | |
| USB D- to the module | USB-C:D- -> U501.13 (USB_D-) | |
| Bus A | RS-485:A -> U701.6 (A) | |
| Bus B | RS-485:B -> U701.7 (B) | |
| Module transmits into the bus driver | THVD1400DR:DI -> U501.17 (UART2_TX) | |
| Module hears the bus receiver | THVD1400DR:RO -> U501.20 (UART2_RX) | |
| I2C data | QWIIC:SDA -> U501.25 (I2C0_SDA) | |
| I2C clock | QWIIC:SCL -> U501.31 (I2C0_SCL) | |
| Qwiic is a 3.3 V system | QWIIC:3V3 is on +3V3 | |
