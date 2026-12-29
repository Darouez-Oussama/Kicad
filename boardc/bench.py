"""The virtual bench. It takes the circuit of board.py, before anything is placed, plugs it in, presses its buttons and mistreats it.

  every combination of supplies, at their lowest and highest, with the processor in reset and running
  a supply connected the wrong way round
  a wire in the wrong clamp: the highest supply, or ground, on every signal of every connector
  a motor lead that touches ground, or the other lead, while the bridge drives it
  a live cable that is plugged in, whose inductance rings with the capacitors behind the plug

Each situation is solved as a circuit by ngspice, which comes with KiCad. What the parts stand comes from their cards (cards.toml). Except for the plug, it is
a steady-state picture: how fast a fuse or a trip has to be is compared with its own figures."""
import fnmatch
import functools
import itertools
import math
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from . import calc, catalogue, needs, spice
from .model import DesignError

VT = 0.02585
REGULATORS = ("buck", "ldo", "buckboost", "charger")
CABLE = (1e-6, 0.25)                         # henry and ohm of a metre of cable with its plugs
LEAD = (1.5e-7, 0.1)                         # the short wires of a battery, with the cell behind them
WATTS = {"0402": 0.0625, "0603": 0.1, "0805": 0.125, "1206": 0.25, "2512": 1.0}       # ordinary thick film at 70 C
UNIT = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "M": 1e6, "": 1.0}


# --- cards -----------------------------------------------------------------------------------------------------------------------

@functools.lru_cache(None)
def cards(extra=()):
    out = {}
    for f in (Path(__file__).with_name("cards.toml"), *extra):
        out.update(tomllib.loads(Path(f).read_text(encoding="utf-8")))
    return out


def card(b, p):
    """The card of a part, by its order name."""
    own = b.folder / "cards.toml" if getattr(b, "folder", None) else None
    t = cards((own,) if own and own.exists() else ())
    if p.mpn in t or not p.mpn and p.value in t:             # a part that is written out in board.py often has its number as its value
        return t[p.mpn or p.value]
    if p.mpn.startswith("0451"):
        return t["fuse451"]
    key = next((k for k, v in catalogue.table().items() if isinstance(v, dict) and v.get("mpn") == p.mpn and k in t), None)
    return t.get(key)


def spread(card, amps):
    """How far a current limit may be off, as a share of it."""
    return next((s for least, s in card["spread"] if amps >= least), 1.0)


def needs_card(p):
    """Resistors, capacitors, coils, crystals and plain connectors explain themselves. Everything with a behaviour needs a card."""
    return re.match(r"(U|D|Q|F|SW|K)\d", p.ref) is not None and p.assemble != "none"


def size(p):
    return next((s for s in WATTS if f"_{s}_" in p.footprint), "0603")


def number(text):
    m = re.match(r"([\d.]+)\s*([pnumkM]?)", str(text))
    if not m:
        raise DesignError(f"{text!r} is not a value")
    return float(m[1]) * UNIT[m[2]]


def match(name, table):
    """The first entry whose pattern fits this pin name."""
    return next((v for k, v in table.items() if fnmatch.fnmatchcase(name, k)), None)


# --- the circuit ------------------------------------------------------------------------------------------------------------------

@dataclass
class Case:
    name: str
    kind: str                                # normal, button, accident, short, plug
    feeds: dict                              # net -> volts, a supply that is connected
    wires: tuple = ()                        # (net, volts) a stray wire, 0 = ground
    ties: tuple = ()                         # (net, net) two wires that touch
    cells: tuple = ()                        # (net +, net -, volts) a supply plugged in where it does not belong
    pressed: str = ""
    jumpers: bool = False
    running: bool = True
    drive: dict = field(default_factory=dict)    # net -> "high" or "low", outputs of a bridge
    nudge: float = 0.0                       # leakage pushed into every pin that needs a level
    open: tuple = ()                         # fuses that have blown
    off: bool = False                        # slide switches
    lever: str = ""                          # a slide switch on its way, all three contacts bridged
    load: float = 0.2                        # share of its rated current that every part draws. Little load is the worst case for a voltage that rises
    group: str = ""
    works: str = ""                          # a load of the request that is switched on and has to run
    kick: str = ""                           # a load with a coil that has just been switched off
    touch: str = ""                          # a load whose wires touch while it is on
    jam: str = ""                            # a load that is blocked: it draws its start current for as long as it is on


