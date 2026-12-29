"""Power entry, bucks and LDOs. Each block picks its own parts from the numbers and refuses when they do not close."""

from .. import bench, calc, catalogue
from ..model import DesignError
from .base import C, R, add, at, number


def entry(b, out, v, amps, edge="W", slide=(), connector="MKDS 1,5/2-5,08", bulk="RVT1V101M0607", fuse=True, cutoff=True):
    """Screw terminal, fuse, reverse-polarity MOSFET, TVS and bulk capacitance. v = (min, max) of the source.
    cutoff: a second MOSFET stays off as soon as the source gives too much. 19 and 24 V come with the same plug and the same wires, and would burn the surge clamp without melting a fuse."""
    b.group(f"Power entry {v[0]:g}-{v[1]:g} V", "Power")
    raw, fused, gate = f"{out}_IN", f"{out}_F", f"{out}_GATE"
    zener = next((z for z in CUTS if _cut(z)[0] >= v[1] * 1.05), None) if cutoff else None
    stand = v[1] if zener or not cutoff else max(v[1], 25.2)          # above 14.5 V nothing is cut off: the whole board is made for the highest source with such wires
    for tvs in ("SMBJ15A", "SMBJ17A", "SMBJ30A", "SMBJ33A"):
        t = catalogue.part(tvs)
        if t["standoff"] >= stand and (not zener or bench.cards()[tvs]["vbr"] > _cut(zener)[1]):
            break
    else:
        raise DesignError(f"no TVS in the catalogue stands off {stand:g} V. For more, draw your own input: tests/boards has examples")
    top = t["clamp"]
    b.net(raw, kind="power", v=(v[0], top), amps=amps)
    b.net(fused, kind="power", v=(v[0], top), amps=amps)
    b.rail(out, (v[0], top), amps, drop=0.02 * v[0])
    b.nets[out].work = b.nets[raw].work = b.nets[fused].work = v
    j = add(b, "J", connector, {"1": raw, "2": "GND", **catalogue.part(connector).get("more", {})}, edge=edge, slide=slide, labels={"1": "+", "2": "-"}, value=f"{out} {v[0]:g}-{v[1]:g}V")
    b.calc(f"{connector} contact current", amps, "A", None, catalogue.part(connector)["amps"] * 0.7, "worst trunk current", "connector rating, 70 % used")
    if fuse:
        stock = {float(k): v for k, v in catalogue.table()["fuses"].items()}
        melts, inrush = bench.cards()["fuse451"]["i2t"], 120e-6 * v[1] ** 2 / (2 * 0.25) if bulk else 0.0
        rating = next((f for f in sorted(stock) if f * 0.75 >= amps and inrush <= 0.22 * melts.get(f"{f:g}", 0)), None)
        if not rating:
            raise DesignError(f"{amps} A needs a bigger fuse than the block knows")
        f = b.part("F", "Device:Fuse", f"{rating:g}A fast 2410", "Fuse:Fuse_Littelfuse-NANO2-451_453",
                   {"1": raw, "2": fused}, near=at(j, "1", 9, 2), mpn=f"0451{rating:03.0f}.MRL", maker="Littelfuse", lcsc=stock[rating])
        f.seen = "jlc"
        b.calc("Fuse loading", amps / rating, "", None, 0.75, "I / I_rated", "Littelfuse: run at 75 % or less at 25 C")
        if bulk:
            b.calc("Fuse and the charging of the bulk capacitor", inrush, "A2s", None, 0.22 * melts[f"{rating:g}"], "C V^2 / (2 R), 120 uF through 0.25 ohm", f"22 % of the melting I2t of this fuse, {melts[f'{rating:g}']:g} A2s, for 100 000 pulses")
        b.nets[raw].fuse = b.nets[fused].fuse = b.nets[out].fuse = rating
        prot = f
    else:
        prot = j
    fits = [k for k in ("AO4407A", "AO4421", "SQD50P06-15L_GE3") if (c := catalogue.part(k))["vds"] >= 2 * v[1] and c["vds"] >= (0 if zener else top)]
    if not fits:
        raise DesignError(f"no transistor in the catalogue stands a source of {v[1]:g} V that is turned round")
    fet = next((k for k in fits if amps ** 2 * catalogue.part(k)["rds"] * 1.5 <= catalogue.part(k).get("heat", 0.8)), fits[-1])
    g_, s_, d_ = ("1", "3", "2") if "GDS" in catalogue.part(fet)["symbol"] else ("4", "1", "5")
    q = catalogue.part(fet)
    inner = _cutoff(b, out, fused, v, top, amps, prot, "2" if fuse else "1", zener, tvs) if zener else fused
    m = add(b, "Q", fet, {"D": inner, "S": out, "G": gate}, near=at(prot, "2" if fuse else "1", 9, 2, mine=d_))
    # The TVS stands behind the MOSFET. In front of it, a reversed source would drive it forward and blow the fuse that the MOSFET could have saved.
    add(b, "D", t["mpn"], {"K": out, "A": "GND"}, near=at(m, s_, 7, 3, why="clamp close to the entry"))
    b.calc("MOSFET voltage when a source is reversed onto charged capacitors", 2 * v[1], "V", None, q["vds"], "V_source + V_capacitors", q["about"])
    R(b, "10k", gate, "GND", near=at(m, g_, 4, 3))
    if top > 0.9 * q["vgs"]:
        add(b, "D", "BZT52C12", {"K": out, "A": gate}, near=at(m, "3", 4, 3), value="12V")
        b.note(f"Zener on the gate: the TVS lets {top:g} V through and the gate survives {q['vgs']:g} V.")
    hot = q["rds"] * 1.5
    b.calc("Reverse-polarity MOSFET heat", amps ** 2 * hot, "W", None, q.get("heat", 0.8), "I^2 * R_DS(on) * 1.5 (hot)", q["about"])
    b.calc("Reverse-polarity MOSFET junction", calc.junction(b.ambient[1] + b.board_rise, amps ** 2 * hot, q["theta"]), "C", None, 125,
           "T_ambient + board rise + P * theta_JA", f"{fet}, 1 in^2 copper")
    m.watts = amps ** 2 * hot
    b.nets[raw].source, b.nets[fused].source, b.nets[out].source = (j.ref, "1"), (prot.ref, "2" if fuse else "1"), (m.ref, "S")
    if fuse:
        f.draws[raw] = amps
    m.draws[inner] = amps
    if bulk:
        if catalogue.part(bulk)["volts"] < top:
            bulk = "RVT1J101M1010"
        k = catalogue.part(bulk)
        add(b, "C", bulk, {"1": out, "2": "GND"}, value=f"100u {k['volts']:g}V", near=at(m, s_, 14, 2, why="bulk at the entry"))
        b.calc("Bulk capacitor voltage", top, "V", None, k["volts"], "TVS clamp", k["about"])
    # The MOSFET stays on until the capacitors behind it are empty. A supply that is turned round before that drives up to 97 A through it and pulls this rail below ground.
    for value in ("4.7k", "4.7k") if bulk else ("22k",):
        R(b, value, out, "GND", size="1206" if v[1] > 15 else "0603")
    b.note("Wait two seconds before you turn a supply round. The capacitors have to be empty first, or the MOSFET cannot block.")
    b.note(f"Source {v[0]:g} to {v[1]:g} V, {amps:g} A. Surges are clamped at {top:g} V, so everything on {out} is rated above that.")
    return out


