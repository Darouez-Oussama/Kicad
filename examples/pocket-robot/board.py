"""Pocket robot controller: two small gear motors with encoders, on one Li-ion cell that charges over USB-C, with Wi-Fi.

The situation: "a small card for a two-wheel robot. It runs from one Li-ion cell and charges over USB-C, also while it is switched off. It drives two small gear
motors with quadrature encoders, knows how it turns and tilts, has Wi-Fi, and takes a distance sensor on a Qwiic cable."

Assumed, because the request does not say: gear motors of the N20 size for 3 to 6 V that start with 0.28 A, encoders for 3.3 V, one cell of 1000 to 2400 mAh
with its own protection circuit and a JST-PH plug, use indoors between 0 and 40 C without a closed case, at most 100 mA for whatever hangs on the Qwiic cable."""
from boardc import Board
from boardc.blocks import buckboost, cell, cell_sense, charger, drv8833, esp32s3, imu, led, qwiic, switch, test_points, usb_c

b = Board("pocket-robot", size=(76, 54), stackup="JLC04161H-7628", title="Pocket robot controller", ambient=(0, 40), holes="M2.5", board_rise=30)

AMPS = 1.75                             # both motors at their limit, and a Wi-Fi burst, from a cell at 3.2 V

vbat = cell(b, amps=AMPS, edge="W", slide=(33, 43))
usb_c(b, "USB_DP", "USB_DM", edge="W", slide=(12, 22), bulk="470n")
charger(b, "VBUS", vbat, "VSYS", "+3V3", amps=AMPS, charge=0.4)
switch(b, "VSYS", "PWR_ON", edge="E", slide=(10, 22))
v33 = buckboost(b, "VSYS", "+3V3", amps=0.65, enable="PWR_ON")

mcu = esp32s3(b, v33, edge="N", slide=(37, 39))
mcu.fix({"USB_D-": "USB_DM", "USB_D+": "USB_DP"})
mcu.io("USB_OK_N")
cell_sense(b, mcu, "PWR_ON")

drv8833(b, mcu, "VSYS", v33, edge="S", slides=(((11, 15), (22, 28)), ((46, 52), (59, 65))))
qwiic(b, mcu, v33, edge="E", slide=(30, 42))
imu(b, mcu, v33)

b.limit("no BATT, VBUS 4.4 V, running", "On USB without a cell the board gets 0.475 A. A Wi-Fi burst with everything else running needs 0.7 A, so it may restart. Programming works.")
b.limit("no BATT, VBUS 5.5 V, running", "On USB without a cell the board gets 0.475 A. A Wi-Fi burst with everything else running needs 0.7 A, so it may restart. Programming works.")

# The charger is hottest on USB and the battery MOSFET on the cell, so the board has more than one worst case. All with Wi-Fi sending without a break.
SENSE = "RL1206FR-070R56L"
STEADY = {"TPS63001DRCR": 0.36 * 3.3 * (1 / 0.88 - 1)}         # 0.24 A for the radio on average and 0.12 A for the rest. The 0.65 A are bursts
b.heat("driving on the cell, both motors at their limit", STEADY | {"BQ24074RGTR": 0.1 * AMPS ** 2})
b.heat("on the USB cable with an almost empty cell, wheels turning freely", STEADY | {"AO3401A": 0.01, "DRV8833PWPR": 0.05, SENSE: 0.01})
b.heat("on the USB cable with an almost empty cell, both motors blocked", STEADY | {"AO3401A": 0.19, "BQ24074RGTR": 1.2 + 0.16},
       ends="Nobody holds both wheels of a robot on a cable for minutes. If someone does, the charger leaves the board to the cell at 155 C (TI SLUS810K p. 24)")

b.group("Status LED", "MCU")
led(b, "LED_RUN", v33, "green", name="RUN")
mcu.io("LED_RUN")
test_points(b, "GND", vbat, "VSYS", v33)

# Power comes in on the left and flows to the right, the motors take the bottom edge with their driver between them, the antenna looks out at the top, away from
# everything that switches, and the motion sensor sits on the quiet side. The charger burns the most, so it stays away from the corner, where only half of the board
# around it would carry the heat off.
b.floor({
    "USB-C": (0, 8, 14, 26), "Charger": (13, 18, 31, 37), "Battery connector": (0, 28, 18, 47), "3.3 V buck-boost": (28, 26, 45, 39),
    "ESP32": (22, 0, 64, 31), "Battery measurement": (24, 8, 56, 34), "Power switch": (58, 6, 76, 27),
    "DRV8833": (26, 35, 50, 52), "Left motor": (6, 34, 36, 54), "Right motor": (40, 34, 72, 54),
    "I2C connector": (58, 26, 76, 46), "Motion sensor": (50, 27, 66, 40), "Status LED": (53, 8, 70, 30)})
