"""Small helpers every block uses. A block is a function: it adds parts, wires them, sizes them, and says what it assumed."""
import re

from .. import catalogue
from ..model import DesignError, Near, eng

UNIT = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "M": 1e6, "": 1.0}
FP = {"R": "Resistor_SMD:R_{}Metric", "C": "Capacitor_SMD:C_{}Metric"}
METRIC = {"0402": "0402_1005", "0603": "0603_1608", "0805": "0805_2012", "1206": "1206_3216", "1210": "1210_3225", "2512": "2512_6332"}


def number(text):
    m = re.match(r"([\d.]+)([pnumkM]?)", str(text))
    return float(m[1]) * UNIT[m[2]]


def add(b, ref, key, pins, **kw):
    """A catalogue part."""
    c = catalogue.part(key)
    args = dict(footprint=c.get("footprint"), lcsc=c.get("lcsc", ""), mpn=c["mpn"], maker=c.get("maker", ""),
                assemble=c.get("assemble", "jlc"), face=c.get("face", ""), overhang=c.get("overhang", 0.0), datasheet=c.get("datasheet", ""), metal=tuple(c.get("metal", ())), spare=tuple(c.get("spare", ())))
    args.update(kw)
    value = args.pop("value", c["mpn"])
    p = b.part(ref, c["symbol"], value, pins=pins, **args)
    p.seen = c.get("seen", "memory")
    if p.ref[0] == "C":
        p.volts = float(c.get("volts", 0))                   # without it nobody asks whether it stands the voltage, or the right way round
    return p


def R(b, value, a, z, near=None, size="0603", tol=0.01, **kw):
    value = value if isinstance(value, str) else eng(value)
    code, _, seen = catalogue.chip("R", size, value)
    p = b.part("R", "Device:R", value, FP["R"].format(METRIC[size]), {"1": a, "2": z}, near=near or (), lcsc=code, tol=tol, **kw)
    p.seen = seen
    if not p.mpn:
        p.mpn = f"{value} 1% {size}"
    return p


def C(b, value, a, z="GND", near=None, size=None, **kw):
    value = value if isinstance(value, str) else eng(value)
    size = size or ("0603" if number(value) <= 2.3e-6 else "0805")
    code, volts, seen = catalogue.chip("C", size, value)
    top = b.nets[str(a)].v[1] if str(a) in b.nets else 3.3
    if volts and top * 1.25 > volts:
        bigger = {"0603": "0805", "0805": "1206"}.get(size)
        if bigger and catalogue.chip("C", bigger, value)[1] >= top * 1.25:
            return C(b, value, a, z, near, bigger, **kw)
        need = next((v for v in (50, 100, 250, 630, 1000, 2000) if v >= top * 1.25), None)          # a part of its own, whose order code `boardc stock` finds
        if not need or " " in value:
            raise DesignError(f"{value} {size} on {a}: rated {volts} V, needs {top * 1.25:.0f} V")
        return C(b, f"{value} {need}V", a, z, near, size, **kw)
    p = b.part("C", "Device:C", value, FP["C"].format(METRIC[size]), {"1": a, "2": z}, near=near or (), lcsc=code, **kw)
    p.seen, p.volts = seen, volts
    if not volts and " " in value:
        p.volts = number(value.split()[1])                   # what it was asked for, until somebody has found it
    p.mpn = p.mpn or f"{value.split()[0]} {p.volts:g}V {size}"
    return p


def at(ref, pin, mm=2.5, weight=8.0, mine="1", why=""):
    """'put my pin 1 within mm of ref.pin'"""
    return Near(mine, getattr(ref, "ref", ref), str(pin), mm, weight, why)


def decouple(b, part, pins, value="100n", mm=2.5, net=None):
    """One capacitor per supply pin, each tied to its own pin."""
    for pin in pins:
        num = b.pin(part, pin) if str(pin) not in part.pins else str(pin)
        C(b, value, net or part.pins[num], near=at(part, num, mm, 10.0, why="decoupling"))


def led(b, net, rail, colour="green", ma=2.0, name="", sink=False):
    """LED with a computed resistor. sink: lights when net is low."""
    c = catalogue.part(f"LED {colour} 0603")
    from .. import calc
    v = b.nets[str(rail)].v
    r = calc.nearest(calc.led_ohm(v[1], c["vf"], ma / 1000))
    r = min((number(k) for k in catalogue.table()["R0603"] if k != "seen"), key=lambda q: abs(q - r))
    amps = calc.led_ohm(1, 0, 1) * (v[1] - c["vf"]) / r
    b.calc(f"LED {name or net} current", amps * 1000, "mA", 0.3, 8, "(V - Vf) / R", "LED listing, 0603 rated 20 mA")
    mid = f"LED_{name or net}_K".replace("+", "")
    b.net(mid, weight=0.5)
    if sink:
        add(b, "D", f"LED {colour} 0603", {"A": rail, "K": mid}, value=name or colour)
        R(b, r, mid, net)
    else:
        add(b, "D", f"LED {colour} 0603", {"A": net, "K": mid}, value=name or colour)
        R(b, r, mid, "GND")


def test_points(b, *nets, sheet="Power"):
    """Pads for a multimeter or scope hook. The first power-up needs every rail and a ground, so plan them now."""
    b.group("Test points", sheet)
    for n in nets:
        p = b.part("TP", "Connector:TestPoint", str(n), "TestPoint:TestPoint_Pad_D1.5mm", {"1": n}, assemble="none", labels={"1": str(n)})
        p.seen = "jlc"
