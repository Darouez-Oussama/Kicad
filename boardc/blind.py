"""What would nobody notice on this board?

"67 passed" says that 67 questions were answered well, and nothing about the question that nobody asked. So this makes mistakes in the circuit, one at a time, and looks which of
them every check lets through: a part that was forgotten, a diode turned round, a value ten times too large or too small, two wires exchanged. What is left is a list for the
designer: here no machine stands behind you, so compare these with the datasheet yourself, or write a test for them into expect.toml.

A mistake counts as noticed when anything speaks up that was silent before: the arithmetic, the bench, a demand of a datasheet, or the request. It is tried on the circuit alone, in
seconds. Only what the designer wired in board.py is tried, unless everything is asked for: inside a block of the library the block's own arithmetic stands behind the values, as long
as nobody changes the block. Not every line is a fault that matters. A pull-down of 100 k does the work of one of 10 k. But it is the designer who says so, and not the tool."""
import copy
import hashlib
import json
import multiprocessing
import os
import re
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from . import bench, build, needs
from .model import DesignError, eng

LEAVE = ("H", "TP", "FID", "JP")                             # nothing depends on them, or a person sets them


@dataclass
class Mistake:
    ref: str
    kind: str                                                # forgotten, turned, value, exchanged
    text: str
    data: tuple = ()
    block: str = ""                                          # the block of the library that this part belongs to
    by: str = ""                                             # what noticed it


def _kind(ref):
    return re.match(r"[A-Z]+", ref)[0]


def _lonely(b, p):
    """Nets that would end in nothing without this part."""
    pins = {}
    for q in b.parts.values():
        for net in set(q.pins.values()):
            pins[net] = pins.get(net, 0) + sum(n == net for n in q.pins.values())
    for c in b.choices:
        if c.picked < 0:
            for net in c.nets:
                pins[net] = pins.get(net, 0) + 1
    return [n for n in dict.fromkeys(p.pins.values()) if pins[n] - sum(m == n for m in p.pins.values()) < 2]


def mistakes(b, every=False):
    """What is tried on this board: in the designer's own circuits, or in every one. Equal parts between the same nets stand for each other, unless each serves a pin of its own."""
    out, had = [], set()
    for p in b.parts.values():
        k = _kind(p.ref)
        if p.assemble == "none" or k in LEAVE:
            continue
        block = b.groups.get(p.group, {}).get("block", "")
        if block and not every:
            continue
        add = lambda kind, text, *data: out.append(Mistake(p.ref, kind, f"{p.ref} ({p.value}, {p.group}) {text}", data, block))
        same = (k, p.value, tuple(sorted(p.pins.items())), tuple(sorted((n.ref, n.other) for n in p.near)))
        if same in had:
            continue
        had.add(same)
        nets = list(dict.fromkeys(p.pins.values()))
        if k in ("R", "C", "D", "L", "FB", "F", "Q") and len(nets) > 1 and "LED" not in p.symbol:
            if len(nets) == 2 and k != "D" and _lonely(b, p):
                add("forgotten", f"forgotten, so that {nets[0]} and {nets[1]} are one wire", "wire")
            else:
                add("forgotten", f"forgotten, between {' and '.join(nets)}", "open")
        if len(p.pins) == 2 and len(nets) == 2 and (k == "D" or p.symbol == "Device:C_Polarized"):
            add("turned", "turned round")
        if k in ("R", "C") and re.match(r"[\d.]", p.value) and bench.number(p.value) > 0:
            if not (k == "C" and {b.nets[n].kind for n in nets} == {"power", "ground"}):          # more capacitance on a supply is seldom a fault, and a USB plug has its own check
                add("value", "ten times larger", 10.0)
            add("value", "ten times smaller", 0.1)
        if k == "J" or k == "U" and (bench.card(b, p) or {}).get("model") not in ("mcu", "array", *bench.REGULATORS):
            wires = [(q, n) for q, n in p.pins.items() if b.nets[n].kind not in ("power", "ground")]
            name = {q.number: q.name for q in p.sym.pins}
            say = lambda q: p.labels.get(q) or name.get(q, q)
            motor = {z["at"]: {z.get("plus"), z.get("minus")} for z in b.outside if needs.kind(b, z) == "bridge"}          # only turns the other way round
            for (q, x), (r, y) in zip(wires, wires[1:]):
                if {bench._behind_fuses(b).get(n, n) for n in (x, y)} in [{bench._behind_fuses(b).get(n, n) for n in w} for w in motor.values()]:
                    continue
                if x != y and {say(q), say(r)} != {"CC1", "CC2"} and say(q) != say(r):
                    add("exchanged", f"{x} and {y} exchanged, on {say(q)} and {say(r)}", q, r)
    return out