class Circuit:
    def __init__(self, b):
        self.guess = {}
        self.halves = {}                                     # switched net -> which half of its driver each of its two transistors hangs on
        self.b = b
        self.node = {n: "0" for n in b.grounds}              # grounds that are kept apart: each side is measured against its own
        for i, n in enumerate(b.nets, 1):
            self.node.setdefault(n, f"n{i}")
        self.card = {p.ref: card(b, p) for p in b.parts.values()}
        self.cat = {p.ref: next((v for k, v in catalogue.table().items() if isinstance(v, dict) and (k == (p.mpn or p.value) or v.get("mpn") == (p.mpn or p.value))), {}) for p in b.parts.values()}
        self.names = {p.ref: self._pins(p) for p in b.parts.values()}
        self.behind = _behind_fuses(b)       # a net behind a fuse -> the net before it
        self.loads = [(q, k) for q in [*b.outside, *self._coils()] if q.get("amps") and (k := needs.kind(b, q)) in ("switch", "bridge", "high")]
        self.state = {}
        self.seen = {}                       # diodes in the circuit: name -> nodes, to read their currents afterwards

    def _coils(self):
        """Relays of the board itself: each is a load with a coil, like a pump, and gets the same questions."""
        out = []
        for p in self.b.parts.values():
            k = self.card[p.ref]
            if k and k["model"] == "relay" and p.assemble != "none":
                c, (x, y) = k["coil"], (p.pins[str(q)] for q in k["coil"]["pins"])
                if self.b.nets[x].kind != "power":
                    x, y = y, x
                out.append(dict(at=f"the coil of {p.ref}", what="relay coil", plus=x, minus=y, amps=c["volts"] / c["ohm"], start=c["volts"] / c["ohm"], seconds=0.05, least=c["least"], coil=True, ref=p.ref, said="datasheet"))
        return out

    def _pins(self, p):
        """[(pin name or tuple of possible names, net)]. Signals whose pin the placer still has to choose come with every name they may get."""
        name = {q.number: q.name for q in p.sym.pins}
        out = [((name.get(n, n),), net) for n, net in p.pins.items()]
        for c in self.b.choices:
            if c.ref == p.ref and c.picked < 0:
                for i, net in enumerate(c.nets):
                    if net not in p.pins.values():
                        out.append((tuple(dict.fromkeys(name[o[0][i]] for o in c.options)), net))
        return out

    def net(self, ref, pin):
        return next((net for names, net in self.names[ref] if len(names) == 1 and fnmatch.fnmatchcase(names[0], pin)), None)

    # --- netlist ---
    def lines(self, case):
        b, n = self.b, self.node
        out = ["* " + re.sub(r"\W+", " ", case.name), ".options gmin=1e-11 rshunt=1e9 abstol=1e-9 reltol=1e-3 itl1=500"]
        if self.guess:                                       # where the last round ended, as the start of this one
            out.append(".nodeset " + " ".join(f"v({k})={x:.3f}" for k, x in self.guess.items()))
        for i, (net, v) in enumerate(case.feeds.items()):
            if case.kind == "plug":                          # closed within 50 ns
                henry, ohm = LEAD if any("JST" in p.footprint and net in p.pins.values() for p in b.parts.values()) else CABLE
                out += [f"Vfeed{i} f{i} 0 PWL(0 0 1u 0 1.05u {v:g})", f"Lfeed{i} f{i} l{i} {henry:g}", f"Rfeed{i} l{i} {n[net]} {ohm:g}"]
            else:
                out += [f"Vfeed{i} f{i} 0 {v:g}", f"Rfeed{i} f{i} {n[net]} 0.05"]
        for i, (net, v) in enumerate(case.wires):
            out += [f"Vwire{i} w{i} 0 {v:g}", f"Rwire{i} w{i} {n[net]} 0.05"]
        for i, (x, y, v) in enumerate(case.cells):
            out += [f"Vcell{i} cell{i} {self.node[y]} {v}", f"Rcell{i} cell{i} {self.node[x]} 0.05"]
        for i, (x, y) in enumerate(case.ties):
            out.append(f"Rtie{i} {n[x]} {n[y]} 0.05")
        for p in b.parts.values():
            f = getattr(self, "_" + re.match(r"[A-Z]+", p.ref)[0].lower(), None)
            if f and p.assemble != "none":
                out += f(p, case)
        for i, (q, how) in enumerate(self.loads):
            x, y = n[q["plus"]], n[q["minus"]]
            if case.kick == q["at"]:                         # a coil keeps its current going, wherever that finds a way
                out.append(f"Ikick{i} {x} {y} {q['amps']:g}")
            elif case.kind != "plug" and (how != "bridge" or case.works == q["at"]):
                out.append(f"Rwork{i} {x} {y} {self.nominal(q) / q['start' if case.jam == q['at'] else 'amps']:g}")
        if case.kind == "plug":
            out.append(".tran 50n 60u")
        if case.nudge:
            for net in self.quiet_nets():
                out.append(f"Inudge{n[net]} 0 {n[net]} {case.nudge:g}")
        return out

    def nominal(self, q):
        """The voltage that a load is made for: the highest of the supply it hangs on."""
        z = self.b.nets[q["plus"]]
        if leg := self.leg(self.behind.get(q["plus"], q["plus"])):
            z = self.b.nets[leg[2]]
        elif z.kind != "power":                                # behind a bridge: what feeds the bridge
            z = self.b.nets[self.net(h.ref, "IN")] if (h := self.highside(q["plus"])) else next((self.b.nets[self.net(r, k["supply"])] for r, k in self.card.items() if k and k["model"] == "bridge" and self.behind.get(q["plus"], q["plus"]) in {n for _, n in self.names[r]}), z)
        return (z.work or z.v)[1]

    def limit(self, p):
        """The current limit of a high-side switch, as its resistor sets it."""
        k, pin = self.card[p.ref], self.net(p.ref, "ILIM")
        ohm = next((number(q.value.split()[0]) for q in self.b.parts.values() if q.ref[0] == "R" and pin in q.pins.values() and set(q.pins.values()) - {pin} <= self.b.grounds), None)
        return k["reference"] * k["ratio"][0] / ohm if ohm else 13.0

    def highside(self, plus):
        """The switch in the plus wire of a load."""
        return next((p for p in self.b.parts.values() if (k := self.card[p.ref]) and k["model"] == "highside" and self.net(p.ref, "OUT") == plus), None)

    def drive(self, q, how):
        """The net with which the processor switches this load."""
        if how != "high":
            return self.gate(q["minus"])[1]
        en = self.net(self.highside(q["plus"]).ref, "EN")
        return next((c.nets[0] for c in self.b.choices if en in c.nets), None) or next((m for r in self.b.parts.values() if re.match(r"R\d", r.ref) and en in r.pins.values()
                                                                                         for m in r.pins.values() if m != en and m not in self.b.grounds), None)

    @functools.cache
    def gate(self, minus):
        """(gate net, net that the processor drives) of the transistor that switches this net."""
        b = self.b
        chip = {net for ref, k in self.card.items() if k and k["model"] == "mcu" for _, net in self.names[ref] if b.nets[net].kind not in ("power", "ground")} | {n for c in b.choices for n in c.nets}
        for p in b.parts.values():
            if (k := self.card[p.ref]) and k["model"] == "sink":
                g = next((p.pins.get(str(x)) for x, y in k["channels"] if p.pins.get(str(y)) == minus), None)
                if g:
                    return g, g if g in chip else next(iter(sorted({m for r in b.parts.values() if re.match(r"R\d", r.ref) and g in r.pins.values() for m in r.pins.values()} & chip)), None)
            if (k := self.card[p.ref]) and k["model"] in ("nmos", "pmos", "npn") and self.net(p.ref, "C" if k["model"] == "npn" else "D") == minus:
                g = self.net(p.ref, "B" if k["model"] == "npn" else "G")
                near = {g} | {m for r in b.parts.values() if re.match(r"R\d", r.ref) and g in r.pins.values() for m in r.pins.values()}
                return g, next(iter(sorted(near & chip)), None)
        return None, None

    def _k(self, p, case):
        """Contacts only: the coil is a load like any other."""
        c, n = self.card[p.ref], self.node
        if not c or c["model"] != "relay":
            return []
        a, z = (n[p.pins[str(q)]] for q in c["coil"]["pins"])
        out = [f"Bk{p.ref} k{p.ref} 0 V=tanh(20*(abs(V({a})-V({z}))-{0.6 * c['coil']['volts']:g}))", f"Rk{p.ref} k{p.ref} 0 1e6"]
        for i, (com, no, nc) in enumerate(c["contacts"]):
            for j, (pin, way) in enumerate(((no, 1), (nc, -1))):
                if pin and p.pins.get(str(pin)) and p.pins.get(str(com)):
                    out.append(f"Bc{p.ref}{i}{j} {n[p.pins[str(com)]]} {n[p.pins[str(pin)]]} I=(V({n[p.pins[str(com)]]})-V({n[p.pins[str(pin)]]}))*(1e-9+(1+{way}*V(k{p.ref}))/2*10)")
        return out

    def told(self, p, case):
        """Whether this transistor has to conduct for the load to do its work."""
        wires, d, s = dict(case.wires), self.net(p.ref, "D"), self.net(p.ref, "S")
        for net, i in ((s, 0), (d, 1)):
            if (leg := self.leg(net)) and (i or d == leg[2]):
                return wires.get(leg[i], 0) > 1
        return d == next(z["minus"] for z, _ in self.loads if z["at"] == case.works)

    @functools.cache
    def leg(self, net):
        """(net that switches this output to the supply, net that switches it to ground, the supply) of a half bridge of two transistors and a gate driver. None if it is no such thing."""
        b, found = self.b, {}
        chip = {n for ref, k in self.card.items() if k and k["model"] == "mcu" for _, n in self.names[ref] if b.nets[n].kind not in ("power", "ground")} | {n for c in b.choices for n in c.nets}
        through = lambda n: {n} | {m for r in b.parts.values() if re.match(r"R\d", r.ref) and n in r.pins.values() for m in r.pins.values() if b.nets[m].kind not in ("power", "ground")}
        for p in b.parts.values():
            if (self.card[p.ref] or {}).get("model") != "nmos":
                continue
            d, s, g = (self.net(p.ref, q) for q in "DSG")
            way = "high" if s == net and b.nets[d].kind == "power" else "low" if d == net else None
            for r, k in self.card.items() if way else ():
                if k and k["model"] == "driver":
                    for ch in k["channels"]:
                        if b.parts[r].pins.get(str(ch["out"])) in through(g):
                            into = through(b.parts[r].pins.get(str(ch["in"])))
                            found[way] = next(iter(sorted(into & chip)), None)
                            self.halves.setdefault(net, {})[way] = ch.get("pair")
                            found.setdefault("ref", r)
            if way == "high":
                found["rail"] = d
        return (found["high"], found["low"], found["rail"], found["ref"]) if found.get("high") and found.get("low") else None

    def two(self, p):
        return self.node[p.pins["1"]], self.node[p.pins["2"]]

    def _r(self, p, case):
        x, y = self.two(p)
        return [f"R{p.ref} {x} {y} {number(p.value):g}"]

    def _c(self, p, case):
        if case.kind != "plug":                              # a capacitor carries nothing in a steady state
            return []
        x, y = self.two(p)
        net = self.b.nets[p.pins["1"]]
        left = 1.0 if p.symbol == "Device:C_Polarized" else calc.x7r_left(max(abs(q) for q in net.work or net.v or (3.3,)), p.volts or 25, size(p))
        return [f"C{p.ref} {x} c{p.ref} {number(p.value) * left:g}", f"Rc{p.ref} c{p.ref} {y} {0.05 if p.symbol == 'Device:C_Polarized' else 0.008:g}"]

    def _l(self, p, case):
        x, y = self.two(p)
        return [f"R{p.ref} {x} {y} 0.05"]

    def _fb(self, p, case):
        x, y = self.two(p)
        return [f"R{p.ref} {x} {y} 0.3"]

    def _f(self, p, case):
        x, y = self.two(p)
        return [f"R{p.ref} {x} {y} {1e9 if p.ref in case.open else 0.03}"]

    def _jp(self, p, case):
        x, y = self.two(p)
        return [f"R{p.ref} {x} {y} {0.05 if case.jumpers else 1e9}"]

    def _sw(self, p, case):
        if "3" in p.pins:                                    # a slide switch: 2 is the common terminal, towards 1 is on
            a, m, z = (self.node[p.pins[q]] for q in "123")
            if case.lever == p.ref:
                return [f"R{p.ref}a {a} {m} 0.07", f"R{p.ref}b {m} {z} 0.07"]
            return [f"R{p.ref}a {a} {m} {1e9 if case.off else 0.07}", f"R{p.ref}b {m} {z} {0.07 if case.off else 1e9}"]
        x, y = self.two(p)
        return [f"R{p.ref} {x} {y} {0.1 if case.pressed == p.ref else 1e9}"]

    def _diode(self, name, a, k, vf, leak=0.0, bv=0.0, ohm=0.0, at=14.0):
        """vf: volts, amps, volts, amps. leak: reverse current at the working voltage. bv, ohm: breakdown and its slope."""
        v1, i1, v2, i2 = vf
        N = 1.05
        IS = i1 / math.exp(v1 / (N * VT))
        RS = ohm or max(1e-3, (v2 - N * VT * math.log(i2 / IS)) / i2)
        self.seen[name] = (a, k)
        out = [f"Vd{name} {a} i{name} 0", f"D{name} i{name} {k} M{name}", f".model M{name} D(IS={IS:.4g} N={N} RS={RS:.4g}" + (f" BV={bv:g} IBV=1e-3" if bv else "") + ")"]
        if leak:
            out.append(f"Rleak{name} {a} {k} {at / leak:.4g}")
        return out

    def _d(self, p, case):
        c = self.card[p.ref]
        if not c:
            return []
        n, m, r = self.node, c["model"], p.ref
        if m in ("schottky", "led", "zener", "tvs"):
            k, a = self.two(p)                              # KiCad numbers the cathode 1
            if m == "schottky":
                return self._diode(r, a, k, c["vf"], c.get("leak", 0))
            if m == "led":
                return self._diode(r, a, k, (c["vf"] - 0.15, 1e-4, c["vf"], 2e-3))
            return self._diode(r, a, k, (0.7, 0.01, 1.0, 1.0), bv=c["vbr"], ohm=c["slope"])
        x = {q: n[net] for q, net in p.pins.items()}
        if m == "series pair":
            return self._diode(r + "a", x["1"], x["3"], c["vf"]) + self._diode(r + "b", x["3"], x["2"], c["vf"])
        if m == "common cathode":
            return self._diode(r + "a", x["1"], x["3"], c["vf"]) + self._diode(r + "b", x["2"], x["3"], c["vf"])
        if m == "tvs2":                                     # each line to pin 3, in both directions
            out = []
            for q in "12":
                mid = f"m{r}{q}"
                out += self._diode(f"{r}{q}p", mid, x[q], (0.7, 0.01, 1.0, 1.0), bv=c["vbr"][0], ohm=c["slope"]) + self._diode(f"{r}{q}n", mid, x["3"], (0.7, 0.01, 1.0, 1.0), bv=c["vbr"][1], ohm=c["slope"])
            return out
        raise DesignError(f"{r}: the bench has no diode model {m!r}")

    def _q(self, p, case):
        c = self.card[p.ref]
        if not c:
            return []
        name = {q.name: self.node[p.pins[q.number]] for q in p.sym.pins if q.number in p.pins}
        r = p.ref
        if c["model"] in ("pmos", "nmos"):
            pol, d, g, s = c["model"].upper(), name["D"], name["G"], name["S"]
            body = self._diode(r + "body", *((d, s) if pol == "PMOS" else (s, d)), (0.6, 0.01, 0.8, 1.0))
            return [f"Vq{r} {s} q{r} 0", f"M{r} {d} {g} q{r} {s} M{r}", f".model M{r} {pol}(LEVEL=1 VTO={c['vth']:g} KP=60 LAMBDA=0 RD={c['rds'] / 2:g} RS={c['rds'] / 2:g} IS=1e-15)", *body]
        pol = c["model"].upper()
        return [f"Q{r} {name['C']} {name['B']} {name['E']} M{r}", f".model M{r} {pol}(BF=150 IS=6e-15 VAF=100)"]

    def _pull(self, r, i, node, text):
        """"up 40k VCC" or "down 50k" """
        way, ohm, *to = text.split()
        far = "0" if way == "down" else self.node[self.net(r, to[0])]
        return [f"Rp{r}_{i} {node} {far} {number(ohm):g}"]

    def _load(self, p, c, case):
        """What a chip draws from each supply, as a resistor at the nominal voltage."""
        out = []
        for i, (net, amps) in enumerate(p.draws.items()):
            q = self.b.nets[net]
            if amps and net in p.pins.values() and c.get("model") not in REGULATORS:
                out.append(f"Rload{p.ref}_{i} {self.node[net]} 0 {(q.work or q.v)[1] / amps / case.load:g}")
        return out

    def _u(self, p, case):
        c = self.card[p.ref]
        if not c:
            return []
        n, r, m = self.node, p.ref, c["model"]
        out = self._load(p, c, case)
        for q in self.channels(p):
            vin, o, key = n[q["in"]], n[q["out"]], q["key"]
            if case.kind != "plug":                          # after a plug it starts long after the ringing is over
                st = self.state.get(key) or dict(mode="on", volts=q["volts"], amps=0.0)
                if st["mode"] == "on":
                    out += [f"Vo{key} o{key} 0 {st['volts']:g}", f"Vs{key} o{key} s{key} 0", f"Ro{key} s{key} {o} 0.01"]
                elif st["mode"] == "limit":
                    out.append(f"Io{key} 0 {o} {st['amps'] if q['linear'] else q['limit']:g}")
                out.append(f"Ii{key} {vin} 0 {st['amps']:g}")
            if q["body"]:
                out += self._diode(key + "body", o, vin, (0.6, 0.01, 0.8, 1.0))
        if m == "charger":                                  # the battery helps when the output falls below it, and carries everything without USB
            shut = self.state.get(r + "PATH", dict(mode="on"))["mode"] == "off"
            out.append(f"Rpath{r} {n[self.net(r, 'BAT')]} {n[self.net(r, 'OUT')]} {1e9 if shut else c['ohm']:g}")
        if m in REGULATORS:
            return out
        if m == "array":                                    # steering diodes to the supply pin and ground, and a clamp between them
            x = {q.name: n[p.pins[q.number]] for q in p.sym.pins if q.number in p.pins}
            for i, line in enumerate(k for k in x if k.startswith("I/O")):
                out += self._diode(f"{r}u{i}", x[line], x["VBUS"], (0.6, 0.001, 0.9, 0.05)) + self._diode(f"{r}d{i}", "0", x[line], (0.6, 0.001, 0.9, 0.05))
            return out + self._diode(r + "z", "0", x["VBUS"], (0.7, 0.01, 1.0, 1.0), bv=c["vbr"], ohm=c["slope"])
        for i, (names, net) in enumerate(self.names[r]):
            for pat, text in c.get("pull", {}).items():
                if len(names) == 1 and fnmatch.fnmatchcase(names[0], pat):
                    out += self._pull(r, f"p{i}", n[net], text)
            if m == "mcu" and not case.running:
                all_ = {match(q, c["reset"]) for q in names}
                if len(all_) == 1 and (text := all_.pop()) not in (None, "open") and self.b.nets[net].kind not in ("power", "ground"):
                    out += self._pull(r, f"r{i}", n[net], text if text.startswith("down") else f"{text} {c['supply']}")
        if q := c.get("inner"):                             # a small regulator inside the chip
            vin, vout = n[self.net(r, q["from"])], n[self.net(r, q["to"])]
            up = case.kind != "plug" and (r not in self.state or self.state[r]["mode"] == "on")
            out += [f"Vo{r} o{r} 0 {q['volts'] if up else 0:g}", f"Ro{r} o{r} {vout} 0.1", f"Rq{r} {vin} 0 1000"]
        if m == "mcu" and case.running:                     # a running USB device shows itself with 1.5 k on D+
            for net in {net for _, net in self.names[r]} & self.usb_plus():
                out.append(f"Rusb{r} {n[net]} {n[self.net(r, c['supply'])]} 1500")
        if m == "opto":                                     # a lamp and a transistor that sees it. Its weakest: what must switch has to do so with the least light
            for i, (a, k, col, em) in enumerate(c["channels"]):
                if all(str(q) in p.pins for q in (a, k, col, em)):
                    A, K, C_, E = (n[p.pins[str(q)]] for q in (a, k, col, em))
                    out += self._diode(f"{r}o{i}", A, K, c["vf"])
                    out.append(f"B{r}t{i} {C_} {E} I={c['ctr']:g}*max(0,I(Vd{r}o{i}))*tanh(max(0,V({C_})-V({E}))/0.1)" if C_ != E else f"* {r}{i}")
        if m == "sink":                                     # an array of transistors to ground, each with a diode to COM
            com = n[self.net(r, c["com"])] if c.get("com") and self.net(r, c["com"]) else None
            for i, (gate, o_) in enumerate(c["channels"]):
                if str(gate) in p.pins and str(o_) in p.pins:
                    g, o = n[p.pins[str(gate)]], n[p.pins[str(o_)]]
                    out += [f"R{r}i{i} {g} 0 {number(c.get('input', '100k')):g}", f"B{r}s{i} {o} 0 I=(1+tanh(20*(V({g})-{c['on'] - 0.3:g})))/2*V({o})/{c['ohm']:g}"]
                    out += self._diode(f"{r}c{i}", o, com, (0.6, 0.01, 1.2, 0.3)) if com else []
        if m == "driver":                                   # a gate driver: each output stands on its own reference, and lifts the gate from there
            for i, ch in enumerate(c["channels"]):
                g, o, ref = (n[p.pins[str(ch[q])]] if str(ch[q]) in p.pins else None for q in ("in", "out", "ref"))
                if g and o and ref:
                    up = f"(1+tanh(20*(V({g})-{c['on'] - 0.2:g})))/2"
                    vcc = n[self.net(r, c["supply"])]
                    out += [f"R{r}g{i} {g} 0 {number(c.get('input', '100k')):g}", f"B{r}d{i} g{r}{i} {ref} V={'(1-' + up + ')' if ch.get('low') else up}*max(0,V({vcc})-{0.7 if ch.get('boot') else 0:g})", f"Ro{r}d{i} g{r}{i} {o} 5"]
        if m == "highside":                                 # a resistance until the current reaches its limit. Its lowest limit has to be enough to work, its highest is what an accident gets
            x = {q.name: n[p.pins[q.number]] for q in p.sym.pins if q.number in p.pins}
            top = self.limit(p) * (1 + (-1 if case.works or case.jam else 1) * spread(c, self.limit(p)))
            on = f"(1+tanh(20*(V({x['EN']})-{c['on'] - 0.6:g})))/2*(1+tanh(5*(V({x['IN']})-3.5)))/2"
            out += [f"B{r} {x['IN']} {x['OUT']} I={on}*{top:g}*tanh((V({x['IN']})-V({x['OUT']}))/{c['rds'] * top:g})", f"Rq{r} {x['IN']} 0 4000", f"Rk{r} {x['OUT']} 0 1e6"]
            out += [f"B{r}m {x['IN']} {x['IMON']} I={on}*{top:g}*tanh((V({x['IN']})-V({x['OUT']}))/{c['rds'] * top:g})/{c['ratio'][1]}"] if "IMON" in x else []
            out += [f"Vf{r} f{r} 0 4.9", f"Rf{r} f{r} {x['IMON']} 100"] if case.touch and "IMON" in x else []          # its way to report a fault
            out += self._diode(r + "body", x["OUT"], x["IN"], (0.6, 0.01, 0.8, 1.0))
        if m == "trip":                                     # pulls ALERT to ground while the shunt shows too much
            x = {q.name: n[p.pins[q.number]] for q in p.sym.pins if q.number in p.pins}
            out += [f"B{r}l 0 {x['LIMIT']} I={c['source']:g}*(1+tanh(5*(V({x['VS']})-2)))/2", f"B{r} c{r} 0 V=tanh(200*({c['gain']:g}*(V({x['IN+']})-V({x['IN-']}))-V({x['LIMIT']})))", f"Rc{r} c{r} 0 1e6",
                    f"S{r} {x['~{ALERT}']} 0 c{r} 0 SW{r}", f".model SW{r} SW(RON=90 ROFF=1e7 VT=0 VH=0.05)"]
            out += [f"B{r}o o{r} 0 V=max(0,min({c['gain']:g}*(V({x['IN+']})-V({x['IN-']})),V({x['VS']})))", f"Ro{r} o{r} {x['OUT']} 10"] if "OUT" in x else []
        if m == "comparator":                               # an open collector: pulls low while minus is above plus
            for i, (o_, minus, plus) in enumerate([n[p.pins[q]] for q in ch] for ch in c["channels"] if ch[0] in p.pins):
                out += [f"B{r}{i} k{r}{i} 0 V=tanh(500*(V({minus})-V({plus})))", f"Rk{r}{i} k{r}{i} 0 1e6", f"S{r}{i} {o_} 0 k{r}{i} 0 SW{r}{i}", f".model SW{r}{i} SW(RON=90 ROFF=1e7 VT=0 VH=0.05)"]
        if m == "bridge":
            o, vs = c["outputs"], n[self.net(r, c["supply"])]
            for i, (names, net) in enumerate(self.names[r]):
                if o.get("diodes") and fnmatch.fnmatchcase(names[0], o["pins"]):          # inside every MOSFET: what comes in at an output leaves through these
                    out += self._diode(f"{r}h{i}", n[net], vs, (0.6, 0.01, o["diodes"], 1.0)) + self._diode(f"{r}l{i}", n[self.sense(r, names[0], c)], n[net], (0.6, 0.01, o["diodes"], 1.0))
                if fnmatch.fnmatchcase(names[0], o["pins"]) and net in case.drive:
                    # a saturated transistor: a fixed drop, a resistance, and no way back
                    far = vs if case.drive[net] == "high" else n[self.sense(r, names[0], c)]
                    hi, lo = (far, n[net]) if case.drive[net] == "high" else (n[net], far)
                    out += [f"Rb{r}_{i} {hi} b{r}_{i} {o['ohm']:g}"] + self._diode(f"{r}b{i}", f"b{r}_{i}", lo, (0.02, 0.001, o["drop"], 0.5))
        return out

    def sense(self, ref, out, c):
        """Where the low side of this output leads: a sense pin, or ground."""
        pin = c["outputs"].get("low", {}).get(out)
        return self.net(ref, pin) if pin else "GND"

    @functools.cache
    def usb_plus(self):
        """Nets of D+, on both sides of a series resistor."""
        out = {net for p in self.b.parts.values() if p.ref[0] == "J" for names, net in self.names[p.ref] if names[0] == "D+"}
        for p in self.b.parts.values():
            if p.ref[0] == "R" and set(p.pins.values()) & out and number(p.value) < 100:
                out |= set(p.pins.values())
        return out

    @functools.cache
    def quiet_nets(self):
        return tuple(dict.fromkeys(net for p in self.b.parts.values() if (c := self.card[p.ref]) and c.get("quiet") for names, net in self.names[p.ref] if match(names[0], c["quiet"]))
                     | dict.fromkeys(g for q, how in self.loads if how == "switch" and (g := self.gate(q["minus"])[0])))

    def jumped(self, net):
        """Does a jumper decide what hangs on this wire?"""
        near = {net} | {m for p in self.b.parts.values() if p.ref[0] == "R" and net in p.pins.values() for m in p.pins.values()}
        return any(p.ref.startswith("JP") and near & set(p.pins.values()) for p in self.b.parts.values()) and self.b.nets[net].kind != "ground"

    # --- solving ---
    def channels(self, p):
        """Every regulated output of a part: where its current comes from, how much there is, and what switches it on."""
        c, m, r = self.card[p.ref], self.card[p.ref]["model"], p.ref
        if m not in REGULATORS:
            return []
        if m == "charger":
            return [dict(key=f"{r}{out}", **{"in": self.net(r, "IN")}, out=self.net(r, out), volts=v, limit=i, need=4.35, most=c["ovp"], enable=None, linear=True, up=False, body=False) for out, (v, i) in c["outputs"].items()]
        pin = (c["pins"]["in"], c["pins"]["out"]) if "pins" in c else {"ldo": ("VI", "VO"), "buck": ("IN", "SW"), "buckboost": ("VIN", "VOUT")}[m]
        low = (match(pin[0], c.get("run", {})) or [2.0])[0]
        gate = c.get("enable")
        return [dict(key=r, **{"in": self.net(r, pin[0])}, out=self.net(r, pin[1]), volts=self.output(p), limit=c["limit"], need=low * 0.7, most=1e9,
                     enable=(self.net(r, gate["pin"]), gate["volts"]) if gate else None, linear=m == "ldo", up=m == "buckboost", body=m != "buckboost")]

    @functools.cache
    def _output(self, ref):
        p = self.b.parts[ref]
        c, fixed = self.card[ref], self.cat[ref].get("vout")
        if "fb" not in c:
            if not fixed:
                raise DesignError(f"{ref} ({p.mpn or p.value}): which voltage does it make? vout = ... in its entry in parts.toml, or fb = {{ pin = \"FB\", volts = 1.0 }} on its card")
            return fixed
        fb = self.net(ref, c["fb"]["pin"])
        legs = [(number(q.value), next((n for n in q.pins.values() if n != fb), fb)) for q in self.b.parts.values() if re.match(r"R\d", q.ref) and q.assemble != "none" and fb in q.pins.values()]
        low, top = [x for x, far in legs if self.b.nets[far].kind == "ground"], [x for x, far in legs if self.b.nets[far].kind == "power"]
        if not low or not top:
            if fixed:
                return fixed
            raise DesignError(f"{ref} ({p.mpn or p.value}): {c['fb']['pin']} needs one resistor to the output and one to GND, which set its voltage")
        side = lambda x: 1 / sum(1 / y for y in x)
        return c["fb"]["volts"] * (1 + side(top) / side(low))

    def rail_of(self, p):
        """The supply that a regulator makes: at its output pin, or behind the inductor."""
        net = self.channels(p)[0]["out"]
        return next((n for l in self.b.parts.values() if re.match(r"L\d", l.ref) and net in l.pins.values() for n in l.pins.values() if n != net), net)

    def output(self, p):
        """What a regulator makes: fixed by its type, or set by the two resistors at its feedback pin."""
        return self._output(p.ref)

    def answers(self, circuits, rounds=14):
        """Solve, and give every answer its nets back: {net: volts, "": everything}.

        A regulator is on, at its current limit, or off. Which one is found by trying: solve, look, correct, until nothing changes."""
        regs = [q for p in self.b.parts.values() if (k := self.card[p.ref]) for q in (self.channels(p) or ([dict(key=p.ref, inner=self.net(p.ref, k["inner"]["from"]))] if "inner" in k else []))]
        regs += [dict(key=p.ref + "PATH", path=(self.net(p.ref, "BAT"), self.net(p.ref, "OUT"))) for p in self.b.parts.values() if (k := self.card[p.ref]) and k["model"] == "charger"]
        states, open_, done, calm = [{} for _ in circuits], list(range(len(circuits))), {}, {}
        for turn in range(rounds):
            text = []
            for i in open_:
                calm[i] = _calm(done.get(i), circuits[i], self.node) or calm.get(i, {})
                self.state, self.guess = states[i], calm[i]
                text.append(self.lines(circuits[i]))
            left = []
            for i, r in zip(open_, spice.solve(text)):
                done[i] = r if "error" in r else {"": r, **{net: r.get(k, 0.0) if k != "0" else 0.0 for net, k in self.node.items()}}
                if "error" not in r and circuits[i].kind != "plug":
                    new = {q["key"]: self._mode(q, states[i].get(q["key"]), done[i]) for q in regs}
                    for p in self.b.parts.values():          # what the board takes from USB is not there for the battery
                        if (k := self.card[p.ref]) and k["model"] == "charger" and new[p.ref + "BAT"]["mode"] != "off":
                            left_over = k["outputs"]["OUT"][1] - new[p.ref + "OUT"]["amps"]
                            if left_over < 0.02:
                                new[p.ref + "BAT"] = dict(mode="off", volts=0.0, amps=0.0)
                            elif new[p.ref + "BAT"]["mode"] == "limit":
                                new[p.ref + "BAT"] = dict(new[p.ref + "BAT"], amps=min(left_over, k["outputs"]["BAT"][1]))
                    if any(self._moved(states[i].get(q), new[q]) for q in new):
                        states[i] = new
                        left.append(i)
            open_ = left
            if not open_:
                break
        for i in open_:
            weak = [k for k, s in states[i].items() if s["mode"] == "limit"] or list(states[i])
            done[i] = {"error": f"the supply does not come up: {' and '.join(weak)} at the limit"}
        return [(case, done[i]) for i, case in enumerate(circuits)]

    def _mode(self, q, old, v):
        if "inner" in q:
            return dict(mode="on" if v[q["inner"]] > 1.8 else "off", volts=0.0, amps=0.0)
        if "path" in q:                                      # a switch that conducts one way
            more = v[q["path"][0]] - v[q["path"][1]]
            return dict(mode="on" if more > (-1e-4 if (old or {}).get("mode", "on") == "on" else 5e-3) else "off", volts=0.0, amps=0.0)
        old = old or dict(mode="on", volts=q["volts"], amps=0.0)
        vin, vout = v[q["in"]], v[q["out"]]
        if not q["need"] <= vin <= q["most"] or q["enable"] and v[q["enable"][0]] < q["enable"][1]:
            return dict(mode="off", volts=0.0, amps=0.0)
        volts = q["volts"] if q["up"] else min(q["volts"], vin - 0.05)
        i = v[""].get(f"vs{q['key']}#branch".lower(), 0.0) if old["mode"] == "on" else q["limit"] if old["mode"] == "limit" else 0.0
        mode = old["mode"]
        if mode == "on":
            mode = "limit" if i > q["limit"] else "off" if i < -1e-4 else "on"
        elif mode == "limit" and vout > volts * 1.001 or mode == "off" and vout < volts * 0.97:
            mode = "on"
        i = {"on": max(i, 0.0), "limit": q["limit"], "off": 0.0}[mode]
        return dict(mode=mode, volts=volts, amps=i if q["linear"] else i * max(vout, 0.0) / max(vin, 1.0) / 0.9)

    @staticmethod
    def _moved(a, b):
        return a is None or a["mode"] != b["mode"] or abs(a["volts"] - b["volts"]) > 0.01 or abs(a["amps"] - b["amps"]) > 0.01 + 0.02 * abs(b["amps"])

    # --- currents ---

    def parts_of(self, p):
        return [q for q in self.seen if re.fullmatch(re.escape(p.ref) + r"([a-z]\d?|\d[pn]|body)?", q)]

    def current(self, p, v):
        """Amps through a diode, a fuse or the channel of a transistor."""
        if p.ref[0] == "F":
            return abs(v[p.pins["1"]] - v[p.pins["2"]]) / 0.03
        raw = v[""]
        return sum(abs(raw.get(f"vd{q}#branch".lower(), 0.0)) for q in self.parts_of(p)) + abs(raw.get(f"vq{p.ref}#branch".lower(), 0.0))

    def heat(self, p, v):
        raw = v[""]
        at = lambda k: 0.0 if k == "0" else raw.get(k.lower(), 0.0)
        return sum(abs(at(self.seen[q][0]) - at(self.seen[q][1])) * abs(raw.get(f"vd{q}#branch".lower(), 0.0)) for q in self.parts_of(p))

    def rating(self, p):
        return self.cat[p.ref].get("amps") or float(re.match(r"[\d.]+", p.value)[0])

    # --- limits ---
    def level(self, ref, expr, v):
        """"0.7*VCC", "VDD+4" or a number, with the names of the part's own pins."""
        text = str(expr)
        if m := re.fullmatch(r"-?[\d.]+", text):
            return float(text)
        if m := re.fullmatch(r"([\d.]+)\*(.+)", text):
            name, f = m[2], lambda x: x * float(m[1])
        elif m := re.fullmatch(r"(.+?)([+-][\d.]+)", text):
            name, f = m[1], lambda x: x + float(m[2])
        else:
            raise DesignError(f"card of {self.b.parts[ref].mpn}: {expr!r} is not a level")
        net = self.net(ref, name)
        if net is None:
            raise DesignError(f"card of {self.b.parts[ref].mpn}: no pin {name} for {expr!r}")
        return f(v[net])


