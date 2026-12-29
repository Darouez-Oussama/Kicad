"""A 12 V motor controller: one brushed motor in both directions with a current limit, a potentiometer for the speed, an I2C sensor, programmed over SWD."""
from boardc import Board
from boardc.blocks import C, R, add, at, entry, led, test_points
from boardc.mcu import Mcu

b = Board("motor-one", size=(80, 60), stackup="JLC04161H-7628", title="Motor controller", ambient=(0, 40), board_rise=16)
MOTOR = 1.2                                                       # A, running

vm = entry(b, "VM", v=(10.5, 12.6), amps=2.2, edge="W", slide=(8, 42))

# 3.3 V: LMR33630A at 400 kHz, the maker's own row for 3.3 V (p. 19)
b.group("3.3 V converter", "Power")
b.rail("+3V3", (3.23, 3.37), 0.4)
b.net("SW", kind="switch", v=(-1, 25), amps=0.4, edge_ns=5, weight=2)
b.net("BOOT_SW", kind="switch", v=(0, 30), edge_ns=5)
b.net("VCC_LDO", kind="analog", v=(4.7, 5.3)), b.net("FB", kind="analog", weight=1.5)
u = add(b, "U", "LMR33630ADDAR", {"VIN": vm, "EN": vm, "GND": "GND", "SW": "SW", "BOOT": "BOOT_SW", "VCC": "VCC_LDO", "FB": "FB"}, nc=("PG",), draws={vm: 0.15}, gap=0.4)
u.watts = 0.25
l = add(b, "L", "FNR5040S6R8MT", {"1": "SW", "2": "+3V3"}, value="6.8u", near=at(u, "SW", 4, 8, why="short switch node"))
l.draws["SW"] = 0.4
b.nets["+3V3"].source, b.nets["SW"].source = (l.ref, "2"), (u.ref, "SW")
C(b, "10u", vm, near=at(u, "VIN", 3, 14, why="input loop"), size="1206")
C(b, "220n", vm, near=at(u, "VIN", 2.2, 14, why="input loop"))
C(b, "100n", "BOOT_SW", "SW", near=at(u, "BOOT", 3, 8))
C(b, "1u", "VCC_LDO", near=at(u, "VCC", 3, 10))
for _ in range(4):
    C(b, "22u", "+3V3", near=at(l, "2", 6, 5, why="output loop"))
R(b, "100k", "+3V3", "FB", near=at(u, "FB", 4, 6, mine="2"))
R(b, "43.2k", "FB", "GND", near=at(u, "FB", 4, 6))

# processor
b.group("STM32F103", "MCU")
rails = {"VDD": "+3V3", "VBAT": "+3V3", "VDDA": "+3V3", "VSS": "GND", "VSSA": "GND", "NRST": "NRST", "BOOT0": "BOOT0", "PA13": "SWDIO", "PA14": "SWCLK", "PB2": "BOOT1"}
m = add(b, "U", "STM32F103C8T6", rails, gap=1.0, draws={"+3V3": 0.05})
m.watts = 0.17
for pin in ("24", "36", "48", "1", "9"):
    C(b, "100n", "+3V3", near=at(m, pin, 2.6, 10, why="one per supply pin"))
C(b, "4.7u", "+3V3", near=at(m, "24", 6, 3))
C(b, "100n", "NRST", near=at(m, "NRST", 6, 3))
R(b, "10k", "BOOT0", "GND"), R(b, "10k", "BOOT1", "GND")
add(b, "J", "PZ254V-11-06P", {"1": "+3V3", "2": "SWCLK", "3": "GND", "4": "SWDIO", "5": "NRST", "6": "GND"}, labels={"1": "3V3", "2": "CLK", "3": "GND", "4": "DIO", "5": "RST", "6": "GND"}, value="SWD")
mcu = Mcu(b, m, avoid=("PC13", "PC14", "PC15"))
mcu.vdd = "+3V3"

# motor: DRV8871, current limit 64 kV / R (p. 9)
b.group("Motor driver", "Motor")
for n in ("MOTOR+", "MOTOR-"):
    b.net(n, kind="switch", v=(-0.7, 13.3), amps=MOTOR, dT=20)
d = add(b, "U", "DRV8871DDAR", {"VM": vm, "GND": "GND", "IN1": "MOTOR_FWD", "IN2": "MOTOR_REV", "ILIM": "ILIM", "OUT1": "MOTOR+", "OUT2": "MOTOR-"}, draws={vm: MOTOR}, gap=0.4)
d.watts = MOTOR ** 2 * 0.68
b.calc("DRV8871 junction", 40 + 16 + d.watts * 41.1, "C", None, 125, "T_ambient + board rise + I^2 x 0.68 ohm x 41.1 K/W", "TI DRV8871 p. 4 and 5")
C(b, "100n", vm, near=at(d, "VM", 2.5, 12, why="0.1 uF bypass, p. 3"))
C(b, "10u", vm, near=at(d, "VM", 5, 6), size="1206")
R(b, "24k", "ILIM", "GND", near=at(d, "ILIM", 4, 6))
b.calc("Motor current limit, lowest", 59 / 24.24, "A", 2.0, None, "V_ILIM(min) / R = 59 kV / 24.24k", "TI DRV8871 p. 5 and 9", why="has to be above the start current of the motor")
b.calc("Motor current limit, highest", 69 / 23.76, "A", None, 3.6, "V_ILIM(max) / R = 69 kV / 23.76k", "TI DRV8871 p. 4: peak output current")
for n in ("MOTOR+", "MOTOR-"):
    b.gives(n, 59 / 24.24, "the lowest current limit, 59 kV / 24.24k")
j = add(b, "J", "MKDS 1,5/2-5,08", {"1": "MOTOR+", "2": "MOTOR-"}, edge="E", slide=(8, 42), labels={"1": "M+", "2": "M-"}, value="MOTOR")
b.nets["MOTOR+"].source, b.nets["MOTOR-"].source = (d.ref, "OUT1"), (d.ref, "OUT2")
mcu.pwm("motor", ["MOTOR_FWD", "MOTOR_REV"])

# speed: a potentiometer on a cable
b.group("Speed input", "Inputs")
b.net("SPEED_IN", kind="analog"), b.net("SPEED", kind="analog")
add(b, "J", "B3B-XH-A", {"1": "GND", "2": "+3V3", "3": "SPEED_IN"}, edge="S", slide=(8, 70), labels={"1": "GND", "2": "3V3", "3": "IN"}, value="SPEED", draws={"+3V3": 0.001})
R(b, "1k", "SPEED_IN", "SPEED"), R(b, "100k", "SPEED", "GND")
C(b, "100n", "SPEED", near=at(m, "@SPEED", 6, 4))
mcu.adc(["SPEED"])

b.group("Status LED", "MCU")
led(b, "LED_RUN", "+3V3", "green", name="RUN")
mcu.io("LED_RUN")
b.chose("motor bridge", "DRV8871DDAR", {"L298N": "loses 2 V at 1 A and needs a heatsink", "DRV8833PWPR": "stands 10.8 V, the battery has 12.6", "TC118S": "stands 7.2 V only"})
test_points(b, "GND", vm, "+3V3")
mcu.finish()
