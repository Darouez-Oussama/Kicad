"""Greenhouse controller: two soil probes, an air sensor on a cable, a 12 V pump and a fan, Wi-Fi. Runs from a 12 V adapter. Two layers.

The situation: "a small board for a greenhouse. It measures soil moisture on two capacitive probes, air temperature and humidity, switches a 12 V water pump and
a fan, reports over Wi-Fi, and runs from a 12 V adapter."

Assumed, because the request does not say: used between 0 and 50 C in a closed plastic box, dry inside. The pump must never run by itself: it is off in reset, while
the chip is programmed, and with an empty chip. If the program hangs, the watchdog of the processor has to restart it. The firmware must set it to do so: by default the
task watchdog of ESP-IDF only prints a message. Pump and fan go on and off, and do not change their speed. A probe cable with a short circuit takes the 3.3 V down with it: nothing breaks, the pump
stays off, and the board starts again when the cable is unplugged."""
from boardc import Board
from boardc.blocks import buck, diode_or, entry, esp32s3, led, load_switch, probe, qwiic, supply_sense, test_points, usb_c

b = Board("greenhouse", size=(84, 62), stackup="JLC2-1.6", title="Greenhouse controller", ambient=(0, 50), board_rise=18)

PUMP, FAN = 1.0, 0.3     # A, running. At the start 3 A and 0.6 A

v12 = entry(b, "+12V", v=(11.4, 12.6), amps=PUMP + FAN + 0.3, edge="W", slide=(8, 54), connector="PJ-102AH")
b.net("VBUS", kind="power", v=(4.4, 5.5), amps=0.8, drop=0.1)
vsys = diode_or(b, "VSYS", [v12, "VBUS"], amps=0.8)
v33 = buck(b, vsys, "+3V3", amps=0.7, key="AP63203WU-7")

mcu = esp32s3(b, v33, edge="N", slide=(24, 60))
usb_c(b, "USB_DP", "USB_DM", edge="E", slide=(8, 54), bulk="470n")
mcu.fix({"USB_D+": "USB_DP", "USB_D-": "USB_DM"})

load_switch(b, mcu, "PUMP", v12, PUMP, start=3.0, edge="S", slide=(8, 44))
load_switch(b, mcu, "FAN", v12, FAN, start=0.6, edge="S", slide=(40, 76))
supply_sense(b, mcu, v12, "V12_SENSE")
probe(b, mcu, v33, "SOIL 1", edge="E", slide=(8, 58))
probe(b, mcu, v33, "SOIL 2", edge="E", slide=(8, 58))
qwiic(b, mcu, v33, edge="W", slide=(8, 54), outside=True).value = "AIR"

b.group("Status LED", "MCU")
led(b, "LED_RUN", v33, "green", name="RUN")
mcu.io("LED_RUN")
test_points(b, "GND", v12, v33)
