"""Calculations that need the whole board, because the parts they add up come from different blocks. They run when board.py is finished."""
from .. import calc, catalogue
from ..model import DesignError
from .base import number

WATTS = {"0402": 0.0625, "0603": 0.1, "0805": 0.125, "1206": 0.25, "2512": 1.0}       # ordinary thick film at 70 C
SIZES = ("0402", "0603", "0805", "1206", "1210", "2512")


def size(p):
    return next((s for s in SIZES if f"_{s}_" in p.footprint), "0603")


def check(b):
    plug_in(b)
    stray_wire(b)
    turned_round(b)
    trips(b)


def turned_round(b):
    """How long the reverse-polarity MOSFET of a supply input stays on after the plug is pulled: until everything behind it has discharged below its threshold."""
    import math
    for q in [p for p in b.parts.values() if p.mpn == "AO4407A"]:
        net = q.pins["1"]
        on = [p for p in b.parts.values() if set(p.pins.values()) == {net, "GND"}]
        farad = 1.2 * sum(number(p.value.split()[0]) for p in on if p.ref[0] == "C") + 5e-9
        siemens = sum(1 / number(p.value.split()[0]) for p in on if p.ref[0] == "R")
        volts = b.nets[net].work[1]
        b.group(q.group)
        b.calc("Time until a supply may be turned round", farad / siemens * math.log(volts / 1.3) if siemens else math.inf, "s", None, 1.5, f"R C ln({volts:g} V / 1.3 V), {farad * 1e6:.0f} uF through {1 / siemens / 1e3 if siemens else math.inf:.3g} k alone",
               "AOS AO4407A p. 2: threshold 1.7 V, 1.3 V when hot; experiments/reversed_supply.py", why="nobody pulls a plug, turns it and puts it back in less")


def trips(b):
    """What the motors may take when they start, at the same moment: the overcurrent trip of an L298N sees both."""
    trip = next((c.value for c in b.calcs if c.title == "Trip current, lowest"), None)
    for u in [p for p in b.parts.values() if p.mpn == "L298N" and trip]:
        outs = [u.pins[q.number] for q in u.sym.pins if q.name.startswith("OUT") and q.number in u.pins]
        one = next((c.value for c in b.calcs if c.title == "Trip current of one bridge, lowest"), 2.0)
        for net in outs:
            b.gives(net, one, f"the trip of its bridge acts from {one:.3g} A")
        b.together(outs, trip, f"the overcurrent trip sees both and acts from {trip:.3g} A")


def stray_wire(b):
    """A wire in the wrong clamp: the highest supply that lies on a terminal, on every signal of every terminal. The transceiver and its clamp are checked in
    their blocks. This is about what else hangs on those wires, above all the 120 ohm across a bus."""
    top = max([n.work[1] for n in b.nets.values() if n.work] + [12.0])
    jumper = {}
    for p in b.parts.values():
        if p.ref.startswith("JP"):
            x, y = p.pins["1"], p.pins["2"]
            jumper[x], jumper[y] = y, x
    for j in [p for p in b.parts.values() if p.mpn.startswith("MKDS") or "MKDS" in p.footprint]:
        out = {n for n in j.pins.values() if b.nets[n].kind not in ("power", "ground", "switch")}
        rows = []
        inner = {n for n in b.nets if n not in out and n not in jumper and b.nets[n].kind == "signal" and (at := [p for p in b.parts.values() if n in p.pins.values()]) and len(at) > 2 and all(p.ref[0] == "R" for p in at)}
        for r in b.parts.values():
            ends = list(r.pins.values())
            if inner & set(ends):                            # resistors that share the voltage: the block has worked that out, and the bench measures it
                continue
            if r.ref[0] == "R" and any(e in out or jumper.get(e) in out for e in ends):
                try:
                    rating = catalogue.part(r.mpn).get("watts")
                except DesignError:
                    rating = None
                rating = rating or WATTS[size(r)]
                rows.append((top ** 2 / number(r.value.split()[0]) / rating, r, rating))
        if rows:
            _, r, rating = max(rows, key=lambda q: q[0])
            b.group(j.group)
            b.calc(f"{r.ref} with {top:g} V on a wire of {j.value}" + (", termination on" if any(e in jumper for e in r.pins.values()) else ""), top ** 2 / number(r.value.split()[0]), "W", None, rating, f"{top:g} V squared / {r.value}", f"rating of a {size(r)} resistor at 70 C",
                   why="the other end is held low by the transceiver, or the voltage lies across both wires")


def plug_in(b):
    """What a USB port has to charge when the plug goes in: every capacitor behind it, through diodes and linear regulators, at its real value under voltage.
    A switching regulator starts slowly by itself. """
    for j in [p for p in b.parts.values() if p.mpn.startswith("TYPE-C")]:
        todo, seen, charge = [(j.pins["A4"], 5.0)], set(), 0.0
        while todo:
            net, v = todo.pop()
            if net in seen:
                continue
            seen.add(net)
            for p in b.parts.values():
                on = p.pins.values()
                if p.ref[0] == "C" and net in on and "GND" in on:
                    charge += number(p.value.split()[0]) * calc.x7r_left(v, p.volts or 25, size(p)) * v
                elif p.mpn.startswith("SS") and p.pins.get("2") == net:
                    todo.append((p.pins["1"], v - 0.3))
                elif p.ref.startswith("FB") and p.pins.get("1") == net:
                    todo.append((p.pins["2"], v))
                elif p.ref[0] == "U" and net in p.draws and not p.mpn.startswith("BQ24"):               # a charger limits its own input current. The output of a switching regulator belongs to its inductor, so this follows linear ones only
                    todo += [(n.name, min(v, sum(n.v) / 2)) for n in b.nets.values() if n.kind == "power" and n.source and n.source[0] == p.ref]
        b.group(j.group)
        charge *= 1e6
        b.calc("Charge that the port delivers at plug-in", charge, "uC", None, 50, "sum of C(V) x V on " + ", ".join(sorted(seen)), "USB 2.0 7.2.4.1: 10 uF at 5 V, counted through the regulator",
               why="More can pull the port down. " + ("The estimate is no better than 10 %, so measure it, or give usb_c() bulk='470n'" if charge < 55 else "Use smaller capacitors behind the plug"),
               level="warn" if charge < 55 else "fail")
