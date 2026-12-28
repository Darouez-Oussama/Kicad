# First power-up of Greenhouse controller, rev A

One step at a time. A reading that surprises you is information: write it down before you change anything.

| Step | Do | Expect | Measured |
|---|---|---|---|
| 1 | Look at Q201, Q202, D201, D202, Q203, D203, D204, C201, D301, D302, U401, U501, U601, U701, D701, D702, U801, D801, D802, D901, D1001, D1101, U1201, D1301 | pin 1 and polarity as in `report.html`, no bridges | |
| 2 | Unpowered: resistance from +12V_IN (J201 pin 1) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 3 | Unpowered: resistance from +12V_F (F201 pin 2) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 4 | Unpowered: resistance from +12V (TP1402) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 5 | Unpowered: resistance from +12V_M (Q201 pin 5) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 6 | Unpowered: resistance from VBUS (C602 pin 1) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 7 | Unpowered: resistance from VSYS (C401 pin 1) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 8 | Unpowered: resistance from +3V3 (TP1403) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 9 | Bench supply on J201 (+12V 11.4-12.6V): 12.0 V, current limit 100 mA, nothing else plugged in | limit not reached. If it is, switch off and look for what is warm | |
| 10 | Voltage of +12V at TP1402 | 11.40 to 12.60 V | |
| 11 | Voltage of +12V_M at Q201 pin 5 | 11.40 to 12.60 V | |
| 12 | Voltage of VSYS at C401 pin 1 | 3.85 to 24.20 V | |
| 13 | Voltage of +3V3 at TP1403 | 3.23 to 3.37 V | |
| 14 | Switch off and unplug the first supply. Feed only J601 (USB-C): 5.0 V, current limit 100 mA | limit not reached, and the supplies that this input feeds read the same as before | |
| 15 | Back to normal supply. Raise the current limit to the design value and connect the loads | +12V_IN: up to 1.6 A, 1 mV lost on the way to F201.1; +12V_F: up to 1.6 A, 2 mV lost on the way to Q201.3; +12V: up to 1.6 A, 6 mV lost on the way to U801.10; +12V_M: up to 1.6 A, 5 mV lost on the way to Q203.8; VSYS: up to 0.68 A, 10 mV lost on the way to U401.2; +3V3: up to 0.62 A, 7 mV lost on the way to J1001.2 | |
| 16 | After ten minutes at full load, temperature by camera or touch | board under D301 about 24 K above the room; board under U401 about 23 K above the room; board under U501 about 21 K above the room; board under Q203 about 19 K above the room | |
| 17 | Connect the debugger, or the bootloader over USB | the chip answers | |

Then one function at a time. These are the paths the wiring tests proved, so a fault here is in assembly or firmware:

| Function | Path | Works |
|---|---|---|
| Soil probe 1 reaches a converter that works beside Wi-Fi | SOIL 1:OUT -> U501.6 (ADC1_IN5) | |
| Soil probe 2 reaches a converter that works beside Wi-Fi | SOIL 2:OUT -> U501.39 (ADC1_IN0) | |
| Air sensor data | AIR:SDA -> U501.5 (I2C0_SDA) | |
| Air sensor clock | AIR:SCL -> U501.10 (I2C0_SCL) | |
| The processor switches the pump | PUMP:+ -> U501.17 (GPIO) | |
| The processor switches the fan | FAN:+ -> U501.19 (GPIO) | |
| It is programmed over USB | USB-C:D+ -> U501.14 (USB_D+) | |
| The probes run from 3.3 V, so their output cannot exceed what the converter stands | SOIL 1:3V3 is on +3V3 | |
