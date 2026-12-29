"""Three-phase motor driver for a 6S battery: STM32G431, DRV8300, six CSD19532Q5B, one shunt with a trip that needs no firmware, CAN."""
from boardc import Board
from boardc.blocks import C, R, add, at, can, entry, led, stm32, test_points, wide

b = Board("foc-one", size=(90, 70), stackup="JLC4-1.6-2oz", title="Three-phase driver", ambient=(0, 40), board_rise=30)
vm = entry(b, "VM", v=(19.2, 25.2), amps=5.0, edge="W", slide=(8, 62))
v12 = wide(b, vm, "+12V", 12.0, amps=0.1)
v33 = wide(b, vm, "+3V3", 3.3, amps=0.3)
mcu = stm32(b, "STM32G431CBT6", v33, hse_pins=("PF0", "PF1"), boot0="PB8", reset="PG10", boot=None)
can(b, mcu, v33, edge="S", slide=(8, 82))

PHASE = 4.0
b.group("Gate driver", "Motor")
pins = {"GVDD": v12, "GND": "GND", "EP": "GND"}
for x in "ABC":
    pins |= {f"INH{x}": f"INH_{x}", f"INL{x}": f"INL_{x}", f"GH{x}": f"GH_{x}", f"GL{x}": f"GL_{x}", f"SH{x}": f"PH_{x}", f"BST{x}": f"BST_{x}"}
u = add(b, "U", "DRV8300DRGER", pins, nc={"MODE": "open: inputs not inverted", "DT": "open: 215 ns of dead time", "NC": "no connection inside"}, draws={v12: 0.05}, gap=0.5)
C(b, "10u", v12, near=at(u, "GVDD", 3, 12))
for x in "ABC":
    b.net(f"BST_{x}", kind="switch", v=(0, 65), edge_ns=20), b.net(f"PH_{x}", kind="switch", v=(-2, 50), amps=PHASE, dT=20, edge_ns=20)
    C(b, "1u", f"BST_{x}", f"PH_{x}", near=at(u, f"BST{x}", 4, 8), size="0805")
b.net("SHUNT", kind="power", v=(0, 0.2), amps=PHASE, drop=0.02)
for x in "ABC":
    b.group(f"Phase {x}", "Motor")
    b.net(f"GH_{x}", weight=1.5), b.net(f"GL_{x}", weight=1.5), b.net(f"GHR_{x}", v=(0, 62)), b.net(f"GLR_{x}", v=(0, 12))
    h = add(b, "Q", "CSD19532Q5B", {"D": vm, "S": f"PH_{x}", "G": f"GHR_{x}"}, draws={vm: PHASE / 3})
    l = add(b, "Q", "CSD19532Q5B", {"D": f"PH_{x}", "S": "SHUNT", "G": f"GLR_{x}"}, near=at(h, "1", 9, 5, mine="5"))
    h.watts = l.watts = 0.15
    R(b, "10", f"GH_{x}", f"GHR_{x}", near=at(h, "G", 5, 5, mine="2")), R(b, "10", f"GL_{x}", f"GLR_{x}", near=at(l, "G", 5, 5, mine="2"))
    R(b, "10k", f"GHR_{x}", f"PH_{x}"), R(b, "10k", f"GLR_{x}", "SHUNT")
    C(b, "4.7u", vm, near=at(h, "5", 5, 6, why="commutation loop"), size="1206")
    b.nets[f"PH_{x}"].source = (h.ref, "S")
b.group("Current trip", "Motor")
s = b.part("R", "Device:R_Shunt", "10m 1% 2W", "Resistor_SMD:R_Shunt_Vishay_WSK2512_6332Metric_T1.19mm", {"1": "SHUNT", "2": "SHUNT_K", "3": "GND_K", "4": "GND"}) if False else R(b, "0.01", "SHUNT", "GND", size="2512")
b.nets["SHUNT"].source = (s.ref, "1")
R(b, "100", "SHUNT", "TRIP", near=at(mcu.part, "@TRIP", 6, 5, mine="2")), C(b, "1n", "TRIP", near=at(mcu.part, "@TRIP", 5, 5))
b.net("TRIP", kind="analog")
b.guard("SHUNT", 0.2, 3e-6)
b.note("TRIP goes to a comparator of the STM32G4 whose output is the break input of the timer: 20 A switch all six transistors off within 3 us, without firmware. Set it up before the first pulse.")
j = b.part("J", "Connector:Screw_Terminal_01x03", "MOTOR", "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-3-5.08_1x03_P5.08mm_Horizontal", {"1": "PH_A", "2": "PH_B", "3": "PH_C"},
           labels={"1": "A", "2": "B", "3": "C"}, edge="E", slide=(8, 62), face="S", assemble="hand", mpn="1715734")
mcu.fix({"PA8": "INH_A", "PA9": "INH_B", "PA10": "INH_C", "PA7": "INL_A", "PB0": "INL_B", "PB1": "INL_C", "PA1": "TRIP"})
b.chose("gate driver", "DRV8300DRGER", {"IR2101STRPBF": "one leg each, wants 3 V at its inputs and has no interlock", "DRV8301DCAR": "three times the price, and its converter is not needed"})

b.group("Status LED", "MCU")
led(b, "LED_RUN", v33, "green", name="RUN")
mcu.io("LED_RUN")
test_points(b, "GND", vm, v12, v33)