# --- situations --------------------------------------------------------------------------------------------------------------------

def _calm(last, case, node):
    """Start values for the next round, if the last one pushed a limited current into a circuit that had just opened, and went sky-high. An ideal source would find its way back
    to a state in which that circuit conducts, which the limited one cannot hold."""
    if not last or "error" in last:
        return {}
    top = max([abs(v) for v in case.feeds.values()] + [5.0])
    volts = {k: last[net] for net, k in node.items() if k != "0"}
    return {k: max(-top, min(top, v)) for k, v in volts.items()} if max(volts.values(), default=0.0) > 4 * top else {}


def supplies(b):
    """[(connector, net, lowest, highest)] of everything that power comes in through."""
    out = []
    for p in b.parts.values():
        if p.ref[0] == "J":
            for net in dict.fromkeys(p.pins.values()):
                n = b.nets[net]
                if n.kind == "power" and n.source and n.source[0] == p.ref:
                    out.append((p, net, *(n.work or n.v)))
    return out


def screw(p):
    return "MKDS" in p.footprint or "TerminalBlock" in p.footprint


def catalogue_others(c, p):
    """Voltages of other sources that fit the same connector. Wires fit every screw."""
    return c.cat[p.ref].get("others") or ((19.0, 25.2) if screw(p) else ())


