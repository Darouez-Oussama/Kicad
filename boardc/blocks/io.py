"""Inputs from the outside world."""
from .. import calc, catalogue
from .base import C, R, add, at


def analog_in(b, mcu, names, vfull=10.0, vfault=30.0, edge="W", slide=(), bandwidth=1000.0, sheet="Inputs"):
    """Two voltage inputs on one 3-way terminal: divider, filter, and a clamp to survive a wrong wire."""
    b.group("Analog inputs " + " ".join(names), sheet)
    j = add(b, "J", "MKDS 1,5/3-5,08", {"1": f"{names[0]}_IN", "2": f"{names[1]}_IN", "3": "GND"}, edge=edge, slide=slide, labels={"1": names[0], "2": names[1], "3": "GND"},
            value="/".join(names))
    top, bottom, cap = 22e3, 10e3, 10e-9
    k = catalogue.part("BAT54S,215")
    rail = str(mcu.vdd)
    for i, n in enumerate(names):
        b.net(f"{n}_IN", kind="analog", v=(0, vfault), weight=0.8)
        b.net(n, kind="analog", weight=0.9)
        R(b, "22k", f"{n}_IN", n)
        R(b, "10k", n, "GND")
        C(b, "10n", n, near=at(mcu.part, "@" + n, 6, 4, why="filter at the converter pin"))
        add(b, "D", "BAT54S,215", {"1": "GND", "2": rail, "3": n}, near=at(mcu.part, "@" + n, 9, 3, mine="3", why="clamp before the converter pin"), value="BAT54S")
        b.measure(f"{vfull:g} V on {n}", n, (vfull * 0.305, vfull * 0.320), {f"{n}_IN": vfull})
    lo, hi = calc.corners(lambda t, z: vfull * bottom * z / (bottom * z + top * t), (0.99, 1.01), (0.99, 1.01))
    b.calc("ADC voltage at full scale", hi, "V", None, 3.3 * 0.98, f"{vfull:g} V x 10k / (10k + 22k), 1 % parts, worst corner", "V_REF = 3.3 V - 2 %")
    b.calc("ADC range used", lo / 3.3 * 100, "%", 80, None, "same divider, other corner", "at least 80 % of the converter", rule=True)
    v33 = b.nets[rail].v[1]
    b.calc("Voltage at the pin with a wrong wire", v33 + k["vf"], "V", None, 4.0, f"{rail}(max) + V_F of the clamp", "STM32G4 table 14: 4.0 V on TT pins", why=f"Without the clamp the divider would put {vfault * bottom / (top + bottom):.1f} V there")
    b.calc("Current that wrong wires push into the supply", len(names) * (vfault - v33) / (top * 0.99) * 1000, "mA", None, 5.0, f"{len(names)} x ({vfault:g} V - {v33:.2f} V) / 22k",
           "less than the board draws, so the supply cannot rise", why="These pins allow no current into themselves: table 15 says -5 / 0 mA")
    b.calc("Error from clamp leakage", k["leak"] * top * bottom / (top + bottom) / (v33 * 0.98) * 100, "%", None, 0.5, "2 uA x (22k || 10k) / V_REF", "BAT54S: 2 uA at 25 V", why="far less at 3.3 V and room temperature")
    b.calc("Filter corner", calc.rc_corner(top * bottom / (top + bottom), cap), "Hz", bandwidth, 20 * bandwidth, "1 / (2 pi (R1 || R2) C)", f"passes {bandwidth:g} Hz")
    b.calc("Error from sampling charge", 5e-12 / (cap + 5e-12) * 4096, "LSB", None, 2.1, "C_sample / (C + C_sample) x 4096", "about 5 pF sampling capacitor")
    mcu.adc(names)
    return j


def probe(b, mcu, vdd, name, full=3.0, amps=0.01, top=2.9, edge="E", slide=(), sheet="Sensors"):
    """A sensor with an analog output on a cable: supply, ground and one wire that comes back. full: its highest output. top: the highest voltage that the converter measures.
    With nothing plugged in it reads zero, which no such probe ever gives."""
    b.group(f"{name.title()} input", sheet)
    raw, sig = name.replace(" ", "") + "_OUT", name.replace(" ", "")
    b.net(raw, kind="analog", v=(0, b.nets[str(vdd)].v[1]), weight=0.8)
    b.net(sig, kind="analog", weight=0.9)
    j = add(b, "J", "B3B-XH-A", {"1": "GND", "2": vdd, "3": raw}, edge=edge, slide=slide, labels={"1": "GND", "2": "3V3", "3": "OUT"}, value=name, draws={str(vdd): amps})
    R(b, "47k", raw, sig)
    R(b, "220k", sig, "GND")
    C(b, "100n", sig, near=at(mcu.part, "@" + sig, 6, 4, why="filter at the converter pin"))
    add(b, "D", "BAT54S,215", {"1": "GND", "2": str(vdd), "3": sig}, near=at(mcu.part, "@" + sig, 9, 3, mine="3", why="clamp before the converter pin"), value="BAT54S")
    b.calc(f"{name}: voltage at the converter for the highest output", full * 220 * 1.01 / (220 * 1.01 + 47 * 0.99), "V", None, top, f"{full:g} V x 220k / (220k + 47k), 1 % parts, worst corner", "the range that the converter measures")
    b.calc(f"{name}: filter corner", calc.rc_corner(47e3 * 220e3 / 267e3, 100e-9), "Hz", 10, 1000, "1 / (2 pi (R1 || R2) C)", "soil changes in minutes, the pump disturbs in milliseconds")
    b.calc(f"{name}: error from clamp leakage", catalogue.part("BAT54S,215")["leak"] * 47e3 * 220e3 / 267e3 / full * 100, "%", None, 5, "2 uA x (47k || 220k) / full scale", "BAT54S: 2 uA at 25 V", why="far less at 3.3 V. Such a probe is calibrated on its board anyway")
    b.measure(f"{full:g} V from {name}", sig, (full * 0.80, full * 0.85), {raw: full})
    b.note("The probe sees 267k. Many cheap ones have no amplifier at their output, and a heavier load would take most of their signal.")
    mcu.adc([sig])
    return j


def imu(b, mcu, vdd, bus="I2C", sheet="Sensors"):
    """LSM6DS3TR-C: accelerometer and gyroscope on the I2C bus of the board, address 0x6A."""
    b.group("Motion sensor", sheet)
    u = add(b, "U", "LSM6DS3TR-C", {"VDD": vdd, "VDDIO": vdd, "GND": "GND", "CS": vdd, "SDO/SA0": "GND", "SDX": "GND", "SCX": "GND", "SCL": f"{bus}_SCL", "SDA": f"{bus}_SDA", "INT1": "IMU_INT"},
            nc={"INT2": "one interrupt is enough", "NC": "left open and soldered, as the datasheet asks"}, draws={vdd: 0.001}, gap=0.3)
    for n, what in ((1, "low for address 0x6A"), (2, "unused sensor hub"), (3, "unused sensor hub")):
        b.accept("erc", "pin_to_pin", f"[Symbol {u.ref} Pin {n} ", f"strapped to ground as the datasheet asks, {what}", optional=True)
    C(b, "100n", vdd, near=at(u, "VDD", 3, 8))
    C(b, "100n", vdd, near=at(u, "VDDIO", 3, 8))
    mcu.io("IMU_INT")
    b.note("I2C address 0x6A. Common Qwiic sensors use others: VL53L1X 0x29, BME280 0x76, OLED 0x3C.")
    return u
