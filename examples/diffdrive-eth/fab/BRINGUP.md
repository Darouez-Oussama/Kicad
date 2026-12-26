# First power-up of Differential drive controller, rev A

One step at a time. A reading that surprises you is information: write it down before you change anything.

| Step | Do | Expect | Measured |
|---|---|---|---|
| 1 | Look at Q201, D201, D202, C201, U301, D401, D402, U501, U601, U1001, U1101, U1401, C1403, D1501, D1502, D1503, D1504, D1601, D1602, D1603, D1604, U1701, D2001, D2002, D2003 | pin 1 and polarity as in `report.html`, no bridges | |
| 2 | Unpowered: resistance from VMOT_IN (J201 pin 1) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 3 | Unpowered: resistance from VMOT_F (F201 pin 2) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 4 | Unpowered: resistance from VMOT (TP2102) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 5 | Unpowered: resistance from +5V (TP2103) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 6 | Unpowered: resistance from VBUS (C1002 pin 1) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 7 | Unpowered: resistance from VSYS (TP2104) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 8 | Unpowered: resistance from +3V3 (TP2105) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 9 | Unpowered: resistance from +3V3A (C609 pin 1) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 10 | Unpowered: resistance from +3V3_ETH (C1101 pin 1) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 11 | Bench supply on J201 (VMOT 9-12.6V): 10.8 V, current limit 100 mA, nothing else plugged in | limit not reached. If it is, switch off and look for what is warm | |
| 12 | Voltage of VMOT at TP2102 | 9.00 to 12.60 V | |
| 13 | Voltage of +5V at TP2103 | 4.90 to 5.10 V | |
| 14 | Voltage of VSYS at TP2104 | 3.96 to 24.20 V | |
| 15 | Voltage of +3V3 at TP2105 | 3.23 to 3.37 V | |
| 16 | Voltage of +3V3A at C609 pin 1 | 3.23 to 3.37 V | |
| 17 | Voltage of +3V3_ETH at C1101 pin 1 | 3.23 to 3.37 V | |
| 18 | Switch off and unplug the first supply. Feed only J1001 (USB-C): 5.0 V, current limit 100 mA | limit not reached, and the supplies that this input feeds read the same as before | |
| 19 | Back to normal supply. Raise the current limit to the design value and connect the loads | VMOT_IN: up to 2.8 A, 6 mV lost on the way to F201.1; VMOT_F: up to 2.8 A, 2 mV lost on the way to Q201.5; VMOT: up to 2.5 A, 6 mV lost on the way to U1401.4; +5V: up to 0.14 A, 5 mV lost on the way to J1801.1; VSYS: up to 0.43 A, 27 mV lost on the way to U501.2; +3V3: up to 0.3 A, 2 mV lost on the way to U1101.9 | |
| 20 | After ten minutes at full load, temperature by camera or touch | board under D401 about 18 K above the room; board under Q201 about 17 K above the room; board under R1501 about 17 K above the room; board under R1601 about 16 K above the room | |
| 21 | Connect the debugger, or the bootloader over USB | the chip answers | |

Then one function at a time. These are the paths the wiring tests proved, so a fault here is in assembly or firmware:

| Function | Path | Works |
|---|---|---|
| Left encoder A reaches a timer | LEFT ENC:A -> U601.92 (TIM4_CH1) | |
| Left encoder B reaches a timer | LEFT ENC:B -> U601.93 (TIM4_CH2) | |
| Right encoder A reaches a timer | RIGHT ENC:A -> U601.91 (TIM3_CH2) | |
| Right encoder B reaches a timer | RIGHT ENC:B -> U601.90 (TIM3_CH1) | |
| Left speed is a PWM | L298N:EnA -> U601.65 (TIM8_CH3) | |
| Right speed is a PWM | L298N:EnB -> U601.63 (TIM8_CH1) | |
| Left motor plus | LEFT MOTOR:M+ -> U1401.2 (OUT1) | |
| Right motor plus | RIGHT MOTOR:M+ -> U1401.13 (OUT3) | |
| Left motor current is measured | L298N:SENSE_A -> U601.26 (ADC1_IN3) | |
| Right motor current is measured | L298N:SENSE_B -> U601.36 (ADC1_IN9) | |
| USB D+ | USB-C:D+ -> U601.71 (USB_OTG_FS_DP) | |
| USB D- | USB-C:D- -> U601.70 (USB_OTG_FS_DM) | |
| Ethernet transmit + | ETHERNET:TD+ -> U1101.21 (TXP) | |
| Ethernet transmit - | ETHERNET:TD- -> U1101.20 (TXN) | |
| Ethernet receive + | ETHERNET:RD+ -> U1101.23 (RXP) | |
| Ethernet receive - | ETHERNET:RD- -> U1101.22 (RXN) | |
| 50 MHz reaches the MAC | LAN8742AI-CZ-TR:~{INT}/REFCLKO -> U601.24 (ETH_REF_CLK) | |
| PHY RXD0 to MAC RXD0 | LAN8742AI-CZ-TR:RXD0/MODE0 -> U601.33 (ETH_RXD0) | |
| PHY RXD1 to MAC RXD1 | LAN8742AI-CZ-TR:RXD1/MODE1 -> U601.34 (ETH_RXD1) | |
| MAC TXD0 to PHY TXD0 | LAN8742AI-CZ-TR:TXD0 -> U601.51 (ETH_TXD0) | |
| MAC TXD1 to PHY TXD1 | LAN8742AI-CZ-TR:TXD1 -> U601.52 (ETH_TXD1) | |
| Firmware controls the PHY reset | LAN8742AI-CZ-TR:~{RST} -> U601.46 (GPIO) | |
| The chip can tell whether USB is plugged in | USB-C:VBUS -> U601.2 (GPIO) | |
| Motor voltage never reaches a logic pin | L298N:OUT1 -> nothing on STM32F407VGT6 that can be * | |
| Left encoder uses one timer | Left encoder A reaches a timer and Left encoder B reaches a timer share TIM4 | |
| Right encoder uses one timer | Right encoder A reaches a timer and Right encoder B reaches a timer share TIM3 | |
| Both speeds share one timer | Left speed is a PWM and Right speed is a PWM share TIM8 | |
| Encoders get 5 V | LEFT ENC:5V is on +5V | |