CUTS = {"BZT52C13": "6.8k", "BZT52C15": "10k"}              # zener -> the resistor in series with it. 4.7k lies across the base of the transistor


def _cut(zener):
    """(lowest, highest) voltage at which the cut-off acts: V_Z at 0.1 mA, and V_BE times the divider. V_BE is 0.50 V in a hot transistor and 0.75 V in a cold one."""
    z, k = catalogue.part(zener), 1 + number(CUTS[zener]) / 4700
    return z["vz"][0] - (5e-3 - 0.1e-3) * z["ohm"] + k * 0.50, z["vz"][1] + k * 0.75


def _cutoff(b, out, fused, v, top, amps, prot, pin, zener, tvs):
    """A MOSFET in front of the other one, that a zener diode and a PNP transistor hold off as soon as the source gives too much. Returns the net behind it."""
    inner, gate, base, ref = f"{out}_M", f"{out}_CUT", f"{out}_CUT_B", f"{out}_CUT_Z"
    q = catalogue.part("AO4407A")
    b.net(inner, kind="power", v=(v[0], top), amps=amps)
    b.nets[inner].work, b.nets[inner].drop = v, 0.02 * v[0]
    m = add(b, "Q", "AO4407A", {"D": inner, "S": fused, "G": gate}, near=at(prot, pin, 8, 3, mine="1"))
    m.watts = amps ** 2 * q["rds"] * 1.5
    m.draws[fused] = amps
    b.nets[inner].source = (m.ref, "D")
    for n in (gate, base, ref):
        b.net(n, v=(0, 26), weight=0.8)
    p = add(b, "Q", "MMBT3906LT1G", {"E": fused, "B": base, "C": gate}, near=at(m, "4", 5, 3, mine="3"))
    R(b, "47k", fused, gate, near=at(m, "4", 4, 3))
    R(b, "22k", gate, "GND")
    R(b, "4.7k", fused, base, near=at(p, "1", 4, 3))
    add(b, "D", "1N4148W", {"K": fused, "A": base}, near=at(p, "1", 4, 2))          # a source that is turned round pulls the base above the emitter, which stands 5 V
    R(b, CUTS[zener], base, ref)
    add(b, "D", zener, {"K": ref, "A": "GND"}, value=f"{zener[-2:]}V")
    low, high = _cut(zener)
    b.calc("Cut-off, lowest", low, "V", v[1] * 1.05, None, f"V_Z(min) at 0.1 mA + 0.50 V x (1 + {CUTS[zener]} / 4.7k)", f"MDD {zener} p. 3, V_BE of a hot transistor", why="must never act on the right source")
    b.calc("Cut-off, highest", high, "V", None, bench.cards()[tvs]["vbr"], f"V_Z(max) + 0.75 V x (1 + {CUTS[zener]} / 4.7k)", f"{tvs}: the lowest voltage at which it conducts", why="or the surge clamp carries the wrong source and burns")
    b.calc("Gate of the cut-off MOSFET", 25.2 * 47 / 69, "V", None, q["vgs"], "25.2 V x 47k / (47k + 22k), before the transistor acts", q["about"])
    b.note("A source of 19 or 24 V is kept out: the board stays dark until the right one is connected.")
    return inner


