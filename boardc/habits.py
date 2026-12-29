"""What every circuit needs, whoever drew it.

The blocks of the library bring their own arithmetic. A circuit that the designer writes himself had none of it: a diode turned round, a chip without its capacitor and a 47 ohm
pull-up all passed. That made the library the safe choice and not the best one. These rules look at wires and pins, never at blocks, so an own circuit stands under the same eyes.

Each is a demand like those of the cards. Where one does not apply, b.answer("U3", "decouple", "why, in a sentence") says so, and the reviewer reads the reason."""
import itertools
import math
import re

from . import islands, library, mcu
from .bench import REGULATORS, Case, Demand, Row, number, supplies

LIT = 0.3e-3                                                 # A: visible indoors with any LED of today
STRAY = 4e-12                                                # F beside a crystal: pads, tracks and the pin
ROLES = [("SDA", r"(^|_)SDA\d*$"), ("SCL", r"(^|_)SCL\d*$"), ("CANH", r"^CAN_?H$"), ("CANL", r"^CAN_?L$"), ("D+", r"^(D\+|DP|USB_DP|USB_D\+)$"), ("D-", r"^(D-|DM|DN|USB_DM|USB_D-)$"),
         ("SWDIO", r"^SWDIO$"), ("SWCLK", r"^(SWCLK|SWDCLK)$"), ("reset", r"^(NRST|RST|RESET|N?RESET|RUN)$")]
CLASH = [{"SDA", "SCL"}, {"CANH", "CANL"}, {"D+", "D-"}, {"SWDIO", "SWCLK"}, {"SWDIO", "reset"}, {"SWCLK", "reset"}]


def demands(b, c):
    out = []
    for text in islands.problems(b):
        out.append(Demand("", "every board", "isolated", "every separate circuit has its place", False, text))
    for rule in (decoupled, crystals, pulled_up, names_agree, debugger, sources, half_bridges, seen):
        for ref, part, id_, text, ok, how in rule(b, c):
            told = None if ok else b.answers.get((ref, id_)) or b.answers.get((part, id_))
            out.append(Demand(ref, part, id_, text, ok or bool(told), told or how))
    return out


def _chips(b):
    return [p for p in b.parts.values() if re.match(r"U\d", p.ref) and p.assemble != "none"]


def _caps(b, net):
    return [q for q in b.parts.values() if re.match(r"C\d", q.ref) and q.assemble != "none" and net in q.pins.values() and set(q.pins.values()) - {net} <= b.grounds and len(set(q.pins.values())) == 2]


# --- capacitors --------------------------------------------------------------------------------------------------------------------

def decoupled(b, c):
    """A chip takes its current in nanoseconds, and only a capacitor beside the pin is fast enough. near= says which pin a capacitor serves, so the layout is held to it, too."""
    for p in _chips(b):
        k = c.card[p.ref] or {}
        if k.get("model") in (*REGULATORS, "array", "trip"):     # a regulator's card asks for its own, by the microfarad
            continue
        by = {}
        for q in p.sym.pins:
            net = p.pins.get(q.number)
            if net and library.feeds(q) and b.nets[net].kind == "power":
                by.setdefault(net, []).append(q)
        for net, pins in by.items():
            caps = [x for x in _caps(b, net) if number(x.value) >= 47e-9]
            mine = [n.other for x in caps for n in x.near if n.ref == p.ref]
            left = list(pins)
            for other in mine:                               # by number, else one of the pins with that name
                hit = next((q for q in left if q.number == other), None) or next((q for q in left if q.name == other or other == "@" + net), None)
                if hit:
                    left.remove(hit)
            need = len(pins) if k.get("model") == "mcu" else 1
            short = max(0, len(left) - (len(pins) - need))
            why = f"{len(mine)} beside {len(pins)} pin{'s' * (len(pins) > 1)}" if not short else (
                f"nothing between {net} and GND" if not caps else f"{', '.join(x.ref for x in caps[:4])} are on {net}, and {len(mine)} of them stand{'s' * (len(mine) == 1)} at this chip") + (
                f". Give it 100 nF with near=at(u, \"{pins[0].name}\", 2.5, 8)" + (", one for each pin" if need > 1 else ""))
            yield p.ref, p.mpn or p.value, "decouple", f"a capacitor of its own at {net}", not short, why


