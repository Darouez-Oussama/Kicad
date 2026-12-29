"""Things that the board switches on and off: pumps, fans, valves, lamps."""
from .. import bench, catalogue
from .base import C, R, add, at, number

LIMITS = ("330", "665", "1k", "2k", "4.7k")                  # resistors that set the current limit, smallest first


def load_switch(b, mcu, name, rail, amps, start=None, edge="S", slide=(), connector="MKDS 1,5/2-5,08", sheet="Loads"):
    """Switch in the plus wire of a load with a coil. amps while it runs, start: amps in the first moment, and for as long as a motor is blocked.

    The switch limits the current, so wires that touch, or a plus wire on ground, neither hurt it nor pull the supply down. A plain MOSFET is destroyed by that before any fuse
    melts, usually stays on for good, and a pump then runs for ever. It also tells the current: NAME_AMPS is about zero when nothing is connected, low when a pump runs dry, and
    high when it is blocked. The pin that switches it is called NAME_ON. It is off until firmware runs."""
    key = "TPS27S100BPWPR"
    k, d, big, vdd = bench.cards()[key], catalogue.part("SS36"), b.nets[str(rail)], b.nets[str(mcu.vdd)]
    start = start or amps
    limit = lambda ohm: k["reference"] * k["ratio"][0] / number(ohm)
    ohm = next(x for x in reversed(LIMITS) if limit(x) * (1 - bench.spread(k, limit(x))) >= start)
    top = limit(ohm)
    b.group(f"{name.title()} switch", sheet)
    out, drive, en, lim, mon, sig = (f"{name}_{x}" for x in ("SW", "ON", "EN", "LIM", "MON", "AMPS"))
    b.net(out, kind="switch", v=(-d["vf"], big.v[1]), amps=start, dT=40)
    j = add(b, "J", connector, {"1": out, "2": "GND"}, edge=edge, slide=slide, labels={"1": "+", "2": "-"}, value=name, draws={out: amps})
    u = add(b, "U", key, {"IN": rail, "OUT": out, "EN": en, "DIAG_EN": en, "ILIM": lim, "IMON": mon, "GND": "GND"}, nc=("1", "4", "11"), value="TPS27S100B", draws={str(rail): amps}, near=at(j, "1", 9, 5, mine="5"))
    b.nets[out].source = (u.ref, "5")
    C(b, "100n", rail, near=at(u, "8", 3, 5), size="0603")
    C(b, "100n", out, near=at(j, "1", 5, 4, why="takes sparks at the terminal"))
    add(b, "D", "SS36", {"K": out, "A": "GND"}, near=at(j, "1", 8, 4, why="short way for the current of the coil"))
    R(b, "4.7k", drive, en, near=at(u, "3", 5, 3, mine="2"))
    R(b, "47k", en, "GND")
    R(b, ohm, lim, "GND", near=at(u, "13", 4, 4))
    monitor = "330" if top > 2 else "1k"
    R(b, monitor, mon, "GND", near=at(u, "14", 5, 3))
    b.net(mon, kind="analog", v=(0, 4.9), weight=0.8)
    b.net(sig, kind="analog", weight=0.9)
    R(b, "10k", mon, sig)
    C(b, "100n", sig, near=at(mcu.part, "@" + sig, 6, 4, why="filter at the converter pin"))
    add(b, "D", "BAT54S,215", {"1": "GND", "2": str(mcu.vdd), "3": sig}, near=at(mcu.part, "@" + sig, 9, 3, mine="3", why="clamp before the converter pin"), value="BAT54S")
    mcu.io(drive, quiet=True)
    mcu.adc([sig])
    low, high = top * (1 - bench.spread(k, top)), top * (1 + bench.spread(k, top))
    b.gives(out, low, f"the lowest current limit, 1.233 V x 2000 / {ohm} less {bench.spread(k, top) * 100:g} %")
    air, theta = b.ambient[1] + b.board_rise, 41.0
    u.watts = amps ** 2 * k["rds"]
    heat = start ** 2 * theta                                # R_DS(on) is 0.1 ohm at 25 C and 0.166 at 150, so the end of the climb has to be solved for
    b.calc(f"{name}: current limit, lowest", low, "A", start, None, f"1.233 V x 2000 / {ohm} x {1 - bench.spread(k, top):g}", "TI TPS27S100 p. 7 and 17")
    b.calc(f"{name}: current limit, highest", high, "A", None, (big.amps or 0) + high, f"1.233 V x 2000 / {ohm} x {1 + bench.spread(k, top):g}", "the bench compares it with what the source delivers")
    b.calc(f"{name}: junction of the switch while the motor is blocked", (air + heat * (0.1 - 25 * 0.066 / 125)) / (1 - heat * 0.066 / 125), "C", None, 125, f"T_ambient + rise + ({start:g} A)^2 x R_DS(on)(T) x 41 K/W",
           "TPS27S100 p. 4 and 6", why="nobody may be there to notice it. When it gets too hot, it switches off by itself")
    b.calc(f"{name}: voltage at EN", vdd.v[0] * 47 / 51.7, "V", k["on"], None, "VDD x 47k / (47k + 4.7k)", "TPS27S100 p. 6: V_IH 2 V")
    b.calc(f"{name}: current into the clamp while the switch reports a fault", (4.9 - vdd.v[1] - 0.2) / 10e3 * 1000, "mA", None, 1, "(4.9 V - VDD - 0.2 V) / 10k", "TPS27S100 p. 7: IMON goes to 4.9 V")
    b.note(f"{drive} high switches it on. It is off in reset, in the bootloader and with an empty chip. {sig}: {number(monitor) / 500:.2g} V for each ampere, and 3.3 V when the switch reports a fault.")
    b.note("On and off only. Fast switching (PWM) needs larger capacitors at the supply, and nobody has calculated it.")
    return j


def supply_sense(b, mcu, rail, name="", sheet="Loads"):
    """Lets the firmware see whether this supply is there, before it says that a pump is running."""
    sig, v = name or f"{str(rail).strip('+')}_SENSE", b.nets[str(rail)]
    b.group(f"{rail} measurement", sheet)
    b.net(sig, kind="analog", weight=0.8)
    R(b, "100k", rail, sig)
    R(b, "10k", sig, "GND")
    C(b, "100n", sig, near=at(mcu.part, "@" + sig, 6, 4, why="filter at the converter pin"))
    add(b, "D", "BAT54S,215", {"1": "GND", "2": str(mcu.vdd), "3": sig}, near=at(mcu.part, "@" + sig, 9, 3, mine="3", why="while the processor has no supply"), value="BAT54S")
    top = (v.work or v.v)[1]
    b.measure(f"{top:g} V on {rail}", sig, (top / 11 * 0.96, top / 11 * 1.04), {str(rail): top})
    b.calc(f"{sig} at the highest surge", v.v[1] * 10 * 1.01 / (10 * 1.01 + 100 * 0.99), "V", None, 2.9, f"{v.v[1]:g} V x 10k / 110k, 1 % parts", "below the top of the converter and below its supply")
    mcu.adc([sig])
    return sig
