"""Wi-Fi to RS-485 gateway: ESP32-S3 module, one half-duplex RS-485 port, a Qwiic connector, programmed over USB-C.
Runs from 9-14.5 V or from USB alone. Two layers."""
from boardc import Board
from boardc.blocks import buck, diode_or, entry, esp32s3, led, qwiic, rs485, test_points, usb_c

b = Board("esp32s3-rs485", size=(78, 58), stackup="JLC2-1.6", title="ESP32-S3 RS-485 gateway", ambient=(0, 50), board_rise=18)

vin = entry(b, "VIN", v=(9.0, 14.5), amps=0.5, edge="W", slide=(8, 50), bulk="")
b.net("VBUS", kind="power", v=(4.4, 5.5), amps=0.9, drop=0.1)
vsys = diode_or(b, "VSYS", [vin, "VBUS"], amps=0.8)
v33 = buck(b, vsys, "+3V3", amps=0.7, key="AP63203WU-7")

mcu = esp32s3(b, v33, edge="N", slide=(24, 60))
usb_c(b, "USB_DP", "USB_DM", edge="E", slide=(8, 50), bulk="470n")        # the buck has 10 uF behind its diode, and a port charges 10 at most
mcu.fix({"USB_D+": "USB_DP", "USB_D-": "USB_DM"})
rs485(b, mcu, v33, edge="S", slide=(8, 70))
qwiic(b, mcu, v33, edge="E", slide=(8, 52))
b.note("From USB alone leave 100 mA for parts on this connector: the port gives 0.5 A, and the module takes 0.36 A at 3.3 V while it transmits.")

b.group("Status LEDs", "MCU")
led(b, "+3V3", "+3V3", "green", name="PWR")
led(b, "LED_NET", "+3V3", "green", name="NET")
mcu.io("LED_NET")
test_points(b, "GND", vin, v33)