def crystals(b, c):
    """A crystal runs at its frequency, and starts at all, only with the load that it was cut for."""
    for y in b.parts.values():
        if not re.match(r"[XY]\d", y.ref) or y.assemble == "none" or any(re.match(r"(?i)v[cd]d|out|v\+", q.name) for q in y.sym.pins):
            continue
        cl = c.cat[y.ref].get("cl")
        ends = [n for n in dict.fromkeys(y.pins.values()) if b.nets[n].kind != "ground"]
        load = [sum(number(q.value) for q in _caps(b, n)) for n in ends]
        text = "its two capacitors give the load that it was cut for"
        if not cl:
            yield y.ref, y.mpn or y.value, "load", text, False, "nobody has said which load that is: cl = ... and esr = ... in its entry in parts.toml, from its datasheet"
            continue
        got = (load[0] * load[1] / (load[0] + load[1]) if len(load) == 2 and all(load) else 0.0) + STRAY
        yield y.ref, y.mpn or y.value, "load", text, abs(got * 1e12 - cl) <= max(1.6, 0.16 * cl), f"{got * 1e12:.3g} pF with {STRAY * 1e12:g} pF of stray capacitance, for {cl:g} pF"


# --- wires that need something ---------------------------------------------------------------------------------------------------------

def _roles(b, c):
    """{net: {role: who says so}}. From the names of pins, from printed labels, and from what a processor pin is asked to do."""
    out = {}

    def tell(net, name, who):
        name = re.sub(r"~|\{|\}", "", str(name)).upper()
        for role, pat in ROLES:
            if re.search(pat, name):
                out.setdefault(net, {}).setdefault(role, who)
    for p in b.parts.values():
        words = set(p.labels.values())
        port = p.ref[0] == "J" and {"DIO", "CLK"} <= words
        for q in p.sym.pins:
            if net := p.pins.get(q.number):
                label = p.labels.get(q.number)
                tell(net, {"DIO": "SWDIO", "CLK": "SWCLK"}.get(label, label) if port else label or q.name, f"{p.ref} {label or q.name}")
                if (c.card[p.ref] or {}).get("model") == "mcu" and q.name:
                    tell(net, q.name, f"{p.ref} {q.name}")
    for ch in b.choices:
        for i, net in enumerate(ch.nets):
            said = {o[2][min(i, len(o[2]) - 1)] for o in ch.options}
            for role, pat in ROLES:
                if said and all(re.search(pat, s.upper()) for s in said):
                    out.setdefault(net, {}).setdefault(role, f"{ch.ref} {sorted(said)[0]}")
    return out


def names_agree(b, c):
    """SDA on SCL is a wire like any other for KiCad."""
    for net, says in _roles(b, c).items():
        if b.nets[net].kind in ("power", "ground"):
            continue
        both = next((pair for pair in CLASH if pair <= set(says)), None)
        who = sorted(says[r] for r in both or says)
        yield who[0].split()[0], "every board", "names", f"the names of the pins on {net} agree", not both, " meets ".join(who) if both else f"it is {' and '.join(says)} everywhere"


def debugger(b, c):
    """The two wires of the debugger reach the two pins that listen to it."""
    for p in b.parts.values():
        if p.ref[0] != "J" or not {"DIO", "CLK"} <= set(p.labels.values()):
            continue
        for q, label in p.labels.items():
            want = {"DIO": "SWDIO", "CLK": "SWCLK|SWDCLK"}.get(label)
            net = p.pins.get(q)
            if not want or not net:
                continue
            chips = [(u, s) for u in b.parts.values() if (c.card[u.ref] or {}).get("model") == "mcu" for s in u.sym.pins if u.pins.get(s.number) == net]
            can = [f"{u.ref} {s.name}" for u, s in chips if re.search(want, " ".join([s.name, *map(str, s.alternates), *mcu.functions(u.sym.lib_id, s)]))]
            yield p.ref, "every board", "debug", f"{p.value} {label} reaches the pin that listens to it", bool(can), can[0] if can else f"it ends at {', '.join(f'{u.ref} {s.name}' for u, s in chips) or 'no processor'}"