def _copy(b):
    """The board again, with parts and nets of its own."""
    c = copy.copy(b)
    c.parts, c.nets, c.choices = type(b.parts)(), type(b.nets)((n, copy.copy(q)) for n, q in b.nets.items()), [copy.copy(q) for q in b.choices]
    for r, p in b.parts.items():
        q = c.parts[r] = copy.copy(p)
        q.pins, q.nc, q.draws, q.near, q.labels = dict(p.pins), dict(p.nc), dict(p.draws), list(p.near), dict(p.labels)
    c.outside, c.ruled = [dict(q) for q in b.outside], [dict(q) for q in b.ruled]
    return c


def make(b, m):
    """A copy of the board with this mistake in it."""
    c = _copy(b)
    p = c.parts[m.ref]
    if m.kind == "forgotten":
        del c.parts[m.ref]
        if m.data[0] == "wire":
            solid = {"ground": 0, "power": 1}
            keep, gone = sorted(dict.fromkeys(p.pins.values()), key=lambda n: (solid.get(c.nets[n].kind, 2), n))
            for q in c.parts.values():
                q.pins = {k: keep if n == gone else n for k, n in q.pins.items()}
                if gone in q.draws:
                    q.draws[keep] = q.draws.get(keep, 0) + q.draws.pop(gone)
            for ch in c.choices:
                ch.nets = [keep if n == gone else n for n in ch.nets]
            for q in c.outside:
                q.update({k: keep for k in ("plus", "minus") if q.get(k) == gone})
            del c.nets[gone]
    elif m.kind == "turned":
        (q, n), (r, o) = p.pins.items()
        p.pins = {q: o, r: n}
    elif m.kind == "value":
        p.value = p.value.replace(p.value.split()[0], eng(bench.number(p.value) * m.data[0]).rstrip(), 1)
        p.mpn = p.lcsc = ""
    elif m.kind == "exchanged":
        q, r = m.data
        p.pins[q], p.pins[r] = p.pins[r], p.pins[q]
    return c


def _quick(b):
    """Everything that is said without the simulator."""
    c = bench.Circuit(b)
    out = [x for x in b.problems() if "near unknown part" not in x]
    out += [f"{d.ref} asks: {d.text}" for d in bench.asks(b, c) + bench.principles(b, c) if not d.ok]
    return out + [re.sub(r"\(.*?\)", "", x) for x in build.on_paper(b, offline=True, codes=False)]


def _slow(b, plug=False):
    r = bench.run(b, only=("plug",) if plug else None)
    return [f"{q.what}, {q.case.name}" for q in r.bad] + [f"{c.name}: {e}" for c, e in r.failed] + [f"no card for {x}" for x in r.cards]


def _short(x):
    """What a complaint is about, without its numbers, so that an old one is known again."""
    return re.sub(r"\d+(\.\d+)?", "#", x)


