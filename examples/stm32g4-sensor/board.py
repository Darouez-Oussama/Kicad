"""CAN sensor node: STM32G431, four 0-10 V inputs that survive 30 V, CAN bus, Qwiic, SWD. 9-14.5 V supply, two layers."""
from boardc import Board
from boardc.blocks import analog_in, buck, can, entry, led, qwiic, stm32, test_points

b = Board("stm32g4-sensor", size=(76, 60), stackup="JLC2-1.6", title="CAN sensor node", ambient=(-10, 50))

vin = entry(b, "VIN", v=(9.0, 14.5), amps=0.3, edge="S", slide=(8, 68), bulk="")
v33 = buck(b, vin, "+3V3", amps=0.35, key="AP63203WU-7")

mcu = stm32(b, "STM32G431CBT6", v33, hse_pins=("PF0", "PF1"), boot0="PB8", reset="PG10", boot=None)
analog_in(b, mcu, ["AIN1", "AIN2"], edge="W", slide=(8, 52))
analog_in(b, mcu, ["AIN3", "AIN4"], edge="W", slide=(8, 52))
can(b, mcu, v33, edge="E", slide=(8, 52))
qwiic(b, mcu, v33, edge="N", slide=(8, 68))

b.group("Status LEDs", "MCU")
led(b, "+3V3", "+3V3", "green", name="PWR")
led(b, "LED_RUN", "+3V3", "green", name="RUN")
mcu.io("LED_RUN")
test_points(b, "GND", vin, v33)