def buck(b, vin, out, amps, key="AP63205WU-7", inductor="FNR5040S4R7MT"):
    """Synchronous buck with fixed output. Checks ripple, saturation, capacitor bias, heat and duty at both ends of the input."""
    k, ind = catalogue.part(key), catalogue.part(inductor)
    b.group(f"{k['vout']:g} V buck, {amps:g} A", "Power")
    work = b.nets[vin].work or b.nets[vin].v
    vo, sw, bst = k["vout"], f"SW_{out.strip('+')}", f"BST_{out.strip('+')}"
    b.rail(out, (vo * 0.98, vo * 1.02), amps)
    b.net(sw, kind="switch", v=(-1, b.nets[vin].v[1]), amps=amps, edge_ns=5, weight=2.0)
    b.net(bst, kind="switch", v=(0, b.nets[vin].v[1] + 5), edge_ns=5)
    u = add(b, "U", key, {"IN": vin, "EN": vin, "GND": "GND", "SW": sw, "BST": bst, "FB": out}, gap=0.3)
    l = add(b, "L", inductor, {"1": sw, "2": out}, value="4.7u", near=at(u, "SW", 3.5, 8, why="short switch node"))
    cin = C(b, "10u", vin, near=at(u, "IN", 2.2, 14, why="input loop"), size="1206" if b.nets[vin].v[1] > 16 else "0805")
    C(b, "100n", vin, near=at(u, "IN", 2.0, 12, why="input loop"))
    C(b, "100n", bst, sw, near=at(u, "BST", 3, 8))
    outs = [C(b, "22u", out, near=at(l, "2", 3.5, 6, why="output loop")) for _ in range(2)]
    b.nets[out].source, b.nets[sw].source = (l.ref, "2"), (u.ref, "SW")
    l.draws[sw] = amps
    b.calc(f"{key} input range, low", work[0], "V", max(k["vin"][0], vo * 1.15), None, "lowest source voltage", k["about"])
    b.calc(f"{key} input range, surge", b.nets[vin].v[1], "V", None, k["vin"][1], "TVS clamp", k["about"])
    b.calc(f"{key} output current", amps, "A", None, k["amps"] * 0.8, "sum of loads", "80 % of rating")
    ceff = sum(number("22u") * calc.x7r_left(vo, 25, "0805") for _ in outs) * 0.8
    r = calc.buck(work, vo, amps, k["freq"], ind["henry"] * 0.8, ceff)
    b.calc("Inductor ripple", r["ripple"], "A", None, 0.45 * k["amps"], "Vo (1 - Vo/Vin) / (0.8 L f)", "20 to 45 % of rated current is usual", rule=True)
    b.calc("Inductor peak against saturation", r["peak"], "A", None, ind["isat"] * 0.9, "I + ripple / 2", ind["about"])
    b.calc("Output ripple", r["vripple"] * 1000, "mV", None, 0.01 * vo * 1000, "dI (ESR + 1 / 8 f C)", "1 % of the output, capacitors at DC bias", rule=True)
    left = number("10u") * calc.x7r_left(work[1], 50 if cin.volts == 50 else 25, "1206" if cin.volts == 50 else "0805")
    b.calc("Input capacitance left at bias", left * 1e6, "uF", 3.0, None, "C * (share left at V_in)", "X5R bias estimate; need 3 uF for the input loop")
    eff = 0.88
    loss = amps * vo * (1 / eff - 1)
    u.watts, l.watts = loss - amps ** 2 * ind["dcr"], amps ** 2 * ind["dcr"]
    b.calc(f"{key} junction", calc.junction(b.ambient[1] + b.board_rise, u.watts, k["theta"]), "C", None, 125,
           "T_ambient + board rise + P * theta_JA, 88 % efficiency", "theta_JA is a catalogue figure")
    u.draws[vin] = amps * vo / eff / work[0]
    b.note(f"L = 4.7 uH: ripple {r['ripple']:.2f} A, peak {r['peak']:.2f} A. Duty {r['duty_max']:.0%} at the lowest input.")
    return out