def notice(b, m, before):
    """The first thing that is said about this mistake and was not said before, or ""."""
    try:
        c = make(b, m)
        new = [x for x in _quick(c) if _short(x) not in before]
        if not new:                                          # a capacitor carries nothing in a steady state: only the live plug feels it
            cap = m.ref[0] == "C" and m.kind != "turned"
            new = [x for x in _slow(c, plug=cap) if _short(x) not in before]
        return new[0] if new else ""
    except (DesignError, KeyError, StopIteration, TypeError) as e:
        return f"the description no longer makes sense: {type(e).__name__} {e}"


_BOARD = {}


def _start(folder):
    b = build.load(folder)
    _BOARD["b"], _BOARD["before"] = b, {_short(x) for x in _quick(b) + _slow(b)}


def _try(m):
    return notice(_BOARD["b"], m, _BOARD["before"])


def look(folder, every=False, workers=0):
    """Tries the mistakes. Returns [Mistake], each with what noticed it."""
    every = mistakes(build.load(folder), every)
    if not every:
        return []
    n = min(workers or os.cpu_count() or 2, 8)
    with ProcessPoolExecutor(n, mp_context=multiprocessing.get_context("spawn"), initializer=_start, initargs=(folder,)) as pool:
        for m, by in zip(every, pool.map(_try, every, chunksize=max(1, min(8, len(every) // (4 * n))))):
            m.by = by
    return every


def _state(b):
    """What the answer depends on: the circuit, what is known about its parts, what was asked for, and the checks themselves."""
    here = Path(__file__).parent
    files = [*(b.folder / f for f in ("expect.toml", "cards.toml", "parts.toml", "stock.toml")), *(here / f for f in ("blind.py", "bench.py", "habits.py", "needs.py", "expect.py", "islands.py", "cards.toml", "parts.toml"))]
    drawn = json.dumps([(p.ref, p.value, p.mpn, p.volts, p.watts, sorted(p.pins.items()), sorted(p.nc)) for p in b.parts.values()] + [(n.name, n.kind, n.v, n.amps) for n in b.nets.values()], default=str)
    return hashlib.sha256(b"".join(p.read_bytes() for p in files if p.exists()) + b.key.encode() + drawn.encode()).hexdigest()[:16]


def known(b):
    """The same as look(), kept in blind.json beside board.py until something changes. `boardc next` and the reviewer see there that somebody looked."""
    path, state = b.folder / "blind.json", _state(b)
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if old.get("state") == state:
        return [Mistake(**m) for m in old["mistakes"]]
    every = look(b.folder)
    path.write_text(json.dumps(dict(state=state, design=b.key, made=len(every), noticed=sum(bool(m.by) for m in every), mistakes=[dict(ref=m.ref, kind=m.kind, text=m.text, block=m.block, by=m.by) for m in every]),
                               indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return every


def lines(every):
    """What to tell the designer: own parts first, then what rests on the blocks of the library."""
    if not every:
        return ["no circuit of your own on this board: every part belongs to a block of the library. --all tries those, too"]
    open_ = [m for m in every if not m.by]
    own, theirs = [m for m in open_ if not m.block], [m for m in open_ if m.block]
    out = [f"{len(every)} mistakes tried, {len(every) - len(open_)} noticed"]
    if own:
        out += ["", "Nobody would notice these. Compare each with its datasheet, or write a test for it into expect.toml:", *[f"  {t}" for t in _together(own)]]
    if theirs:
        out += ["", f"{len(theirs)} more are in blocks of the library, where only the block's own arithmetic stands behind them:", *[f"  {t}" for t in _together(theirs)]]
    return out


def _together(rows):
    """One line for each part, whatever may be wrong with it."""
    out = {}
    for m in rows:
        out.setdefault((m.ref, m.text.partition(")")[0] + ")"), []).append(m.text.partition(") ")[2])
    say = lambda what: "; ".join(what).replace("ten times larger; ten times smaller", "ten times larger or smaller")
    return [f"{head} {say(what)}" for (_, head), what in out.items()]