def wired(p):
    """Connectors that a person wires pin by pin. A USB plug, a network jack or a debug header is not one of them."""
    return p.ref[0] == "J" and not p.ref.startswith("JP") and p.assemble != "none" and (screw(p) or "JST" in p.footprint or header(p))


def header(p):
    """A row of pins for loose wires, which fit anywhere on it. The header of a debugger is not meant: its probe has 3.3 V levels, and a cable of its own."""
    return bool(re.search(r"Pin(Header|Socket)|Molex|IDC|Harwin|Samtec", p.footprint)) and not {"DIO", "CLK"} <= set(p.labels.values()) and not re.search(r"(?i)swd|jtag|debug|updi|\bisp\b", p.value)


def family(p):
    """Plugs of one series and pitch, whatever their number of pins: JST_PH 2.00 mm."""
    m = re.search(r"(JST_[A-Z]+).*?_P([\d.]+)mm", p.footprint)
    return m and m.groups()


def cases(b, c):
    feeds, out = supplies(b), []
    tag = lambda net: net.removesuffix("_IN")
    say = lambda on: ", ".join(f"{tag(net)} {on[net]:g} V" if net in on else f"no {tag(net)}" for _, net, _, _ in feeds)
    all_hi = {net: hi for _, net, _, hi in feeds}
    slide = any("3" in p.pins for p in b.parts.values() if p.ref.startswith("SW"))
    for k, off in itertools.product(range(1, len(feeds) + 1), (False, True) if slide else (False,)):
        for some in itertools.combinations(feeds, k):
            for i, end in enumerate(("lowest", "highest")):
                on = {net: (lo, hi)[i] for _, net, lo, hi in some}
                for running in (False, True) if not off else (False,):
                    for nudge in ((-1e-6, 1e-6) if not running else (0.0,)):
                        out.append(Case(f"{say(on)}, {'switched off' if off else 'running' if running else 'in reset'}", "normal", on, running=running, off=off, nudge=nudge, load=1.0 if running else 0.2, group="Power, every combination"))
    for _, net, _, hi in feeds:
        out.append(Case(f"live cable plugged into {tag(net)}, {hi:g} V", "plug", {net: hi}, running=False, group="A live cable is plugged in"))
    lows = {net: lo for _, net, lo, _ in feeds}
    for p in b.parts.values():
        if p.ref.startswith("SW") and "3" not in p.pins:
            out.append(Case(f"{p.value} pressed", "button", lows, pressed=p.ref, running=False, group="Buttons"))
        if p.ref.startswith("SW") and "3" in p.pins and not (c.card.get(p.ref) or {}).get("breaks_first"):          # unless its sheet promises to open first
            out.append(Case(f"{p.value} lever on its way, all contacts bridged", "accident", all_hi, lever=p.ref, group="A slide switch is moved"))
    for p, net, _, hi in feeds:
        if wired(p) or "BarrelJack" in p.footprint:          # some round plugs have the minus in the middle
            others = {n: h for _, n, _, h in feeds if n != net}
            for on in [{}] + ([others] if others else []):
                out.append(Case(f"{tag(net)} connected the wrong way round" + (", " + ", ".join(f"{tag(n)} {h:g} V" for n, h in on.items()) if on else ""), "accident", {**on, net: -hi}, group="Reversed supply"))
        for other in catalogue_others(c, p):                 # adapters with another voltage and the same plug
            if not lows[net] - 0.5 <= other <= hi * 1.05:
                rest = {n: h for _, n, _, h in feeds if n != net}
                for on in [{}] + ([rest] if rest else []):
                    out.append(Case(f"a source of {other:g} V on the {tag(net)} connector" + (", " + ", ".join(f"{tag(n)} {h:g} V" for n, h in on.items()) if on else ""), "accident", {**on, net: other}, group="A source of another voltage"))
                    if other > hi:
                        out.append(Case(f"a source of {other:g} V on the {tag(net)} connector, the wrong way round" + (", " + ", ".join(f"{tag(n)} {h:g} V" for n, h in on.items()) if on else ""), "accident", {**on, net: -other}, group="A source of another voltage"))
    for p, net, _, hi in feeds:                              # the plug of a supply, pushed into a wider socket of the same series
        two = [k for k in p.pins if k.isdigit()]
        for j in (j for j in b.parts.values() if len(two) == 2 and j is not p and j.ref[0] == "J" and family(p) and family(j) == family(p)):
            pins = sorted((k for k in j.pins if k.isdigit()), key=int)
            plus = 0 if p.pins[min(two, key=int)] == net else 1
            for pair in zip(pins, pins[1:]):
                x, y = j.pins[pair[plus]], j.pins[pair[1 - plus]]
                for on in [{}] + ([{n: h for _, n, _, h in feeds if n != net}] if len(feeds) > 1 else []):
                    out.append(Case(f"the {tag(net)} plug in the {j.value} socket, on {j.labels.get(pair[0], pair[0])} and {j.labels.get(pair[1], pair[1])}" + (", " + ", ".join(f"{tag(n)} {h:g} V" for n, h in on.items()) if on else ""),
                                    "accident", on, cells=((x, y, hi),), running=bool(on), group="A supply in the wrong socket"))
    top = max([hi for p, _, _, hi in feeds if wired(p)] + [12.0])
    for p, net, _, hi in feeds:                              # wires that end in screws fit into every terminal of the board, either way round
        for j in (j for j in b.parts.values() if screw(p) and screw(j) and j is not p and j.assemble != "none"):
            pins = sorted((k for k in j.pins if k.isdigit()), key=int)
            for one, two in zip(pins, pins[1:]):
                for x, y in ((one, two), (two, one)):
                    for on in [{}] + ([{n: h for _, n, _, h in feeds if n != net}] if len(feeds) > 1 else []):
                        out.append(Case(f"the {tag(net)} wires in the {j.value} terminal, + on {j.labels.get(x, x)} and - on {j.labels.get(y, y)}" + (", " + ", ".join(f"{tag(n)} {h:g} V" for n, h in on.items()) if on else ""),
                                        "accident", on, cells=((j.pins[x], j.pins[y], hi),), running=bool(on), group="A supply in the wrong terminal"))
    for q, how in c.loads:                                   # what the board is for: each load runs at the lowest supply, and stops at the highest
        low, group = {net: lo for _, net, lo, _ in feeds}, f"{q['at']} does its work"
        if how != "bridge" and (drive := c.drive(q, how)):
            up = 0.97 * min((b.nets[c.net(r, k["supply"])].v[0] for r, k in c.card.items() if k and k["model"] == "mcu"), default=3.2)         # a pin that has nothing to drive but a gate
            out.append(Case(f"{q['at']} switched on, {say(low)}", "normal", low, wires=((drive, up),), works=q["at"], group=group))
            if q["start"] > q["amps"]:
                out.append(Case(f"{q['at']} is blocked and draws {q['start']:g} A for hours", "accident", all_hi, wires=((drive, up),), jam=q["at"], group=group))
            if how == "high":
                out.append(Case(f"the plus wire of {q['at']} touches ground, or its two wires each other, while it is on", "accident", all_hi, wires=((drive, up),), ties=((q["plus"], "GND"),), touch=q["at"], group=group))
            if q.get("coil"):
                out.append(Case(f"{q['at']} has just been switched off", "accident", all_hi, wires=((drive, 0.0),), kick=q["at"], group=group))
        elif how == "bridge" and (one := c.leg(c.behind.get(q["plus"], q["plus"]))) and (two := c.leg(c.behind.get(q["minus"], q["minus"]))):
            up = 0.97 * min((b.nets[c.net(r, k["supply"])].v[0] for r, k in c.card.items() if k and k["model"] == "mcu"), default=3.2)
            still = [(g, 0.0) for ref, k in c.card.items() if k and k["model"] == "driver" for ch in k["channels"] if (g := b.parts[ref].pins.get(str(ch["in"])))]
            for way, (x, y) in (("forward", (one, two)), ("backward", (two, one))):
                on = {x[0], y[1]}
                out.append(Case(f"{q['at']} runs {way}, {say(low)}", "normal", low, works=q["at"], wires=tuple({**dict(still), **{g: up for g in on}}.items()), group=group))
        elif how == "bridge":
            for way, (x, y) in (("forward", ("high", "low")), ("backward", ("low", "high"))):
                out.append(Case(f"{q['at']} runs {way}, {say(low)}", "normal", low, works=q["at"], drive={c.behind.get(q["plus"], q["plus"]): x, c.behind.get(q["minus"], q["minus"]): y}, group=group))
    driven = {net for ref, card_ in c.card.items() if card_ and card_["model"] == "bridge" for names, net in c.names[ref] if fnmatch.fnmatchcase(names[0], card_["outputs"]["pins"])}
    behind = c.behind
    for p in (p for p in b.parts.values() if wired(p)):
        nets = [(q, net) for q, net in p.pins.items() if b.nets[net].kind != "ground"]
        name = lambda q: f"{p.value} {p.labels.get(q, q)}"
        own = max([(b.nets[net].work or b.nets[net].v)[1] for _, net in nets if b.nets[net].kind == "power"] + [0])
        signals = [(q, net) for q, net in nets if b.nets[net].kind not in ("power", "switch")]
        foreign = screw(p) or any(b.nets[net].source and b.nets[net].source[0] == p.ref for _, net in nets)          # else its only supply is this board
        for on, how in ((all_hi, "powered"), ({}, "without power"))[:2 if foreign else 1]:
            for q, net in signals:
                volts = max(top, b.nets[net].v[1]) if screw(p) else own
                for v in dict.fromkeys((volts, 0.0)):
                    if v or on:
                        for shut in (False, True) if c.jumped(net) else (False,):
                            out.append(Case(f"{v:g} V on {name(q)}, {how}" + (", termination on" if shut else ""), "accident", on, wires=((net, v),), jumpers=shut, group=f"Wrong wire on {p.value}"))
            for (q, x), (r, y) in itertools.permutations(signals, 2):
                volts = max(top, b.nets[x].v[1]) if screw(p) else own
                if volts:
                    out.append(Case(f"{volts:g} V on {name(q)}, ground on {name(r)}, {how}", "accident", on, wires=((x, volts), (y, 0.0)), jumpers=True, group=f"Wrong wire on {p.value}"))
        for q, net in nets:
            if b.nets[net].kind == "power" and net not in all_hi:
                out.append(Case(f"{name(q)} shorted to ground", "accident", all_hi, wires=((net, 0.0),), group=f"Short on {p.value}"))
        outs = [(q, net, behind.get(net, net)) for q, net in nets if behind.get(net, net) in driven]
        for q, net, o in outs:
            out.append(Case(f"{name(q)} touches ground while it is driven", "short", all_hi, wires=((net, 0.0),), drive={o: "high"}, group=f"Shorted {p.value}"))
            for feed, net_, _, hi in feeds:                  # and the plus of the battery beside it: this current enters at the output, and passes nothing that looks at the supply
                if wired(feed) or "BarrelJack" in feed.footprint:
                    out.append(Case(f"{name(q)} touches the plus of {tag(net_)} while it is driven low", "short", all_hi, wires=((net, hi),), drive={o: "low"}, group=f"Shorted {p.value}"))
        for (q, x, o1), (r, y, o2) in itertools.combinations(outs, 2):
            out.append(Case(f"{name(q)} touches {p.labels.get(r, r)}", "short", all_hi, ties=((x, y),), drive={o1: "high", o2: "low"}, group=f"Shorted {p.value}"))
    return out