def pulled_up(b, c):
    """I2C chips only pull down. Without a resistor the bus never rises, with a small one nobody can pull it down, with a large one it is too slow."""
    for net, says in _roles(b, c).items():
        if not {"SDA", "SCL"} & set(says) or b.nets[net].kind in ("power", "ground"):
            continue
        ohms, volts = [], 3.3
        for r in b.parts.values():
            if re.match(r"R\d", r.ref) and r.assemble != "none" and net in r.pins.values():
                far = next((n for n in r.pins.values() if n != net), net)
                if b.nets[far].kind == "power":
                    ohms.append(number(r.value))
                    volts = b.nets[far].v[1]
        got = 1 / sum(1 / x for x in ohms) if ohms else 0.0
        low, high = (volts - 0.4) / 3e-3, 1000e-9 / (0.8473 * 100e-12)
        yield says.get("SDA", says.get("SCL")).split()[0], "every board", "pull-up", f"{net} has a pull-up that suits it", low * 0.98 <= got <= high, (
            f"{got:.4g} ohm" if ohms else "none") + f", for {low:.0f} to {high:.0f} ohm: 3 mA to pull down, and 1 us to rise with 100 pF (NXP UM10204, table 9 and 10)"


# --- where the figures come from -----------------------------------------------------------------------------------------------------

def sources(b, c):
    """A limit from memory is no limit. The simulator believes every card, so the card has to say on which page it stands."""
    from .sheets import figures, pages
    had = set()
    for p in b.parts.values():
        k = c.card[p.ref]
        if not k or p.assemble == "none" or (p.mpn or p.value) in had:
            continue
        had.add(p.mpn or p.value)
        name = p.mpn or p.value
        if k.get("draft"):
            yield p.ref, name, "source", "somebody has compared its card with the datasheet", False, "it is a draft that a machine read out of the PDF. Compare every line with the page it names, then remove draft = true"
        elif any(True for _ in figures(k)) and not pages(k.get("doc", "")):
            yield p.ref, name, "source", "its card names the pages of its figures", False, f"doc = \"{k.get('doc', '')}\" names no page. A figure from memory passes every simulation"
    for p in b.parts.values():
        e = c.cat[p.ref]
        name = p.mpn or p.value
        told = [x for x in ("amps", "theta", "watts", "rds", "vf", "gm", "gm_crit_max", "esr", "cl", "vout", "clamp") if x in e]
        if told and e.get("seen") == "memory" and (name, "e") not in had:
            had.add((name, "e"))
            yield p.ref, name, "figures", "the figures of its entry in parts.toml come from a page", False, f"{', '.join(told)}: seen = \"memory\". Read them in the datasheet and write seen = \"p. 5 and 12\""


# --- does it light? -----------------------------------------------------------------------------------------------------------------

def _drivers(b, c, p):
    """Signals of a chip that reach this LED through resistors and transistors."""
    chip = {net for u in _chips(b) for net in u.pins.values() if b.nets[net].kind not in ("power", "ground")} | {n for ch in b.choices for n in ch.nets}
    seen, todo, out = set(), [(n, 0) for n in p.pins.values()], []
    while todo:
        net, d = todo.pop(0)
        if net in seen or b.nets[net].kind in ("power", "ground"):
            continue
        seen.add(net)
        if net in chip:
            out.append(net)
            continue
        if d < 3:
            for q in b.parts.values():
                if q.ref != p.ref and re.match(r"(R|Q|JP)\d", q.ref) and net in q.pins.values():
                    todo += [(n, d + 1) for n in q.pins.values()]
    return out[:3]


