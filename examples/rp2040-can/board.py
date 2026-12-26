"""USB to CAN adapter: RP2040 with a PIO CAN controller (can2040) and a 3.3 V transceiver. Powered from USB."""
from boardc import Board
from boardc.blocks import can, ldo, led, rp2040, test_points, usb_c

b = Board("rp2040-can", size=(62, 40), stackup="JLC04161H-7628", title="RP2040 USB-CAN adapter", ambient=(0, 45), holes="M2.5")

b.net("VBUS", kind="power", v=(4.4, 5.5), amps=0.3, drop=0.1)
v33 = ldo(b, "VBUS", "+3V3", amps=0.22)

mcu = rp2040(b, v33)
usb_c(b, "USB_DP", "USB_DM", edge="W", slide=(8, 32), series=27)
mcu.fix({"USB_DP": "USB_DP", "USB_DM": "USB_DM"})
can(b, mcu, v33, edge="E", slide=(8, 32))

b.group("Status LEDs", "MCU")
led(b, "+3V3", "+3V3", "green", name="PWR")
led(b, "LED_BUS", "+3V3", "green", name="BUS")
mcu.io("LED_BUS")
test_points(b, "GND", v33, "+1V1")