def _behind_fuses(b):
    out = {}
    for p in b.parts.values():
        if p.ref[0] == "F" and not p.ref.startswith("FB"):
            x, y = p.pins["1"], p.pins["2"]
            out[y] = x
    return out


# --- verdicts ----------------------------------------------------------------------------------------------------------------------

@dataclass
class Row:
    case: Case
    what: str
    value: float
    limit: float
    unit: str
    ok: bool
    use: float                               # share of the limit that is used, for the closest calls


def ringing(b, c, case, v):
    """The highest voltage while the cable rings, against every limit that is a plain number."""
    rows = []
    for p in b.parts.values():
        k = c.card[p.ref]
        for names, net in c.names[p.ref] if k else []:
            q = match(names[0], k.get("abs", {}))
            if q and isinstance(q[1], (int, float)) and b.nets[net].kind != "ground":
                rows.append(Row(case, f"{p.value} pin {names[0]} while the plug rings", v[net], float(q[1]), "V", v[net] <= q[1], v[net] / q[1]))
    return rows


def judge(b, c, case, v):
    """Everything this situation does to the parts."""
    rows = []
    volt = lambda ref, pin: v[b.parts[ref].pins[pin]]
    def add(what, value, limit, unit, ok, use=None):
        rows.append(Row(case, what, value, limit, unit, ok, abs(value / limit) if use is None and limit else use or 0.0))
    accident = case.kind in ("accident", "short")
    on = lambda ref, k: k.get("supply") is None or (net := c.net(ref, k["supply"])) is None or v[net] >= (match(k["supply"], k.get("run", {})) or [2.0])[0] * 0.97
    for p in b.parts.values():
        k, kind = c.card[p.ref], p.ref[0]
        if p.assemble == "none":
            continue
        if kind == "R":
            w = (volt(p.ref, "1") - volt(p.ref, "2")) ** 2 / number(p.value)
            rating = c.cat[p.ref].get("watts") or WATTS[size(p)]
            add(f"{p.ref} ({p.value}) heat", w, rating, "W", w <= rating)
        if kind == "C" and p.volts:
            x = volt(p.ref, "1") - volt(p.ref, "2")
            add(f"{p.ref} ({p.value}) voltage", x, p.volts, "V", abs(x) <= p.volts and (p.symbol != "Device:C_Polarized" or x > -1))
        if not k:
            continue
        m = k["model"]
        for names, net in c.names[p.ref]:
            lims = [q for q in (match(name, k.get("abs", {})) for name in names) if q]
            if lims and b.nets[net].kind != "ground":
                lo, hi = max(c.level(p.ref, q[0], v) for q in lims), min(c.level(p.ref, q[1], v) for q in lims)
                x = v[net]
                where = names[0] if len(names) == 1 else net
                add(f"{p.value} pin {where}", x, hi if x >= 0 else lo, "V", lo - 0.02 <= x <= hi + 0.02, max(x / hi if hi > 0 and x > 0 else 0, x / lo if lo < 0 and x < 0 else 0))
            if not accident and len(names) == 1 and (q := match(names[0], k.get("run", {}))) and b.nets[net].kind == "power" and v[net] > 0.3 * q[0]:
                add(f"{p.value} supply {names[0]}", v[net], q[1] if v[net] > q[0] else q[0], "V", q[0] * 0.98 <= v[net] <= q[1] * 1.001, 0)
            if case.kind == "normal" and not case.running and len(names) == 1 and (q := match(names[0], k.get("quiet", {}))) and on(p.ref, k):
                lim = c.level(p.ref, q[1], v)
                add(f"{p.value} pin {names[0]} must be {q[0]} while nobody drives it", v[net], lim, "V", v[net] >= lim if q[0] == "high" else v[net] <= lim, 0)
        if m in ("schottky", "led", "zener", "tvs"):
            x = v[p.pins["2"]] - v[p.pins["1"]]
            amps = c.current(p, v)
            if m in ("zener", "tvs"):
                add(f"{p.ref} ({p.value}) heat", abs(x) * amps, k["watts"], "W", abs(x) * amps <= k["watts"])
            else:
                add(f"{p.ref} ({p.value}) current", amps, k["amps"], "A", amps <= k["amps"])
        if m in ("tvs2", "array", "series pair", "common cathode"):
            w = c.heat(p, v)
            limit = k.get("watts") or k["amps"] * 0.6
            add(f"{p.ref} ({p.value}) heat", w, limit, "W", w <= limit)
        if m in ("pmos", "nmos"):
            q = {x.name: v[p.pins[x.number]] for x in p.sym.pins if x.number in p.pins}
            add(f"{p.ref} ({p.value}) gate", q["G"] - q["S"], k["vgs"], "V", abs(q["G"] - q["S"]) <= k["vgs"])
            add(f"{p.ref} ({p.value}) drain to source", q["D"] - q["S"], k["vds"], "V", abs(q["D"] - q["S"]) <= k["vds"])
            if case.works and "on" in k and c.told(p, case):
                add(f"{p.ref} ({p.value}) gate, to be surely on", q["G"] - q["S"], k["on"], "V", q["G"] - q["S"] >= k["on"], 0)
            w = abs(q["D"] - q["S"]) * c.current(p, v)
            add(f"{p.ref} ({p.value}) heat", w, k["watts"], "W", w <= k["watts"])
        if m in ("pnp", "npn") and "vebo" in k:
            q = {x.name: v[p.pins[x.number]] for x in p.sym.pins if x.number in p.pins}
            back = (q["B"] - q["E"]) * (1 if m == "pnp" else -1)
            add(f"{p.ref} ({p.value}) base to emitter, backwards", back, k["vebo"], "V", back <= k["vebo"])
        if m == "opto":
            for i, (a, z, col, em) in enumerate(k["channels"]):
                if all(str(q) in p.pins for q in (a, z, col, em)):
                    lamp, ce = abs(v[""].get(f"vd{p.ref}o{i}#branch".lower(), 0.0)), volt(p.ref, str(col)) - volt(p.ref, str(em))
                    add(f"{p.ref} ({p.value}) lamp", lamp, k["amps"], "A", lamp <= k["amps"])
                    add(f"{p.ref} ({p.value}) collector to emitter", ce, k["vce"], "V", -5 <= ce <= k["vce"])
                    if "vr" in k:
                        back = volt(p.ref, str(z)) - volt(p.ref, str(a))
                        add(f"{p.ref} ({p.value}) lamp, backwards", back, k["vr"], "V", back <= k["vr"])
        if m == "relay":
            x = abs(volt(p.ref, str(k["coil"]["pins"][0])) - volt(p.ref, str(k["coil"]["pins"][1])))
            add(f"{p.ref} ({p.value}) coil", x, k["coil"]["most"], "V", x <= k["coil"]["most"])
        if m == "button" and case.pressed == p.ref:
            i = abs(v[p.pins["1"]] - v[p.pins["2"]]) / 0.1 * 1000
            wet = c.cat[p.ref].get("wet", 1.0)
            add(f"{p.value} contact current", i, wet, "mA", i >= wet, 0)
        if m == "fuse" and p.ref not in case.open:
            i, rating = c.current(p, v), c.rating(p)
            if not accident:
                add(f"{p.ref} ({p.value}) current", i, rating, "A", i <= rating)
        if m == "socket":
            for pin, limit in k["idle"].items():
                net = c.net(p.ref, pin)
                if net not in case.feeds and not accident:
                    add(f"{p.value} {pin} while nothing is plugged in", v[net], limit, "V", v[net] < limit)
    for q, how in c.loads if case.kind == "normal" else []:
        got, full = abs(v[q["plus"]] - v[q["minus"]]), c.nominal(q)
        if case.works == q["at"]:
            need = q.get("least", 0.85 * full)
            at = next((c.net(r, k["supply"]) for r, k in c.card.items() if how == "bridge" and k and k["model"] == "bridge" and c.behind.get(q["plus"], q["plus"]) in {x for _, x in c.names[r]}), None) or (
                c.net(h.ref, "IN") if (h := c.highside(q["plus"])) else q["plus"])
            add(f"{q['at']} gets", got, need, "V", got >= need, (v[at] - got) / max(v[at] - need, 0.01))          # how much of the voltage that may be lost on the way is lost
        elif how != "bridge" and not case.running and not case.works:
            add(f"{q['at']} is off while nobody drives it, but gets", got, 0.05 * full, "V", got <= 0.05 * full, got / full)
    if case.touch or case.jam:                               # a source that gives up takes the gates of its own protection with it
        for i, net in enumerate(case.feeds):
            z = next((z for z in b.outside if needs.kind(b, z) == "supply" and net in b.parts[z["ref"]].pins.values() and z.get("amps")), None)
            if z:
                i_ = abs(v[""].get(f"vfeed{i}#branch", 0.0))
                add(f"{z['at']} gives", i_, z["amps"], "A", i_ <= z["amps"])
    if not accident:
        for n in b.nets.values():                          # a rail is up, or it is down
            if n.kind == "power" and n.source and n.name not in {x for _, x, _, _ in supplies(b)}:
                lo, hi = n.work or n.v
                x = v[n.name]
                if case.off and x < 0.3:
                    continue
                add(f"rail {n.name}", x, hi if x > lo else lo, "V", x <= hi * 1.02 + 0.05 and (len(case.feeds) < len(supplies(b)) or x >= lo * 0.95 - 0.05), 0)
        if case.kind == "normal" and case.running and not case.off and 0 < len(case.feeds) < len(supplies(b)):          # a diode that is missing leaves the board dark on one of its supplies, and well on both
            for ref, k in c.card.items():
                net = c.net(ref, k["supply"]) if k and k["model"] == "mcu" else None
                if net:
                    need = (match(k["supply"], k.get("run", {})) or [2.0])[0]
                    add(f"{b.parts[ref].value} wakes up on one supply alone", v[net], need, "V", v[net] >= need * 0.98, 0)
    return rows