def half_bridges(b, c):
    """Two transistors, a gate driver, and what the maker of every such driver asks for in his application notes. The bench sees switches: whether they switch in time is arithmetic."""
    out = []
    legs = {net: leg for net in b.nets if b.nets[net].kind == "switch" and (leg := c.leg(net))}
    res = lambda x, y: next((number(r.value) for r in b.parts.values() if re.match(r"R\d", r.ref) and set(r.pins.values()) == {x, y}), None)
    ends = {g["net"]: g for g in b.guards}

    def add(ref, id_, text, ok, how):
        out.append((ref, b.parts[ref].mpn, id_, text, ok, how))
    for ref, k in c.card.items():
        if not k or k["model"] != "driver":
            continue
        pins, mine = b.parts[ref].pins, [half for net in legs for half in c.halves[net].values() if half["driver"] == ref]
        lost = [str(ch["out"]) for ch in k["channels"] if str(ch["out"]) in pins and not any(h["out"] == ch["out"] for h in mine)]
        add(ref, "used", "every output that is wired drives one of two transistors", not lost, f"{', '.join(pins[n] for n in lost)}: no half bridge was found there" if lost else f"{len(mine)} transistors")
    for net, (up, down, rail, ref) in legs.items():
        k, half = c.card[ref], c.halves[net]
        hi, lo = half["high"], half["low"]
        add(ref, "together", f"the two transistors at {net} are never on at the same time", bool(k.get("interlock")), k.get("interlock") or
            "this driver does what it is told: its inputs need dead time in hardware, on complementary outputs of one timer. Say so with b.answer(), or take a driver with an interlock")
        add(ref, "pair", f"both transistors at {net} hang on the same half of the driver", hi.get("pair") == lo.get("pair"),
            f"half {hi.get('pair')}" if hi.get("pair") == lo.get("pair") else f"the upper one on half {hi.get('pair')}, the lower one on half {lo.get('pair')}: what keeps the two apart inside the driver no longer works")
        for h, name in ((hi, "upper"), (lo, "lower")):
            q = b.parts[h["q"]]
            gate, source, card = c.net(q.ref, "G"), c.net(q.ref, "S"), c.card[q.ref]
            at, wire = b.parts[ref].pins[str(h["ref"])], b.parts[ref].pins[str(h["out"])]
            shunt = 0.0 if at == source else res(at, source)
            add(ref, f"return-{net}-{name}", f"the {name} gate at {net} is measured against its own source", shunt is not None and shunt <= 0.5,
                f"pin {h['ref']} is on {at}, and the source on {source}" + (f", {shunt:g} ohm apart" if shunt else ""))
            hold = res(gate, source)
            add(q.ref, f"idle-{gate}", f"{q.ref} stays off while its driver has no supply", hold is not None and 1e3 <= hold <= 220e3,
                f"{hold:g} ohm from gate to source" if hold else "nothing holds the gate: 1 k to 220 k from gate to source, or the voltage that rises at its drain opens it")
            if "qg" in card and "dead" in k:
                ohm = (res(wire, gate) or 0.0) if wire != gate else 0.0
                volts = (b.nets[c.net(ref, k["supply"])].work or b.nets[c.net(ref, k["supply"])].v)[1]
                t = card["qg"] * max(ohm / volts, 1 / k.get("strong", 1.0)) + card["qg"] * ohm / volts
                add(q.ref, f"dead-{gate}", f"{q.ref} is off before the other one goes on", t <= k["dead"], f"{t * 1e9:.0f} ns for {card['qg'] * 1e9:g} nC through {ohm:g} ohm, and {k['dead'] * 1e9:.0f} ns of dead time")
            if h.get("boot") and "qg" in card:
                boot = next((n for names, n in c.names[ref] if n != at and any(set(p.pins.values()) == {n, at} and p.ref[0] == "C" for p in b.parts.values())), None)
                farad = sum(number(p.value.split()[0]) for p in b.parts.values() if p.ref[0] == "C" and set(p.pins.values()) == {boot, at}) if boot else 0.0
                sag = card["qg"] / farad if farad else math.inf
                add(ref, f"boot-{net}", f"the bootstrap capacitor at {net} gives the gate its charge and keeps its voltage", sag <= 0.5, f"it sags by {sag:.2g} V of 0.5 V at each switching")
        near = [p for p in b.parts.values() if p.ref[0] == "C" and rail in p.pins.values() and set(p.pins.values()) & {*b.grounds, c.net(lo["q"], "S")} and any(n.ref in (hi["q"], lo["q"]) for n in p.near)]
        farad = sum(number(p.value.split()[0]) for p in near)
        add(hi["q"], "loop", f"a ceramic capacitor stands beside the two transistors at {net}", farad >= 0.9e-6,
            f"{farad * 1e6:g} uF" if near else f"none from {rail} to ground with near= at {hi['q']}: the current jumps between the two in nanoseconds, and every centimetre of wire answers with a voltage")
        tell = {n: next((m for m in c.names if (c.card[m] or {}).get("model") == "mcu" and any(x == n for _, x in c.names[m])), None) for n in (up, down)}
        if tell[up] and tell[up] == tell[down]:
            chip = b.parts[tell[up]]
            does = {n: {f for q in chip.sym.pins if chip.pins.get(q.number) == n for f in (q.name, *q.alternates)} for n in (up, down)}
            timer = [(m[1], m[2]) for f in does[up] if (m := re.fullmatch(r"(TIM\d+)_CH(\d)", f)) and f"{m[1]}_CH{m[2]}N" in does[down]]
            if any(re.match(r"TIM\d+_CH\dN?$", f) for d in does.values() for f in d):
                add(ref, f"timer-{net}", f"{up} and {down} are the two outputs of one timer channel", bool(timer), f"{timer[0][0]} channel {timer[0][1]} and its complement" if timer else
                    f"{up} can be {', '.join(sorted(f for f in does[up] if f.startswith('TIM'))[:4]) or 'no timer'}, {down} {', '.join(sorted(f for f in does[down] if f.startswith('TIM'))[:4]) or 'no timer'}")
        g = next(iter(ends.values()), None)
        add(ref, "short", f"a short at {net} ends before the transistors do", bool(g), f"{', '.join(sorted(ends))} switches off in time" if g else
            "nothing looks at the current. A comparator on the shunt that acts on the timer's break input, as b.guard(net, volts, seconds)")
        ohm = next((x for n in b.grounds if g and (x := res(g["net"], n))), None)
        if g and ohm and "peak" in c.card[lo["q"]]:
            amps = g["level"] / ohm
            most = c.card[lo["q"]]["peak"] / 4
            add(ref, "trip", "the limit is a current that the transistors survive", amps <= most, f"{g['level']:g} V on {ohm * 1e3:g} mohm is {amps:.3g} A, and a quarter of their pulse rating is {most:g} A")
    return out


