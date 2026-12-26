"""One sentence: what this board does, in the words it was asked in."""
from boardc import Board
from boardc.blocks import buck, entry, led, stm32, test_points

b = Board("my-board", size=(70, 50), stackup="JLC04161H-7628", title="My board", ambient=(0, 40))

# Power: the real range of the source, and the worst continuous current
vin = entry(b, "VIN", v=(9.0, 12.6), amps=0.5, edge="W")
v33 = buck(b, vin, "+3V3", amps=0.3, key="AP63203WU-7")

# Controller: say what a signal must do, not which pin does it
mcu = stm32(b, "STM32G431CBT6", v33, hse_pins=("PF0", "PF1"), boot0="PB8", reset="PG10", boot=None)

b.group("Status LED", "MCU")
led(b, "LED_RUN", v33, "green", name="RUN")
mcu.io("LED_RUN")

test_points(b, "GND", vin, v33)