def wide(b, vin, out, volts, amps):
    """Synchronous buck for 3.3, 5 or 12 V out of up to 60 V: 24 V of a machine, a battery of up to twelve cells. LMR38010 at 1 MHz, up to 0.7 A. 3.3 V only from up to 44 V: from more, make 5 V first."""
    key, coil = "LMR38010SDDAR", "FNR5040S150MT" if volts < 8 else "FNR5040S330MT"
    k, ind = catalogue.part(key), catalogue.part(coil)
    low = {3.3: "43.2k", 5.0: "24.9k", 12.0: "9.09k"}.get(float(volts))
    if not low:
        raise DesignError(f"wide() makes 3.3, 5 or 12 V, not {volts:g}. Its divider is two lines: copy the block into board.py")
    b.group(f"{volts:g} V converter, {amps:g} A", "Power")
    work, tag = b.nets[vin].work or b.nets[vin].v, out.strip("+")
    sw, bst, fb, rt = f"SW_{tag}", f"BST_{tag}", f"FB_{tag}", f"RT_{tag}"
    b.rail(out, (volts * 0.975, volts * 1.025), amps)
    b.net(sw, kind="switch", v=(-1, b.nets[vin].v[1]), amps=amps, edge_ns=5, weight=2.0)
    b.net(bst, kind="switch", v=(0, b.nets[vin].v[1] + 5), edge_ns=5)
    b.net(fb, kind="analog", weight=1.5), b.net(rt, kind="analog")
    u = add(b, "U", key, {"VIN": vin, "EN": vin, "GND": "GND", "EP": "GND", "SW": sw, "BOOT": bst, "FB": fb, "RT/SYNC": rt}, nc={"PG": "nobody asks"}, gap=0.4)
    l = add(b, "L", coil, {"1": sw, "2": out}, value=f"{ind['henry'] * 1e6:g}u", near=at(u, "SW", 4, 8, why="short switch node"))
    high = b.nets[vin].v[1] > 40
    C(b, "4.7u", vin, near=at(u, "VIN", 3, 14, why="input loop"), size="1206")
    if high:                                                 # half of it is gone at this voltage
        C(b, "4.7u", vin, near=at(u, "VIN", 4, 10, why="input loop"), size="1206")
    C(b, "100n", vin, near=at(u, "VIN", 2.2, 14, why="input loop"), size="0603")
    C(b, "100n", bst, sw, near=at(u, "BOOT", 3, 8), size="0603")
    outs = [C(b, "22u", out, near=at(l, "2", 5, 6, why="output loop")) for _ in range(3 if volts < 4 else 2)]
    R(b, "100k", out, fb, near=at(u, "FB", 4, 6, mine="2")), R(b, low, fb, "GND", near=at(u, "FB", 4, 6))
    R(b, "25.5k", rt, "GND", near=at(u, "RT/SYNC", 4, 5))
    b.nets[out].source, b.nets[sw].source = (l.ref, "2"), (u.ref, "SW")
    l.draws[sw] = amps
    r = calc.buck(work, volts, amps, 1e6, ind["henry"] * 0.8, sum(number("22u") * calc.x7r_left(volts, 25, "0805") for _ in outs) * 0.8)
    b.calc(f"{key} lowest input", work[0], "V", volts * 1.2, None, "lowest source voltage", "duty at most 80 %, TI LMR38010 p. 14: 190 ns off in each microsecond")
    b.calc(f"{key} input, surge", b.nets[vin].v[1], "V", None, k["vin"][1], "TVS clamp", k["about"])
    b.calc(f"{key} output current", amps, "A", None, 0.7, "sum of loads", "lowest current limit 0.9 A, less half of the ripple", why="p. 5: the low side limits at 0.9 A at least")
    b.calc("Inductor ripple", r["ripple"], "A", None, 0.45, "Vo (1 - Vo/Vin) / (0.8 L f)", "20 to 45 % of 1 A is usual", rule=True)
    b.calc("Inductor peak against saturation", r["peak"], "A", None, ind["isat"] * 0.9, "I + ripple / 2", ind["about"])
    b.calc("On time at the highest input", volts / work[1] / 1e6 * 1e9, "ns", 75, None, "Vo / (Vin f)", "TI LMR38010 p. 14: typically 75 ns. Below that it lowers the frequency by itself, which costs ripple", rule=True)
    b.calc("Output voltage", 1.0 * (1 + 100e3 / number(low)), "V", volts * 0.985, volts * 1.015, f"1 V x (1 + 100k / {low})", "TI LMR38010 p. 5 and 19")
    loss = amps * volts * (1 / 0.80 - 1)
    u.watts, l.watts = max(0.05, loss - amps ** 2 * ind["dcr"]), amps ** 2 * ind["dcr"]
    b.calc(f"{key} junction", calc.junction(b.ambient[1] + b.board_rise, u.watts, k["theta"]), "C", None, 125, "T_ambient + board rise + P * theta_JA, 80 % efficiency", "TI LMR38010 p. 5")
    u.draws[vin] = amps * volts / 0.80 / work[0]
    return out