# --- what the datasheets ask for -----------------------------------------------------------------------------------------------------

@dataclass
class Demand:
    ref: str
    part: str
    id: str
    text: str
    ok: bool
    how: str


def asks(b, c=None):
    """Every demand of every card, and how this circuit meets it."""
    c = c or Circuit(b)
    out = []
    for p in b.parts.values():
        for q in (c.card[p.ref] or {}).get("asks", []) if p.assemble != "none" else []:
            if "when" in q and not any(s.ref.startswith("SW") and c.net(p.ref, q["when"]) in s.pins.values() for s in b.parts.values()):
                continue                                    # only matters with a button there
            told = b.answers.get((p.mpn, q["id"])) or b.answers.get((p.ref, q["id"]))
            good, how = (True, told) if told else _met(b, c, p, q)
            out.append(Demand(p.ref, p.mpn, q["id"], q["text"], good, how))
    return out


def _met(b, c, p, q):
    res = [r for r in b.parts.values() if re.match(r"R\d", r.ref)]
    other = lambda r, net: next((x for x in r.pins.values() if x != net), net)
    if "between" in q or "rail" in q:
        x, y = (c.net(p.ref, k) for k in (q["between"]["pins"] if "between" in q else (q["rail"]["pin"], q["rail"]["to"])))
        if "rail" in q:
            return x == y, f"on {x}"
        have = sum(number(k.value) for k in b.parts.values() if re.match(r"C\d", k.ref) and set(k.pins.values()) == {x, y})
        return have >= number(q["between"]["min"]) * 0.99, f"{have * 1e9:.3g} nF from {x} to {y}"
    if "cap" in q:
        net = c.rail_of(p) if q["cap"]["pin"] == "output" else c.net(p.ref, q["cap"]["pin"])
        there = [k for k in b.parts.values() if re.match(r"C\d", k.ref) and k.assemble != "none" and net in k.pins.values() and set(k.pins.values()) - {net} <= b.grounds]
        near = [k for k in there if k.group == p.group or any(z.ref == p.ref for z in k.near)]          # what stands at the other end of the board is of no use here
        have, all_ = sum(number(k.value) for k in near), sum(number(k.value) for k in there)
        return number(q["cap"]["min"]) * 0.99 <= have and (all_ if b.nets[net].kind != "power" else have) <= number(q["cap"].get("max", "1")) * 1.01, f"{have * 1e6:.3g} uF beside it on {net}"
    if "res" in q:
        w = q["res"]
        net = c.net(p.ref, w["pin"])
        hit = [r for r in res if net in r.pins.values() and w["lo"] <= number(r.value) <= w["hi"] and ("to" not in w or other(r, net) == w["to"])]
        return bool(hit), f"{hit[0].ref} = {hit[0].value}" if hit else f"nothing suitable on {net or w['pin']}"
    if "tied" in q or "settled" in q:
        pin = (q.get("tied") or q["settled"])["pin"]
        net = c.net(p.ref, pin)
        if net is None:
            return "settled" in q, "left open, the pull-up inside holds it" if "settled" in q else f"{pin} is not connected"
        rails = {n.name for n in b.nets.values() if n.kind in ("power", "ground")}
        hit = [r for r in res if net in r.pins.values() and other(r, net) in rails]
        return net in rails or bool(hit), f"on {net}" if net in rails else f"{hit[0].ref} holds it" if hit else f"on {net}, which nothing holds"
    if "calc" in q:
        hit = [k for k in b.calcs if q["calc"].lower() in k.title.lower()]
        return bool(hit) and all(k.verdict != "fail" for k in hit), f"{hit[0].title}: {hit[0].value:.4g} {hit[0].unit}" if hit else f"no calculation about \"{q['calc']}\""
    if "crystal" in q:
        w = q["crystal"]
        nets = {c.net(p.ref, x) for x in w["pins"]}
        nets |= {other(r, n) for n in tuple(nets) for r in res if n in r.pins.values() and number(r.value) < 5000}
        y = next((k for k in b.parts.values() if k.ref[0] == "Y" and set(k.pins.values()) & nets), None)
        if not y:
            return False, "no crystal found"
        k = c.cat[y.ref]
        return k["esr"] <= w["esr"] and k["cl"] <= w["cl"], f"{y.ref}: {k['esr']:g} ohm, {k['cl']:g} pF"
    if "switch" in q:
        x, y = (c.net(p.ref, k) for k in q["switch"])
        links = [set(k.pins.values()) for k in b.parts.values() if k.ref.startswith("JP")]
        for r in res:
            if number(r.value) < 1000 and (x in r.pins.values() or y in r.pins.values()):
                near, far = (x, y) if x in r.pins.values() else (y, x)
                if other(r, near) == far:
                    return False, f"{r.ref} is soldered across {x} and {y}"
                if {other(r, near), far} in links:
                    return True, f"{r.ref} behind a jumper"
        return True, "no resistor across the bus"
    if "clamp" in q:
        nets = {c.net(p.ref, k) for k in q["clamp"]}
        hit = [d for d in b.parts.values() if (k := c.card[d.ref]) and k["model"] in ("tvs", "tvs2") and set(d.pins.values()) & nets]
        return nets <= {n for d in hit for n in d.pins.values()}, f"{hit[0].ref} ({hit[0].value})" if hit else "no clamp on the bus"
    return False, "the block has to say how: b.answer()"


