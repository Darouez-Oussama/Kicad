"""Industrial I/O: four isolated 24 V inputs, two relays for loads of 24 V, an STM32, supplied with 12 V."""
from boardc import Board
from boardc.blocks import C, R, add, at, buck, entry, led, stm32, test_points

b = Board("field-io", size=(110, 80), stackup="JLC04161H-7628", title="Field I/O", ambient=(0, 50), board_rise=15)
vin = entry(b, "VIN", v=(10.8, 12.6), amps=0.5, edge="N", slide=(45, 70))
v33 = buck(b, vin, "+3V3", amps=0.3, key="AP63203WU-7")
mcu = stm32(b, "STM32G431CBT6", v33, hse_pins=("PF0", "PF1"), boot0="PB8", reset="PG10", boot=None)

b.group("Field inputs", "Inputs")
j = [b.part("J", "Connector:Screw_Terminal_01x03", f"INPUTS {n}", "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-3-5.08_1x03_P5.08mm_Horizontal", {"1": f"F{n}1", "2": f"F{n}2", "3": "GND_F"},
            labels={"1": f"{n}1", "2": f"{n}2", "3": "0V"}, edge="W", slide=(5, 75), face="S", assemble="hand", mpn="1715734") for n in "AB"]
for n in ("A1", "A2", "B1", "B2"):
    b.net(f"F{n}", kind="analog", v=(-30, 30)), b.net(f"L{n}", v=(-1, 2))
    u = add(b, "U", "LTV-357T-C", {"1": f"L{n}", "2": "GND_F", "4": f"IN_{n}", "3": "GND"}, value="LTV-357T")
    R(b, "4.7k", f"F{n}", f"L{n}", size="1206")
    R(b, "1k", f"L{n}", "GND_F")                                          # below 5 V the lamp stays dark: IEC 61131-2 type 1
    add(b, "D", "1N4148W", {"K": f"L{n}", "A": "GND_F"})
    R(b, "10k", v33, f"IN_{n}")
    mcu.io(f"IN_{n}")
b.island("Field", ["GND_F"], box=(0, 0, 32, 80), gap=2.0, why="24 V inputs of a machine with its own ground: against noise and ground loops, not for safety")

b.group("Relays", "Outputs")
pins = {f"I{i}": "GND" for i in range(3, 8)} | {"GND": "GND", "COM": vin, "I1": "RELAY1", "I2": "RELAY2", "O1": "COIL1", "O2": "COIL2"}
d = add(b, "U", "ULN2003ADR", pins, nc=("O3", "O4", "O5", "O6", "O7"))
for n in "12":
    b.net(f"COIL{n}", kind="switch", v=(0, 14), amps=0.02), b.net(f"OUT{n}_A", kind="switch", v=(0, 30), amps=3.0, dT=20), b.net(f"OUT{n}_B", kind="switch", v=(0, 30), amps=3.0, dT=20)
    k = add(b, "K", "G5NB-1A-E DC12", {"A1": vin, "A2": f"COIL{n}", "13": f"OUT{n}_A", "14": f"OUT{n}_B"}, draws={vin: 0.017})
    b.part("J", "Connector:Screw_Terminal_01x02", f"RELAY {n}", "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal", {"1": f"OUT{n}_A", "2": f"OUT{n}_B"},
           labels={"1": "A", "2": "B"}, edge="E", slide=(5, 75), face="S", assemble="hand", mpn="1715721")
    mcu.io(f"RELAY{n}", quiet=True)
b.island("Contacts", ["OUT1_A", "OUT2_A"], box=(84, 0, 110, 80), gap=3.0, why="24 V loads on contacts of their own, far below what the relay itself isolates. Not for mains")

b.group("Status LED", "MCU")
led(b, "LED_RUN", v33, "green", name="RUN")
mcu.io("LED_RUN")
test_points(b, "GND", vin, v33)
