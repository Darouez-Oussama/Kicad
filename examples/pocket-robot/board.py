"""Pocket robot controller: two small gear motors with encoders, on one Li-ion cell that charges over USB-C, with Wi-Fi.

The situation: "a small card for a two-wheel robot. It runs from one Li-ion cell and charges over USB-C, also while it is switched off. It drives two small gear
motors with quadrature encoders, knows how it turns and tilts, has Wi-Fi, and takes a distance sensor on a Qwiic cable."

Assumed, because the request does not say: gear motors of the N20 size for 3 to 6 V with less than 0.35 A at stall, encoders for 3.3 V, one cell of 500 mAh or
more with its own protection circuit and a JST-PH plug, use indoors between 0 and 40 C, at most 100 mA for whatever hangs on the Qwiic cable."""
from boardc import Board
from boardc.blocks import R, buckboost, cell, cell_sense, charger, drv8833, esp32s3, imu, led, qwiic, switch, test_points, usb_c

b = Board("pocket-robot", size=(64, 50), stackup="JLC04161H-7628", title="Pocket robot controller", ambient=(0, 40), holes="M2.5")

AMPS = 1.75                             # both motors at their limit, and a Wi-Fi burst, from a cell at 3.2 V

vbat = cell(b, amps=AMPS, edge="W", slide=(28, 40))
usb_c(b, "USB_DP", "USB_DM", edge="W", slide=(10, 22))
charger(b, "VBUS", vbat, "VSYS", amps=AMPS, charge=0.4)
switch(b, "VSYS", "PWR_ON", edge="N", slide=(9, 16))
v33 = buckboost(b, "VSYS", "+3V3", amps=0.65, enable="PWR_ON")

mcu = esp32s3(b, v33, edge="N", slide=(37, 41))
mcu.fix({"USB_D-": "USB_DM", "USB_D+": "USB_DP"})
R(b, "10k", v33, "USB_OK_N")
mcu.io("USB_OK_N")
cell_sense(b, mcu, "PWR_ON")

drv8833(b, mcu, "VSYS", v33, edge="S", slides=((10, 22), (41, 52)))
qwiic(b, mcu, v33, edge="E", slide=(28, 38))
imu(b, mcu, v33)

b.limit("no BATT, VBUS 4.4 V, running", "On USB without a cell the board gets 0.475 A. A Wi-Fi burst with everything else running needs 0.7 A, so it may restart. Programming works.")
b.limit("no BATT, VBUS 5.5 V, running", "On USB without a cell the board gets 0.475 A. A Wi-Fi burst with everything else running needs 0.7 A, so it may restart. Programming works.")

b.group("Status LED", "MCU")
led(b, "LED_RUN", v33, "green", name="RUN")
mcu.io("LED_RUN")
test_points(b, "GND", vbat, "VSYS", v33)

# Power comes in on the left and flows to the right, the motors take the bottom edge with their driver between them, the antenna looks out at the top, away from
# everything that switches, and the motion sensor sits on the quiet side.
b.floor({
    "USB-C": (0, 8, 16, 24), "Charger": (9, 10, 26, 27), "Battery connector": (0, 26, 17, 43), "Power switch": (4, 0, 24, 12),
    "3.3 V buck-boost": (17, 25, 32, 37), "ESP32": (25, 0, 58, 29), "Battery measurement": (26, 4, 52, 32),
    "DRV8833": (25, 34, 42, 48), "Left motor": (6, 32, 30, 50), "Right motor": (36, 32, 60, 50),
    "I2C connector": (48, 24, 64, 42), "Motion sensor": (42, 26, 56, 38), "Status LED": (50, 2, 63, 26)})