# --- the whole afternoon at the bench ------------------------------------------------------------------------------------------------

@dataclass
class Report:
    rows: list
    asks: list
    known: list                              # (situation, why) limits that the design declares openly
    cards: list                              # parts that need a card and have none
    cases: list
    failed: list                             # situations that could not be solved
    blown: dict                              # case name -> fuses that open

    @property
    def bad(self):
        return [r for r in self.rows if not r.ok]

    @property
    def ok(self):
        return not (self.bad or self.failed or self.cards or any(not d.ok for d in self.asks))

    def checks(self):
        """One verdict per kind of situation, with its closest call, and one per demand."""
        out, groups = [], {}
        usual = {r.what: r.value for r in self.rows if r.case.kind == "normal" and r.case.running}
        for r in self.rows:
            groups.setdefault(r.case.group, []).append(r)
        for name, rows in groups.items():
            bad, n = [r for r in rows if not r.ok], len({r.case.name for r in rows})
            moved = [r for r in rows if r.case.kind in ("normal", "plug", "short") or abs(r.value - usual.get(r.what, 0.0)) > 0.01 * abs(r.limit)]          # what this accident does, not what is always so
            top = max(bad or moved or rows, key=lambda r: r.use)
            out.append(("Bench", name, not bad, f"{n} situation{'s' * (n > 1)}. {'' if bad else 'Closest: '}{top.what}, {top.value:.3g} of {top.limit:.3g} {top.unit}, {top.case.name}", ""))
        for why in dict.fromkeys(w for _, w in self.known):
            out.append(("Bench", "Known limit", True, f"{why} ({'; '.join(dict.fromkeys(n for n, w in self.known if w == why))})", ""))
        out += [("Bench", "Situations that the simulator could solve", not self.failed, "; ".join(f"{c.name}: {e[:80]}" for c, e in self.failed[:4]) or f"all {len(self.cases)}" + (" but the known limits" if self.known else ""), "")]
        out += [("Bench", "A card for every active part", not self.cards, "missing: " + ", ".join(self.cards) if self.cards else "limits, reset states and demands from the datasheets", "")]
        return out + [("Datasheets", f"{d.ref} {d.part}: {d.text}", d.ok, d.how, "") for d in self.asks]

    def lines(self):
        """What is wrong, each thing once, with the situation that shows it best."""
        out = [f"no card for {x}: read its datasheet and add limits and demands to cards.toml" for x in self.cards]
        out += [f"{d.ref} ({d.part}) asks: {d.text}. {d.how}" for d in self.asks if not d.ok]
        worst = {}
        for r in self.bad:
            if r.what not in worst or r.use > worst[r.what].use:
                worst[r.what] = r
        out += [f"{r.what}: {r.value:.4g} of {r.limit:.4g} {r.unit}, with {r.case.name}" for r in worst.values()]
        return out + [f"could not be solved: {c.name}: {e}" for c, e in self.failed]


