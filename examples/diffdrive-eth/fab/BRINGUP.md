# First power-up of Differential drive controller, rev A

One step at a time. A reading that surprises you is information: write it down before you change anything.

| Step | Do | Expect | Measured |
|---|---|---|---|
| 1 | Look at Q201, D201, D202, C201, U301, D401, D402, U501, U601, U1001, U1101, U1401, C1403, Q1501, D1501, D1502, D1601, D1602, D1603, D1604, D1701, D1702, D1703, D1704, U1801, D2101, D2102, D2103 | pin 1 and polarity as in `report.html`, no bridges | |
| 2 | Unpowered: resistance from VMOT_IN (J201 pin 1) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 3 | Unpowered: resistance from VMOT_F (F201 pin 2) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 4 | Unpowered: resistance from VMOT (TP2202) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 5 | Unpowered: resistance from +5V (TP2203) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 6 | Unpowered: resistance from VBUS (C1002 pin 1) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 7 | Unpowered: resistance from VSYS (TP2204) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 8 | Unpowered: resistance from +3V3 (TP2205) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 9 | Unpowered: resistance from +3V3A (C609 pin 1) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 10 | Unpowered: resistance from +3V3_ETH (C1101 pin 1) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 11 | Unpowered: resistance from VMOT_BRIDGE (C1401 pin 1) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 12 | Bench supply on J201 (VMOT 9-12.6V): 10.8 V, current limit 100 mA, nothing else plugged in | limit not reached. If it is, switch off and look for what is warm | |
| 13 | Voltage of VMOT at TP2202 | 9.00 to 12.60 V | |
| 14 | Voltage of +5V at TP2203 | 4.90 to 5.10 V | |
| 15 | Voltage of VSYS at TP2204 | 3.96 to 24.20 V | |
| 16 | Voltage of +3V3 at TP2205 | 3.23 to 3.37 V | |
| 17 | Voltage of +3V3A at C609 pin 1 | 3.23 to 3.37 V | |
| 18 | Voltage of +3V3_ETH at C1101 pin 1 | 3.23 to 3.37 V | |
| 19 | Voltage of VMOT_BRIDGE at C1401 pin 1 | 0.00 to 24.40 V | |
| 20 | Switch off and unplug the first supply. Feed only J1001 (USB-C): 5.0 V, current limit 100 mA | limit not reached, and the supplies that this input feeds read the same as before | |
| 21 | Back to normal supply. Raise the current limit to the design value and connect the loads | VMOT_IN: up to 2.8 A, 6 mV lost on the way to F201.1; VMOT_F: up to 2.8 A, 2 mV lost on the way to Q201.8; VMOT: up to 2.5 A, 5 mV lost on the way to R1501.1; +5V: up to 0.14 A, 7 mV lost on the way to J1901.1; VSYS: up to 0.43 A, 10 mV lost on the way to U501.3; +3V3: up to 0.3 A, 4 mV lost on the way to FB1101.1; VMOT_BRIDGE: up to 2 A, 4 mV lost on the way to U1401.4 | |
| 22 | After ten minutes at full load, temperature by camera or touch | board under R1501 about 29 K above the room; board under R1601 about 25 K above the room; board under R1701 about 24 K above the room; board under U301 about 21 K above the room | |
| 23 | Connect the debugger, or the bootloader over USB | the chip answers | |

Then one function at a time. These are the paths the wiring tests proved, so a fault here is in assembly or firmware:

| Function | Path | Works |
|---|---|---|
| Left encoder A reaches a timer | LEFT ENC:A -> U601.77 (TIM2_CH1) | |
| Left encoder B reaches a timer | LEFT ENC:B -> U601.89 (TIM2_CH2) | |
| Right encoder A reaches a timer | RIGHT ENC:A -> U601.92 (TIM4_CH1) | |
| Right encoder B reaches a timer | RIGHT ENC:B -> U601.93 (TIM4_CH2) | |
| Left speed is a PWM | L298N:EnA -> U601.42 (TIM1_CH2) | |
| Right speed is a PWM | L298N:EnB -> U601.45 (TIM1_CH4) | |
| Left motor plus | LEFT MOTOR:M+ -> U1401.2 (OUT1) | |
| Right motor plus | RIGHT MOTOR:M+ -> U1401.13 (OUT3) | |
| Left motor current is measured | L298N:SENSE_A -> U601.30 (ADC1_IN5) | |
| Right motor current is measured | L298N:SENSE_B -> U601.35 (ADC1_IN8) | |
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
| Firmware controls the PHY reset | LAN8742AI-CZ-TR:~{RST} -> U601.43 (GPIO) | |
| An overcurrent reaches a break input | MMBT3906LT1G:C -> U601.31 (TIM1_BKIN) | |
| The chip can tell whether USB is plugged in | USB-C:VBUS -> U601.53 (GPIO) | |
| Motor voltage never reaches a logic pin | L298N:OUT1 -> nothing on STM32F407VGT6 that can be * | |
| Left encoder uses one timer | Left encoder A reaches a timer and Left encoder B reaches a timer share TIM2 | |
| Right encoder uses one timer | Right encoder A reaches a timer and Right encoder B reaches a timer share TIM4 | |
| Both speeds share one timer | Left speed is a PWM and Right speed is a PWM share TIM1 | |
| The break input belongs to the timer of the speeds | An overcurrent reaches a break input and Left speed is a PWM and Right speed is a PWM share TIM1 | |
| Encoders get 5 V | LEFT ENC:5V is on +5V | |