def seen(b, c):
    """A guard is only one when the chip that acts on it sees the net, in time."""
    chips = {n for ref, k in c.card.items() if k and k["model"] in ("mcu", "load") for _, n in c.names[ref]} | {n for ch in b.choices for n in ch.nets} | {n for p in b.parts.values() if p.ref[0] == "U" for n in p.pins.values()}
    out = []
    for g in b.guards:
        rows = [(0.0, g["net"])] if g["net"] in chips else []
        for r in b.parts.values():
            if re.match(r"R\d", r.ref) and g["net"] in r.pins.values():
                far = next((n for n in r.pins.values() if n != g["net"]), None)
                if far in chips and b.nets[far].kind not in ("power", "ground"):
                    farad = sum(number(p.value.split()[0]) for p in b.parts.values() if p.ref[0] == "C" and far in p.pins.values() and set(p.pins.values()) & b.grounds)
                    rows.append((number(r.value.split()[0]) * farad, far))
        t, net = min(rows, default=(math.inf, ""))
        out.append(("", "every board", "guard", f"what ends a short on {g['net']} sees it in time", t * 3 <= g["seconds"],
                          f"through {net}, {t * 3e6:.2g} us of {g['seconds'] * 1e6:g} us" if rows else "no chip is connected to that net, directly or through one resistor"))
    return out