def run(b, only=None):
    """only: kinds of situations, when nothing else is of interest."""
    from . import habits
    c = Circuit(b)
    todo, rows, failed, blown, known = [x for x in cases(b, c) if not only or x.kind in only], [], [], {}, []
    whole = list(todo)
    while todo:                              # a fuse that opens makes a new situation
        again = []
        for case, v in c.answers(todo):
            if "error" in v:
                why = next((e["why"] for e in b.excused if e["case"] in case.name), None)
                if why:
                    known.append((case.name, why))
                else:
                    failed.append((case, v["error"]))
                continue
            hot = {p.ref: c.current(p, v) for p in b.parts.values() if (k := c.card[p.ref]) and k["model"] == "fuse" and p.ref not in case.open}
            if case.kind == "plug":
                rows += ringing(b, c, case, v)
                continue
            if case.lever and not case.open:                 # it happens at every use, so no fuse may be needed for it
                p = b.parts[case.lever]
                amps, most = abs(v[p.pins["1"]] - v[p.pins["2"]]) / 0.07, c.cat[p.ref]["amps"]
                rows.append(Row(case, f"{p.ref} ({p.value}) carries", amps, most, "A", amps <= most, amps / most))
            burst = [ref for ref, i in hot.items() if i > 2 * c.rating(b.parts[ref])] if case.kind != "normal" else []
            if case.kind == "short":
                ends = bridge(b, c, case, v, hot)
                rows += ends
                if any(r.ok and "limits a short by itself" in r.what for r in ends):
                    burst = []                               # within microseconds, long before a fuse is warm
            if burst:
                blown[case.name] = [*blown.get(case.name, []), *burst]
                again.append(Case(**{**case.__dict__, "open": (*case.open, *burst)}))
            elif case.kind != "short":
                rows += judge(b, c, case, v)
                for i, (net, volts) in enumerate(case.feeds.items()):
                    if volts < 0:                            # what the parts stand, a reversed cell may not
                        amps = abs(v[""].get(f"vfeed{i}#branch", 0.0))
                        rows.append(Row(case, f"Current through a reversed {net}", amps * 1000, 10.0, "mA", amps <= 0.01, amps / 0.01))
        todo = again
    if not only:
        rows += _starts(b, c, failed) + habits.lights(b, c, failed) + habits.measured(b, c, failed)
    bare = [f"{p.ref} ({p.mpn or p.value})" for p in b.parts.values() if needs_card(p) and not c.card[p.ref]]
    for r in rows:
        why = None if r.ok else next((e["why"] for e in b.excused if e["case"] in r.case.name and e["what"] in r.what), None)
        if why:
            r.ok = True
            known.append((r.case.name, why))
    return Report(rows, asks(b, c) + principles(b, c), list(dict.fromkeys(known)), list(dict.fromkeys(bare)), whole, failed, blown)


def principles(b, c):
    """Rules for every circuit, whoever drew it. They look at nets and not at blocks, so they also see what no block of this library has made."""
    from . import habits
    out = habits.demands(b, c)
    chip = {}                                                # net -> the processor pin on it
    for ref, k in c.card.items():
        if k and k["model"] == "mcu":
            for names, net in c.names[ref]:
                if b.nets[net].kind not in ("power", "ground"):
                    chip[net] = f"{b.parts[ref].value}"
    for ch in b.choices:
        for net in ch.nets:
            chip.setdefault(net, b.parts[ch.ref].value)
    clamps = {net for p in b.parts.values() for net in p.pins.values() if p.ref[0] == "D" and "LED" not in p.symbol or "USBLC6" in p.symbol}
    for p in b.parts.values():
        if wired(p):
            for pin, net in p.pins.items():
                if net in chip:
                    name = f"{p.value} {p.labels.get(pin, pin)}"
                    ok = net in clamps or net in b.bare
                    out.append(Demand(p.ref, "every board", "wire", f"nothing goes from a plug straight into a processor: {name}", ok,
                                      b.bare.get(net) or ("a clamp sits on it" if ok else f"it goes straight to {chip[net]}. A resistor of 1 k or a clamp, or b.stands({net!r}, why)")))
    fed, raw = {p.ref for p, _, _, _ in supplies(b)}, set().union(*(needs.behind(b, net) for _, net, _, _ in supplies(b)))
    for p in b.parts.values():                               # a supply that leaves the board has to end its own shorts: no fuse does that before the source gives up
        if p.ref[0] == "J" and not p.ref.startswith("JP") and p.ref not in fed and p.assemble != "none":
            for pin, net in p.pins.items():
                n = b.nets[net]
                if n.kind == "power":
                    ok = net not in raw or net in b.bare
                    out.append(Demand(p.ref, "every board", "limited", f"a short to ground at {p.value} {p.labels.get(pin, pin)} is limited", ok, b.bare.get(net) or (f"a regulator makes {net} and limits it" if ok else
                                      f"{net} comes straight from the source. Use a switch that limits the current, or b.stands({net!r}, why)")))
    legs = {net: leg for net in b.nets if b.nets[net].kind == "switch" and (leg := c.leg(net))}
    for net, (_, _, _, ref) in legs.items():
        k = c.card[ref]
        out.append(Demand(ref, b.parts[ref].mpn, "together", f"the two transistors at {net} are never on at the same time", bool(k.get("interlock")), k.get("interlock") or
                          "this driver does what it is told: its inputs need dead time in hardware, on complementary outputs of one timer. Say so with b.answer(), or take a driver with an interlock"))
        half = c.halves.get(net, {})
        out.append(Demand(ref, b.parts[ref].mpn, "pair", f"both transistors at {net} hang on the same half of the driver", half.get("high") == half.get("low"),
                          f"half {half.get('high')}" if half.get("high") == half.get("low") else f"the upper one on half {half.get('high')}, the lower one on half {half.get('low')}: what keeps the two apart inside the driver no longer works"))
        ends = {g["net"] for g in b.guards}
        out.append(Demand(ref, b.parts[ref].mpn, "short", f"a short at {net} ends before the transistors do", bool(ends), f"{', '.join(sorted(ends))} switches off in time" if ends else
                          "nothing looks at the current. A comparator on the shunt that acts on the timer's break input, as b.guard(net, volts, seconds)"))
    words = lambda t: {w for w in re.split(r"[^A-Z0-9]+", t.upper()) if len(w) > 2}
    for q, how in c.loads:                                   # firmware goes by the names of the pins
        for p in b.parts.values():
            k = c.card[p.ref]
            if k and k["model"] in ("nmos", "pmos") and c.net(p.ref, "D") == q["minus"] and how == "switch":
                ok = bool(k.get("protected")) or q["minus"] in {g["net"] for g in b.guards}
                out.append(Demand(p.ref, p.mpn, "short", f"it survives when the two wires of {q['at']} touch while it is switched on", ok, "it limits the current by itself" if k.get("protected") else "a guard switches it off in time" if ok else
                                  "the fuse is slower than the transistor. A broken one stays on for good. Use one that protects itself, or b.guard()"))
        drive = c.drive(q, how) if how != "bridge" else None
        if drive:
            others = {w for o, _ in c.loads if o["at"] != q["at"] for w in words(o["at"])} - words(q["at"])
            wrong = words(drive) & others
            out.append(Demand(q["ref"], "every board", "name", f"the pin that switches {q['at']} is called after it", not wrong, f"{drive} switches {q['at']}" + (": the firmware would take one for the other" if wrong else "")))
    return out


def _starts(b, c, failed):
    """A start lasts longer than a fast fuse waits, and may need more than a driver gives."""
    rows = []
    for q, how in c.loads:
        case = Case(f"{q['at']} starts with {q['start']:g} A for {q['seconds'] * 1000:g} ms", "normal", {}, group=f"{q['at']} does its work")
        if how != "bridge" and not c.drive(q, how):
            failed.append((case, "no transistor found with which the processor switches it"))
        lead = {n for n in b.parts[q["ref"]].pins.values() if b.nets[n].kind != "ground"}
        entry = {net for p, net, _, _ in supplies(b)}
        for p in (p for p in b.parts.values() if (k := c.card[p.ref]) and k["model"] == "fuse" and set(p.pins.values()) & (lead | entry)):
            own = bool(set(p.pins.values()) & lead)
            t = c.card[p.ref]["i2t"]
            t = t if isinstance(t, float) else t[f"{c.rating(p):g}"]
            rest = 0.0 if own else max(0.0, max(b.nets[n].amps or 0 for n in p.pins.values()) - q["amps"])
            amps = q["start"] + rest
            if amps > 1.35 * c.rating(p):                    # below that no fuse of these series opens within an hour
                rows.append(Row(case, f"{p.ref} ({p.value}) heats by", amps ** 2 * q["seconds"], 0.5 * t, "A2s", amps ** 2 * q["seconds"] <= 0.5 * t, amps ** 2 * q["seconds"] / (0.5 * t)))
    return rows


def bridge(b, c, case, v, hot):
    """A shorted motor lead: the chip limits it itself, or a fuse or a trip has to be faster than its silicon."""
    out = []
    for p in b.parts.values():
        k = c.card[p.ref]
        if not k or k["model"] != "bridge" or case.open:
            continue
        o = k["outputs"]
        for i, (names, net) in enumerate(c.names[p.ref]):
            alone = set(case.drive.values()) == {"low"}
            if net in case.drive and (case.drive[net] == "high" or alone):
                amps = max(0.0, ((v[net] if alone else v[c.net(p.ref, k["supply"])]) - v[""].get(f"b{p.ref}_{i}".lower(), 0.0)) / o["ohm"])
                if o["protected"] or amps <= o["survives"]:
                    out.append(Row(case, f"{p.value} {names[0]} limits a short by itself", min(amps, o["survives"]), o["survives"], "A", True, 0))
                    continue
                ways = []
                for ref, through in hot.items():
                    if through > 0.5 * amps:
                        t = c.card[ref]["i2t"]
                        t = t if isinstance(t, float) else t[f"{c.rating(b.parts[ref]):g}"]
                        ways.append((t / through ** 2, f"{ref} melts"))
                for g in b.guards:
                    if (v[g["net"]] <= g["level"]) if g["falls"] else (v[g["net"]] >= g["level"]):
                        ways.append((g["seconds"], f"{g['net']} {'falls' if g['falls'] else 'rises'}"))
                best = min(ways, default=(math.inf, "nothing ends it"))
                out.append(Row(case, f"{p.value} {names[0]} {'takes' if alone else 'drives'} {amps:.0f} A {'from' if alone else 'into'} it until {best[1]}", best[0] * 1e6, o["seconds"] * 1e6, "us", best[0] <= o["seconds"], best[0] / o["seconds"]))
    return out
