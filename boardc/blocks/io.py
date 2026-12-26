"""Inputs from the outside world."""
from .. import calc
from .base import C, R, add, at


def analog_in(b, mcu, names, vfull=10.0, vfault=30.0, edge="W", slide=(), bandwidth=1000.0, sheet="Inputs"):
    """Two voltage inputs on one 3-way terminal: divider, filter, and enough resistance to survive a wrong wire."""
    b.group("Analog inputs " + " ".join(names), sheet)
    j = add(b, "J", "MKDS 1,5/3-5,08", {"1": f"{names[0]}_IN", "2": f"{names[1]}_IN", "3": "GND"}, edge=edge, slide=slide, labels={"1": names[0], "2": names[1], "3": "GND"},
            value="/".join(names))
    top, bottom, cap = 22e3, 10e3, 10e-9
    for i, n in enumerate(names):
        b.net(f"{n}_IN", kind="analog", v=(0, vfault), weight=0.8)
        b.net(n, kind="analog", weight=0.9)
        R(b, "22k", f"{n}_IN", n)
        R(b, "10k", n, "GND")
        C(b, "10n", n, near=at(mcu.part, "@" + n, 6, 4, why="filter at the converter pin"))
    k = lambda t, z: vfull * bottom * z / (bottom * z + top * t)
    lo, hi = calc.corners(k, (0.99, 1.01), (0.99, 1.01))
    b.calc("ADC voltage at full scale", hi, "V", None, 3.3 * 0.98, f"{vfull:g} V x 10k / (10k + 22k), 1 % parts, worst corner", "V_REF = 3.3 V - 2 %")
    b.calc("ADC range used", lo / 3.3 * 100, "%", 80, None, "same divider, other corner", "at least 80 % of the converter")
    b.calc("Current into the pin with a wrong wire", (vfault - 3.6) / (top * 0.99) * 1000, "mA", None, 5.0, f"({vfault:g} V - 3.6 V) / 22k", "STM32: 5 mA injected current per pin", why="so no clamp diode is needed")
    b.calc("Filter corner", calc.rc_corner(top * bottom / (top + bottom), cap), "Hz", bandwidth, 20 * bandwidth, "1 / (2 pi (R1 || R2) C)", f"passes {bandwidth:g} Hz")
    b.calc("Error from sampling charge", 5e-12 / (cap + 5e-12) * 4096, "LSB", None, 2.1, "C_sample / (C + C_sample) x 4096", "about 5 pF sampling capacitor")
    mcu.adc(names)
    return j
