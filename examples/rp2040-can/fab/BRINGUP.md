# First power-up of RP2040 USB-CAN adapter, rev A

One step at a time. A reading that surprises you is information: write it down before you change anything.

| Step | Do | Expect | Measured |
|---|---|---|---|
| 1 | Look at U201, U301, U401, U601, U701, D701, D801, D802 | pin 1 and polarity as in `report.html`, no bridges | |
| 2 | Unpowered: resistance from VBUS (C201 pin 1) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 3 | Unpowered: resistance from +3V3 (TP902) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 4 | Unpowered: resistance from +1V1 (TP903) to ground | not a short: above 50 Ω, rising while the capacitors charge | |
| 5 | Bench supply on J601 (USB-C): 5.0 V, current limit 100 mA, nothing else plugged in | limit not reached. If it is, switch off and look for what is warm | |
| 6 | Voltage of +3V3 at TP902 | 3.23 to 3.37 V | |
| 7 | Voltage of +1V1 at TP903 | 1.05 to 1.16 V | |
| 8 | Back to normal supply. Raise the current limit to the design value and connect the loads | VBUS: up to 0.22 A, 2 mV lost on the way to U201.1; +3V3: up to 0.2 A, 1 mV lost on the way to U701.3 | |
| 9 | After ten minutes at full load, temperature by camera or touch | board under U201 about 20 K above the room; board under U301 about 16 K above the room | |
| 10 | Connect the debugger, or the bootloader over USB | the chip answers | |

Then one function at a time. These are the paths the wiring tests proved, so a fault here is in assembly or firmware:

| Function | Path | Works |
|---|---|---|
| USB D+ to the chip | USB-C:D+ -> U301.47 (USB_DP) | |
| USB D- to the chip | USB-C:D- -> U301.46 (USB_DM) | |
| CAN high | CAN:H -> U701.7 (CANH) | |
| CAN low | CAN:L -> U701.6 (CANL) | |
| Transmit from a GPIO | SN65HVD233DR:D -> U301.16 (GPIO13) | |
| Receive into a GPIO | SN65HVD233DR:R -> U301.14 (GPIO11) | |
| Flash clock | W25Q16JVSSIQ:CLK -> U301.52 (QSPI_SCLK) | |
| Flash select | W25Q16JVSSIQ:~{CS} -> U301.56 (~{QSPI_SS}) | |
