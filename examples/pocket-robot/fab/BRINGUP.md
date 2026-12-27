# First power-up of Pocket robot controller, rev A

One step at a time. A reading that surprises you is information: write it down before you change anything.

| Step | Do | Expect | Measured |
|---|---|---|---|
| 1 | Look at Q201, Q202, D201, U301, U401, D401, U601, U701, D801, U901, U1301, D1401 | pin 1 and polarity as in `report.html`, no bridges | |
| 2 | Unpowered: resistance from BATT_IN (J201 pin 1) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 3 | Unpowered: resistance from BATT_F (F201 pin 2) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 4 | Unpowered: resistance from VBAT (TP1502) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 5 | Unpowered: resistance from VBUS (C302 pin 1) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 6 | Unpowered: resistance from VSYS (TP1503) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 7 | Unpowered: resistance from +3V3 (TP1504) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 8 | Bench supply on J201 (LiPo 3.7V): 3.7 V, current limit 100 mA, nothing else plugged in | limit not reached. If it is, switch off and look for what is warm | |
| 9 | Voltage of VBAT at TP1502 | 3.00 to 4.25 V | |
| 10 | Voltage of VSYS at TP1503 | 2.75 to 4.50 V | |
| 11 | Voltage of +3V3 at TP1504 | 3.20 to 3.40 V | |
| 12 | Switch off and unplug the first supply. Feed only J301 (USB-C): 5.0 V, current limit 100 mA | limit not reached, and the supplies that this input feeds read the same as before | |
| 13 | Back to normal supply. Raise the current limit to the design value and connect the loads | BATT_IN: up to 1.8 A, 2 mV lost on the way to F201.1; BATT_F: up to 1.8 A, 2 mV lost on the way to Q201.3; VBUS: up to 0.5 A, 17 mV lost on the way to U401.13; VSYS: up to 1.7 A, 28 mV lost on the way to U901.12; +3V3: up to 0.64 A, 10 mV lost on the way to U701.2 | |
| 14 | After ten minutes at full load, temperature by camera or touch | board under U401 about 38 K above the room; board under U601 about 33 K above the room; board under U701 about 29 K above the room; board under Q201 about 27 K above the room | |
| 15 | Connect the debugger, or the bootloader over USB | the chip answers | |

Then one function at a time. These are the paths the wiring tests proved, so a fault here is in assembly or firmware:

| Function | Path | Works |
|---|---|---|
| USB D+ to the module | USB-C:D+ -> U701.14 (USB_D+) | |
| USB D- to the module | USB-C:D- -> U701.13 (USB_D-) | |
| Left motor plus | DRV8833PWPR:AOUT1 -> J1001.1 (M+) | |
| Left motor minus | DRV8833PWPR:AOUT2 -> J1001.2 (M-) | |
| Right motor plus | DRV8833PWPR:BOUT1 -> J1101.1 (M+) | |
| Right motor minus | DRV8833PWPR:BOUT2 -> J1101.2 (M-) | |
| Left speed comes from a timer | DRV8833PWPR:AIN1 -> U701.20 (TIM1_CH1) | |
| Right speed comes from a timer | DRV8833PWPR:BIN1 -> U701.23 (TIM1_CH3) | |
| Left encoder A | LEFT ENC:A -> U701.17 (GPIO) | |
| Left encoder B | LEFT ENC:B -> U701.19 (GPIO) | |
| Right encoder A | RIGHT ENC:A -> U701.25 (GPIO) | |
| Right encoder B | RIGHT ENC:B -> U701.24 (GPIO) | |
| The distance sensor's data | QWIIC:SDA -> U701.32 (I2C0_SDA) | |
| The distance sensor's clock | QWIIC:SCL -> U701.33 (I2C0_SCL) | |
| The motion sensor's data | LSM6DS3TR-C:SDA -> U701.32 (I2C0_SDA) | |
| The motion sensor's clock | LSM6DS3TR-C:SCL -> U701.33 (I2C0_SCL) | |
| The charger is fed from USB, before the switch | BQ24074RGTR:IN is on VBUS | |
| The switch decides over the 3.3 V, not over the charger | TPS63001DRCR:EN is on /Power/PWR_ON | |
| Encoders run from 3.3 V, like the processor that reads them | LEFT ENC:3V3 is on +3V3 | |
| Qwiic is a 3.3 V system | QWIIC:3V3 is on +3V3 | |
