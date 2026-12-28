"""The greenhouse controller as somebody draws it who does not know the blocks: pump and fan are switched in the minus wire, by hand. It works, and tests/test_mistakes.py breaks it."""
from boardc import Board
from boardc.blocks import R, add, at, buck, diode_or, entry, esp32s3, led, probe, qwiic, supply_sense, test_points, usb_c

b = Board("pump", size=(84, 62), stackup="JLC2-1.6", title="Greenhouse controller", ambient=(0, 50), board_rise=18)

PUMP, FAN = 1.0, 0.3     # A, running. At the start 3 A and 0.6 A

v12 = entry(b, "+12V", v=(11.4, 12.6), amps=PUMP + FAN + 0.3, edge="W", slide=(8, 54), connector="PJ-102AH")
b.net("VBUS", kind="power", v=(4.4, 5.5), amps=0.8, drop=0.1)
vsys = diode_or(b, "VSYS", [v12, "VBUS"], amps=0.8)
v33 = buck(b, vsys, "+3V3", amps=0.7, key="AP63203WU-7")

mcu = esp32s3(b, v33, edge="N", slide=(24, 60))
usb_c(b, "USB_DP", "USB_DM", edge="E", slide=(8, 54), bulk="470n")
mcu.fix({"USB_D+": "USB_DP", "USB_D-": "USB_DM"})



def low_side(name, amps, start, slide, share=1):
    b.group(f"{name.title()} switch", "Loads")
    out, drive, gate = f"{name}_SW", f"{name}_ON", f"{name}_GATE"
    b.net(out, kind="switch", v=(0, 25.2), amps=start, dT=40)
    j = add(b, "J", "MKDS 1,5/2-5,08", {"1": v12, "2": out}, edge="S", slide=slide, labels={"1": "+", "2": "-"}, value=name, draws={v12: amps})
    b.nets[out].source = (j.ref, "2")
    for _ in range(share):
        q = add(b, "Q", "ZXMS6005DGTA", {"D": out, "G": gate, "S": "GND"}, near=at(j, "2", 8, 4))
    add(b, "D", "SS36", {"K": v12, "A": out}, near=at(j, "1", 8, 4))
    R(b, "100", drive, gate, near=at(q, "G", 4, 4, mine="2"))
    R(b, "10k", gate, "GND", near=at(q, "G", 4, 4))
    mcu.io(drive, quiet=True)


low_side("PUMP", PUMP, 3.0, (8, 44), share=3)
low_side("FAN", FAN, 0.6, (40, 76))
b.stands(v12, "the adapter of this test switches itself off when it is shorted")
supply_sense(b, mcu, v12, "V12_SENSE")
probe(b, mcu, v33, "SOIL 1", edge="E", slide=(8, 58))
probe(b, mcu, v33, "SOIL 2", edge="E", slide=(8, 58))
qwiic(b, mcu, v33, edge="W", slide=(8, 54), outside=True).value = "AIR"

b.group("Status LED", "MCU")
led(b, "LED_RUN", v33, "green", name="RUN")
mcu.io("LED_RUN")
test_points(b, "GND", v12, v33)