def ldo(b, vin, out, amps, key="LDL1117S33R"):
    """3.3 V from a USB plug or another low supply. The regulator stands 20 V, because a live plug rings to 8 V and more with small ceramic capacitors."""
    k = catalogue.part(key)
    b.group(f"{k['vout']:g} V LDO, {amps * 1000:.0f} mA", "Power")
    lo, hi = b.nets[vin].v
    b.rail(out, (k["vout"] * 0.98, k["vout"] * 1.02), amps)
    u = add(b, "U", key, {"VI": vin, "GND": "GND", "VO": out})
    C(b, k["cin"], vin, near=at(u, b.pin(u, "VI"), 3, 5))
    C(b, k["cout"], out, near=at(u, b.pin(u, "VO"), 3.5, 5))
    b.nets[out].source = (u.ref, "VO")
    w = calc.ldo_watts(hi, k["vout"], amps)
    u.watts, u.draws[vin] = w, amps
    b.calc(f"{key} headroom", lo - k["vout"] * 1.02, "V", k["dropout"] * max(amps / k["amps"], 0.3), None, "V_in(min) - V_out", k["about"])
    b.calc(f"{key} input limit", hi, "V", None, k["vin"][1], "highest input", k["about"])
    theta = min(k["theta"], 25 + calc.copper_theta(5.0))
    b.calc(f"{key} junction", calc.junction(b.ambient[1] + b.board_rise, w, theta), "C", None, 125, "T_ambient + board rise + (Vin - Vout) I theta",
           f"theta {theta:.0f} K/W: SOT-223 tab on at least 5 cm2 of copper")
    return out


def diode_or(b, out, sources, amps):
    """Two supplies through Schottky diodes, for example a buck and USB. Neither can feed the other."""
    b.group(f"{out} from " + " or ".join(sources), "Power")
    k = catalogue.part("SS14")
    lo = min(b.nets[s].v[0] for s in sources) - k["vf"]                      # what the maker guarantees, not what is usual
    hi = max(b.nets[s].v[1] for s in sources) - 0.2
    b.rail(out, (lo, hi), amps, drop=0.1)
    for s in sources:
        d = add(b, "D", "SS14", {"A": s, "K": out})
        d.watts = 0
        if s != sources[0] and b.nets[s].v[1] <= 6:          # leakage through the diode would charge an open USB port, and a host waits for an empty one
            R(b, "1k", s, "GND")
            b.calc(f"{s} left by diode leakage when nothing is plugged in", 0.13 * 3.3 * 1.0, "V", None, 0.8, "0.13 mA x 3.3 x 1k: SS14 at 14 V and 75 C, typical, times what the maker guarantees over typical at 100 C",
                   "USB-C: a source waits for less than 0.8 V; MDD SS12-SS1200 p. 1 and 2", why="with the typical figure alone 4.7k looked enough")
        if s == sources[0]:                                  # a converter behind the diodes draws constant power, so less at a higher voltage
            d.draws[s] = amps * lo / max(lo, (b.nets[s].work or b.nets[s].v)[0] - k["vf"])
            b.nets[out].source = (d.ref, "K")
            d.watts = k["vf"] * amps
    b.calc(f"{out} OR diode current", amps, "A", None, k["amps"] * 0.8, "load current", k["about"])
    return out
