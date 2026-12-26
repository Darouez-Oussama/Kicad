"""Break the design on purpose and see which breaks are noticed.

Two kinds of mistake, scored apart:

  slips    The schematic is wrong and the contract is right. All of these should
           be caught, so this score is a self-test.
  beliefs  The same wrong idea is in the schematic AND the contract, as happens
           when one author (or one AI) wrote both. Only an engineering rule or a
           datasheet name can object. Whatever survives here is what a person
           still has to look at, so the survivors are the review list.
"""
import copy
import itertools
import re

from .contract import check, quantity
from .kicad import Part


def _pin_key(pin):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", pin)]


def _with_nets(netlist, change):
    m = copy.copy(netlist)
    m.nets = {n: set(p) for n, p in netlist.nets.items()}
    change(m.nets)
    m.nets = {n: p for n, p in m.nets.items() if p}
    return m


def _with_part(netlist, ref, **change):
    m = copy.copy(netlist)
    p = netlist.parts[ref]
    m.parts = {**netlist.parts, ref: Part(p.ref, change.get("value", p.value), change.get("footprint", p.footprint), p.fields)}
    return m


def mutants(netlist):
    """Yield (kind, description, mutated netlist)."""
    pin_net = netlist.pin_net
    by_part = {}
    for pin in pin_net:
        by_part.setdefault(pin.rsplit(".", 1)[0], []).append(pin)

    for ref, pins in sorted(by_part.items()):
        pins.sort(key=_pin_key)
        if len(pins) > 2:
            for a, b in zip(pins, pins[1:]):
                na, nb = pin_net[a], pin_net[b]
                if na != nb:
                    def swap(nets, a=a, b=b, na=na, nb=nb):
                        nets[na].remove(a), nets[nb].remove(b)
                        nets[na].add(b), nets[nb].add(a)
                    yield "swapped pins", f"{a} and {b} exchanged", _with_nets(netlist, swap)
        for pin in pins:
            if len(netlist.nets[pin_net[pin]]) > 1:
                def cut(nets, pin=pin):
                    nets[pin_net[pin]].remove(pin)
                    nets["cut-" + pin] = {pin}
                yield "open pin", f"{pin} disconnected", _with_nets(netlist, cut)

    real = sorted(n for n, p in netlist.nets.items() if len(p) > 1)
    for a, b in itertools.combinations(real, 2):
        def join(nets, a=a, b=b):
            nets[a] |= nets.pop(b)
        yield "shorted nets", f"{a} joined to {b}", _with_nets(netlist, join)

    for ref, part in sorted(netlist.parts.items()):
        q = quantity(part.value)
        if q:
            for factor in (0.01, 0.1, 10):
                yield "wrong value", f"{ref} {part.value} -> {q * factor:g}", _with_part(netlist, ref, value=f"{q * factor:.12f}")
        yield "wrong footprint", f"{ref} on another footprint", _with_part(netlist, ref, footprint=part.footprint + "_other")
        gone = _with_nets(netlist, lambda nets, ref=ref: [p.difference_update(by_part.get(ref, [])) for p in nets.values()])
        gone.parts = {r: p for r, p in netlist.parts.items() if r != ref}
        yield "missing part", f"{ref} deleted", gone


def _believe(contract, swap=None, drop=None, value=None):
    """The contract its author would have written if they shared the mistake."""
    c = copy.deepcopy(contract)
    for net in c.get("net", []) + c.get("nc", []):
        if swap:
            a, b = swap
            net["pins"] = [b if p == a else a if p == b else p for p in net["pins"]]
        if drop:
            net["pins"] = [p for p in net["pins"] if p.rsplit(".", 1)[0] != drop]
    parts = []
    for p in c.get("part", []):
        for ref in [p["ref"]] if isinstance(p["ref"], str) else p["ref"]:
            if ref != drop:
                parts.append({**p, "ref": ref, **({"value": value[1]} if value and value[0] == ref else {})})
    c["part"] = parts
    return c


def beliefs(contract, netlist):
    """Yield (kind, description, contract, netlist), both wrong in the same way."""
    for kind, text, mutant in mutants(netlist):
        if kind == "swapped pins":
            a, b = text.removesuffix(" exchanged").split(" and ")
            yield kind, text, _believe(contract, swap=(a, b)), mutant
        elif kind == "wrong value":
            ref = text.split()[0]
            yield kind, text, _believe(contract, value=(ref, mutant.parts[ref].value)), mutant
        elif kind == "missing part":
            ref = text.split()[0]
            if sum(p.rsplit(".", 1)[0] == ref for p in netlist.pin_net) == 2:
                yield kind, text, _believe(contract, drop=ref), mutant


def score(contract, netlist):
    """{'slips': {kind: [caught, total, survivors]}, 'beliefs': {...}}"""
    before = set(check(contract, netlist))
    table = {"slips": {}, "beliefs": {}}

    def record(group, kind, text, c, n):
        row = table[group].setdefault(kind, [0, 0, []])
        row[1] += 1
        if set(check(c, n)) - before:
            row[0] += 1
        else:
            row[2].append(text)

    for kind, text, n in mutants(netlist):
        record("slips", kind, text, contract, n)
    for kind, text, c, n in beliefs(contract, netlist):
        record("beliefs", kind, text, c, n)
    return table