def lights(b, c, failed):
    """Every LED is switched on and off once. One that is turned round breaks nothing, so no other question of the bench finds it."""
    rows, plan = [], []
    low = {net: lo for _, net, lo, _ in supplies(b)}
    up = 0.97 * min((b.nets[net].v[0] for ref, k in c.card.items() if k and k["model"] == "mcu" and (net := c.net(ref, k["supply"]))), default=3.2)
    for p in b.parts.values():
        if p.assemble != "none" and (k := c.card[p.ref]) and k["model"] == "led":
            by = _drivers(b, c, p)
            for level in itertools.product((0.0, up), repeat=len(by)):
                say = " and ".join(f"{n} {'high' if x else 'low'}" for n, x in zip(by, level)) or "all supplies on"
                plan.append((p, by, Case(f"{p.ref} ({p.value}), {say}", "normal", low, wires=tuple(zip(by, level)), group="LEDs")))
    got = {}
    for (p, by, case), (_, v) in zip(plan, c.answers([x for *_, x in plan]) if plan else []):
        if "error" in v:
            failed.append((case, v["error"]))
        else:
            got.setdefault(p.ref, (p, by, []))[2].append((c.current(p, v), case))
    for p, by, seen in got.values():
        most, on = max(seen, key=lambda q: q[0])
        least, off = min(seen, key=lambda q: q[0])
        limit = c.card[p.ref]["amps"]
        rows.append(Row(on, f"{p.ref} ({p.value}) can light up", most * 1e3, LIT * 1e3, "mA", most >= LIT, 0))
        rows.append(Row(on, f"{p.ref} ({p.value}) is not overdriven", most, limit, "A", most <= limit, most / limit))
        if by:
            rows.append(Row(off, f"{p.ref} ({p.value}) can be dark", least * 1e3, 0.05, "mA", least <= 5e-5, 0))
    return rows


# --- what the designer said it should do ---------------------------------------------------------------------------------------------

def _net(b, name):
    from .expect import by_label
    from .model import DesignError
    if name in b.nets:
        return name
    who, _, pin = name.rpartition(":")
    hit = [p for p in b.parts.values() if who and who in (p.ref, p.value)]
    if len(hit) == 1:
        return hit[0].pins[by_label(b, hit[0], pin)]
    raise DesignError(f"measure: {name!r} is neither a net nor CONNECTOR:PIN of this board")


def measured(b, c, failed):
    """[[measure]] in expect.toml, and b.measure() in a block: with these levels, this net or this part reads so much. The one way to test what only the designer knows, for
    example that a divider brings 12.6 V to 1.15 V."""
    from .model import DesignError
    feeds = {net: lo for _, net, lo, _ in supplies(b)}
    short = {net.removesuffix("_IN"): net for net in feeds}
    up = 0.97 * min((b.nets[net].v[0] for ref, k in c.card.items() if k and k["model"] == "mcu" and (net := c.net(ref, k["supply"]))), default=3.2)
    plan, rows = [], []
    for m in b.measures:
        on, wires = dict(feeds), []
        for name, level in m["when"].items():
            level = {"high": up, "low": 0.0}.get(level, level)
            if name in feeds or name in short:
                on[short.get(name, name)] = float(level)
            else:
                wires.append((_net(b, name), float(level)))
        if ("net" in m) == ("through" in m):
            raise DesignError(f"measure {m['name']!r}: say either net = ... or through = ...")
        on = {n: v for n, v in on.items() if v}
        plan.append((m, Case(m["name"], "normal", on, wires=tuple(wires), group="What the designer expects")))
    for (m, case), (_, v) in zip(plan, c.answers([x for _, x in plan]) if plan else []):
        if "error" in v:
            failed.append((case, v["error"]))
            continue
        lo, hi = m["between"]
        if "net" in m:
            x, what, unit = v[_net(b, m["net"])], f"{m['net']} for \"{m['name']}\"", "V"
        else:
            p = b.parts[m["through"]] if m["through"] in b.parts else next((p for p in b.parts.values() if p.value == m["through"]), None)
            if p is None:
                raise DesignError(f"measure: no part {m['through']!r}")
            x = (abs(v[p.pins["1"]] - v[p.pins["2"]]) / number(p.value) if p.ref[0] == "R" else c.current(p, v)) * 1e3
            what, unit = f"{p.ref} for \"{m['name']}\"", "mA"
        rows.append(Row(case, what, x, hi if x > hi or hi - x < x - lo else lo, unit, lo <= x <= hi, 0))
    return rows

