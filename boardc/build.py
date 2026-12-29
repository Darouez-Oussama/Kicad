"""The compiler driver: board.py in, KiCad project out, every stage checked before the next may start."""
import hashlib
import json
import math
import re
import runpy
import time
from pathlib import Path

from pcbgate import kicad

from . import bench, calc, catalogue, expect, gates, islands, jlcpart, needs, pcb, pen, place, planes, route, rules, sch, shapes
from .blocks import whole
from .model import Board, DesignError  # noqa: F401
from .sexp import kid, kids, parse


class Stop(Exception):
    """The board may not go further. The message says why."""


def load(folder):
    folder = Path(folder).resolve()
    if folder.is_file():
        folder = folder.parent
    src = folder / "board.py"
    if not src.exists():
        raise Stop(f"no board.py in {folder}")
    if (folder / "parts.toml").exists():
        catalogue.add_file(folder / "parts.toml")
    if (folder / "stock.toml").exists():
        catalogue.add_file(folder / "stock.toml")
    if (folder / "lib").is_dir():
        from .model import add_library
        add_library(folder / "lib")
    ns = runpy.run_path(str(src))
    boards = [v for v in ns.values() if isinstance(v, Board)]
    if len(boards) != 1:
        raise Stop(f"{src} must define exactly one Board, found {len(boards)}")
    b = boards[0]
    b.folder = folder
    for p in b.parts.values():                        # a resistor or capacitor written out in board.py gets its order code, as one from the helpers does
        size = re.search(r"_(0402|0603|0805|1206)_", p.footprint)
        if re.match(r"[RC]\d", p.ref) and size and not p.lcsc and not p.mpn and p.assemble == "jlc":
            p.lcsc, volts, p.seen = catalogue.chip(p.ref[0], size[1], p.value)
            p.volts = p.volts or volts
            p.mpn = f"{p.value} 1% {size[1]}" if p.ref[0] == "R" else f"{p.value} {p.volts:g}V {size[1]}"
    whole.check(b)
    asked = expect.load(folder / "expect.toml") or {}
    b.need = needs.attach(b, asked.get("outside", []))
    for m in asked.get("measure", []):
        b.measure(m.get("name", ""), m.get("net") or m.get("through"), m.get("between", ()), m.get("with", {}), through="through" in m)
    b.key = fingerprint(b)                            # before the placer fills in pins
    return b


def fingerprint(b):
    """Changes when anything that placement depends on changes."""
    parts = [(p.ref, p.footprint, sorted(p.labels.items()), sorted(p.pins.items()), p.edge, p.slide, p.fixed, p.gap, p.overhang, [(n.pin, n.ref, n.other, n.mm, n.weight) for n in p.near], sorted(p.draws.items())) for p in b.parts.values()]
    nets = [(n.name, n.kind, n.amps, n.weight, n.mate) for n in b.nets.values()]
    picks = [(c.ref, c.nets, len(c.options)) for c in b.choices]
    below = [p.ref for p in b.parts.values() if p.side == "bottom"]
    return hashlib.sha256(json.dumps([b.size, parts, nets, picks, b.apart, *([sorted(b.homes.items())] if b.homes else []), *([[(q.nets, q.boxes, q.gap) for q in b.islands]] if b.islands else []), *([below] if below else [])], default=str).encode()).hexdigest()[:16]


def try_out(b, log=print):
    """The circuit is finished before anything is placed: every situation on the virtual bench, every demand of every datasheet."""
    r = bench.run(b)
    log(f"bench: {len(r.cases)} situations and accidents, {len(r.asks)} demands of datasheets" + (", all met" if r.ok else ""))
    if not r.ok:
        raise Stop("the circuit is not finished:\n  - " + "\n  - ".join(r.lines()))
    return r


def do_place(b, seconds, log, again=False):
    """Candidates to route, best first. The saved placement is used alone while the design has not changed."""
    path, key = b.folder / "placement.json", b.key
    if path.exists() and not again:
        data = json.loads(path.read_text())
        if data["design"] == key:
            place.apply(b, data)
            clash = place.overlaps(b)
            if clash:
                raise Stop("placement.json has overlapping parts: " + "; ".join(clash[:5]) + ". Move them in KiCad and run `boardc adopt`, or search again with `boardc build --replace`")
            log("placement: taken from placement.json, the design has not changed")
            return [data]
        sol = place.mend(b, data)
        if sol:
            log(f"placement: kept from the last build, with {', '.join(sol['info']['mended']) or 'nothing'} new on it")
            return [sol]
    return place.solve(b, seconds=seconds, log=log)


def from_kicad(b):
    """The placement as it is in the KiCad board now, with the pin plan of the last build. How many parts moved since."""
    path = b.folder / "placement.json"
    if not path.exists():
        raise Stop("no placement.json: run `boardc build` first")
    data = json.loads(path.read_text())
    if data["design"] != b.key:
        raise Stop("board.py has changed since the last build: run `boardc build` first")
    tree = parse((b.folder / "kicad" / f"{b.name}.kicad_pcb").read_text(encoding="utf-8"))
    n = 0
    for f in kids(tree, "footprint"):
        ref = next(p[2] for p in kids(f, "property") if p[1] == "Reference")
        at = kid(f, "at")
        new = [round(float(at[1]) - pcb.OX, 4), round(float(at[2]) - pcb.OY, 4), float(at[3]) % 360 if len(at) > 3 else 0.0]
        if ref in data["parts"] and any(abs(u - v) > 1e-3 for u, v in zip(data["parts"][ref], new)):
            data["parts"][ref] = new
            n += 1
    place.apply(b, data)
    return data, n


def save_placement(b, sol):
    (b.folder / "placement.json").write_text(json.dumps({"design": b.key, "kinds": {p.ref: place.kind_of(p) for p in b.parts.values()}, **{k: v for k, v in sol.items() if k != "kinds"}}, indent=1) + "\n")


def prove(b, candidates, log, again=None, most=4, laps=3):
    """A placement is accepted when it routes completely and the finished copper keeps every limit. Otherwise the next one is tried.

    again(lap) searches for new candidates when all of these fail. Leaves the best one on the board and returns its faults."""
    best, always, tried, routed = None, None, 0, 0
    for lap in range(laps):
        if again and len(candidates) > 1:
            candidates = _cool(b, candidates, log)
        far = {id(s): _too_far(b, s) for s in candidates}
        for sol in sorted(candidates, key=lambda s: far[id(s)] > 0)[:most]:           # stable: the cheapest first among equals
            place.apply(b, sol)
            left = do_route(b, log, extra=60 if again is None or len(candidates) == 1 else 14)
            lost = [f"no way for {n}" for n in b.routing.get("lost", [])]
            faults, warns = (lost or [f"{left} connections open"], []) if left else _faults(b, log)
            if faults and not left:
                faults, warns = _thicken(b, faults, warns, log)
            score = (left, 0 if left else len(faults), len(warns), len(b.routing["vias"]))
            if best is None or score < best[0]:
                best = (score, sol, b.routing, faults)
            if not faults and not warns:
                break
            tried += 1
            if not left:                                     # open connections do come from the placement, and say nothing about the rest
                routed += 1
                always = set(faults) if always is None else always & set(faults)
            log(("  not accepted: " if faults else "  good, and another one may be better: ") + "; ".join((faults or warns)[:4]) + (f" and {len(faults) - 4} more" if len(faults) > 4 else ""))
            if routed >= 3 and always:
                break
        if not best[3] or again is None or lap == laps - 1:
            break
        if routed >= 3 and always:                            # word for word the same each time, so it does not come from the placement
            log(f"  the same on every placement, so none will cure it: {'; '.join(sorted(always)[:3])}. Look at board.py")
            break
        log("  searching new placements")
        candidates = again(lap + 1)
    place.apply(b, best[1])
    b.routing = best[2]
    save_placement(b, best[1])
    return best[3]


def _cool(b, candidates, log):
    """Only placements that can keep the heat limits are worth routing."""
    hot = {}
    for s in candidates:
        place.apply(b, s)
        hot[id(s)] = gates.too_hot(b)
    good = [s for s in candidates if not hot[id(s)]]
    if not good:
        over, state = min(hot.values())
        raise Stop(f"every placement is too hot{' ' + state if state else ''}: the best one misses the limit by about {over:.0f} K. No layout cures that. A larger board, less loss, "
                   "or an area of the floor plan further from the edge for the hottest part")
    if len(good) < len(candidates):
        log(f"  {len(candidates) - len(good)} of {len(candidates)} placements would get too hot, not routed")
    return good


def _too_far(b, sol):
    place.apply(b, sol)
    return sum(r[2] > r[3] * 1.35 for r in place.near_report(b))


def _thicken(b, faults, warns, log):
    """A wire that loses too much or gets too warm becomes an area along the way that the router found. That is cheaper than another placement, and it cures what no placement can: the neck at a pad."""
    weak = lambda rows: {m[1] for t in rows if (m := re.match(r"(\S+) (?:voltage drop|hottest track|hottest neck of an area|busiest via)", t)) and m[1] in b.nets and m[1] not in b.routing["masks"]}
    nets = weak(faults)
    for grow in (0.6, 1.2, 2.0):
        todo = weak(faults)
        if not todo:
            break
        was = b.routing
        order = sorted(nets | todo, key=lambda n: b.nets[n].amps)          # the heaviest wins where two meet
        areas = [(n, layer, ring) for n in order for layer, ring in planes.widened(b, n, was["tracks"], grow)]
        b.routing = {**was, "areas": areas, "vias": [*was["vias"], *_companions(b, order, areas)]}
        got = _faults(b, log)
        if len(got[0]) > len(faults):
            b.routing = was
            break
        nets |= todo
        faults, warns = got
        log(f"  {', '.join(sorted(todo))} as an area along the way, {grow:g} mm wider on each side" + (": enough" if not weak(faults) else ""))
    return faults, warns


def _companions(b, nets, areas):
    """More vias beside a via that carries too much, inside the areas of both sides."""
    p = pen.Pen(b)
    p.classes, p.tracks, p.vias = b.routing["classes"], b.routing["tracks"], list(b.routing["vias"])
    old = len(p.vias)
    inside = lambda n, x, y: sum(any(q == n and l == layer and pen._within(ring, x, y) for q, l, ring in areas) for layer in b.stack.signal) >= 2
    for n in nets:
        need = math.ceil(1.3 * b.nets[n].amps / calc.via_amps(b.stack.limits["drill"], 20))
        for v in [v for v in p.vias if v.net == n]:
            have = sum(q.net == n and math.dist((q.x, q.y), (v.x, v.y)) < 3 for q in p.vias)
            for r in (0.7, 1.0, 1.4, 1.8, 2.2, 2.6):
                for k in range(0, 360, 30):
                    x, y = round(v.x + r * math.cos(math.radians(k)), 2), round(v.y + r * math.sin(math.radians(k)), 2)
                    if have < need and inside(n, x, y) and pen.Map(p).via_fits(n, x, y):
                        p.vias.append(route.Via(n, x, y, b.stack.limits["via"], b.stack.limits["drill"], "carries its share of the current"))
                        have += 1
    return p.vias[old:]


def _faults(b, log):
    """What another placement could cure: DRC, distances, voltage drop, return paths, lengths, heat. (what fails, what warns)"""
    pro = write(b, lambda s: None)
    checks, _ = gates.run(b, pro, layout_only=True)
    return tuple([f"{c.name}, {c.detail[:90]}" for c in checks if c.verdict == v] for v in ("fail", "warn"))


def do_route(b, log, rounds=40, budget=200, extra=60):
    rails = planes.choose(b)
    masks, widths, dropped = planes.share(b, rails)
    if rails:
        log(f"inner power layer: {', '.join(masks) or 'none'}" + (f"; as tracks instead: {', '.join(dropped)}" if dropped else ""))
    ny, nx = int(round(b.size[1] / route.G)) + 1, int(round(b.size[0] / route.G)) + 1
    where = {"GND": True, **{r: planes.upsample(m, ny, nx, route.G) for r, m in masks.items()}}
    if b.islands:                                             # each ground on its own side of the gap
        home, free = islands.where(b), islands.depth(b, ny, nx, route.G)
        where.update({n: free[home.get(n, 0)] > b.stack.limits["via"] / 2 for n in b.grounds})
    classes = rules.compile_rules(b, where)
    r = route.Router(b, classes, where)
    r.narrow(planes.poured(masks, ny, nx, route.G))
    left = r.run_all(rounds=rounds, log=log, budget=budget, extra=extra)
    # The same signals that the return path check looks at, the fastest first.
    fast = sorted((b.nets[w["net"]].edge_ns, x, y) for w in r.wires if w["kind"] in ("net", "leg") and b.nets[w["net"]].edge_ns and b.nets[w["net"]].kind != "switch" for x, y in w["vias"])
    stitches = {n: r.stitch(n, beside=[q[1:] for q in fast] if n == "GND" else ()) for n in sorted(b.grounds) if n in where and b.on(n)}
    tracks, vias = r.result()
    lim = b.stack.limits
    vias += [route.Via(n, x, y, lim["via"], lim["drill"], why) for n, q in stitches.items() for x, y, why in q]
    b.routing = dict(router=r, tracks=tracks, vias=vias, classes=classes, masks=masks, plane_width=widths, open=left, lost=sorted({w["net"] for w in r.wires if w["open"]}))
    return left


def _own_symbols(b, out):
    """Symbols that are not KiCad's own go into the project, with the table that tells KiCad where they are. Otherwise nobody else could edit the schematic."""
    from .library import OWN
    from .model import library_paths
    found = {}
    for lib in {p.symbol.partition(":")[0] for p in b.parts.values()}:
        path = next((q for root in (*library_paths(), OWN) if (q := Path(root) / f"{lib}.kicad_sym").exists()), None)
        if path:
            found[lib] = path
    for lib, path in found.items():
        (out / path.name).write_bytes(path.read_bytes())
    if found:
        rows = "".join(f'  (lib (name "{lib}")(type "KiCad")(uri "${{KIPRJMOD}}/{path.name}")(options "")(descr ""))\n' for lib, path in sorted(found.items()))
        (out / "sym-lib-table").write_text(f"(sym_lib_table\n  (version 7)\n{rows})\n", encoding="utf-8")
    drawn = {}                                               # and the same for footprints
    for name in {p.footprint for p in b.parts.values() if p.footprint}:
        lib, _, fp = name.partition(":")
        path = next((q for root in (*library_paths(), OWN) if (q := Path(root) / f"{lib}.pretty" / f"{fp}.kicad_mod").exists()), None)
        if path:
            drawn[lib] = [*drawn.get(lib, []), path]
    for lib, paths in drawn.items():
        (out / f"{lib}.pretty").mkdir(exist_ok=True)
        for path in paths:
            (out / f"{lib}.pretty" / path.name).write_bytes(path.read_bytes())
    if drawn:
        rows = "".join(f'  (lib (name "{lib}")(type "KiCad")(uri "${{KIPRJMOD}}/{lib}.pretty")(options "")(descr ""))\n' for lib in sorted(drawn))
        (out / "fp-lib-table").write_text(f"(fp_lib_table\n  (version 7)\n{rows})\n", encoding="utf-8")


def write(b, log):
    """Schematic, board, project and rules. The board's net names come from KiCad's own netlist of the schematic."""
    out = b.folder / "kicad"
    out.mkdir(exist_ok=True)
    where = sch.write(b, out)
    _own_symbols(b, out)
    pro = kicad.Project(out, b.name)
    if not pro.file("pro").exists():
        pro.file("pro").write_text(json.dumps({"meta": {"filename": f"{b.name}.kicad_pro", "version": 3}}))
    netlist = kicad.read_netlist(pro)
    names, pin_net = sch.verify(b, netlist)
    log(f"schematic: {len(b.parts)} parts, {len(names)} nets, KiCad's netlist equals board.py")
    r = b.routing
    w = pcb.Writer(b, names, pin_net, where, shapes.choose(b, out, getattr(b, "easyeda_models", False), log, getattr(b, "offline", False)))
    w.outline()
    refs, legends, plate = w.plan_silk(r["vias"])
    for p in b.parts.values():
        w.footprint(p, refs[p.ref])
    for text, x, y, a, size, layer in legends:
        w.text(text, x, y, a, size, layer)
    if plate:
        w.text(plate[0], plate[1], plate[2], 0, plate[3])
    for t in r["tracks"]:
        w.track(t)
    for v in r["vias"]:
        w.via(v)
    W, H = b.size
    m = b.stack.limits["edge"] + 0.05
    full = [(m, m), (W - m, m), (W - m, H - m), (m, H - m)]
    for layer in b.layers:
        role = b.stack.plane.get(layer)
        if role == "power":
            rings = [(planes.area(ring), rail, ring) for rail, mask in r["masks"].items() for ring in planes.outlines(mask)]
            for i, (_, rail, ring) in enumerate(sorted(rings, key=lambda q: -q[0]), 1):      # an area inside another is smaller, so it must win
                ring = [(min(max(x, m), W - m), min(max(y, m), H - m)) for x, y in ring]
                w.zone(rail, layer, ring, f"{rail} area {i}", priority=i, clearance=0.2)
            for i, (rail, ring) in enumerate(r.get("flat", []), 1):                               # drawn by the designer, the later one on top
                w.zone(rail, layer, [(min(max(x, m), W - m), min(max(y, m), H - m)) for x, y in ring], f"{rail} area {i}", priority=i, clearance=0.2)
        if not b.islands:
            w.zone("GND", layer, full, f"GND {layer}", priority=0)
        for i in range(len(b.islands) + 1) if b.islands else ():
            net = "GND" if not i else next((n for n in b.islands[i - 1].nets if n in b.grounds), None)
            for ring in islands.rings(b, i) if net else ():
                w.zone(net, layer, [(min(max(x, m), W - m), min(max(y, m), H - m)) for x, y in ring], f"{net} {layer}", priority=0)
    for i, (net, layer, ring) in enumerate(r.get("areas", []), 1):
        w.zone(net, layer, ring, f"{net} {layer} {i}", priority=i, solid=True)
    box = lambda z: (min(x for x, _ in z["points"]), min(y for _, y in z["points"]), max(x for x, _ in z["points"]), max(y for _, y in z["points"]))
    rank = []
    for z in b.pours:                                        # areas that meet need different priorities: the one drawn last wins
        x0, y0, x1, y1 = box(z)
        rank.append(max([19] + [r for r, q in zip(rank, b.pours) if q["layer"] == z["layer"] and (o := box(q))[0] <= x1 and o[2] >= x0 and o[1] <= y1 and o[3] >= y0]) + 1)
        w.zone(z["net"], z["layer"], z["points"], z.get("name", z["net"]), priority=rank[-1], solid=True)
    w.write(pro.file("pcb"))
    pro.file("pro").write_text(json.dumps(pcb.project(b, r["classes"], names), indent=2) + "\n")
    pro.file("dru").write_text(pcb.design_rules(b, r["classes"], names))
    b.net_names = names
    b.unprinted = w.missing
    return pro


def on_paper(b, offline=False, codes=True):
    """What no layout can change: the request, the order codes, and the pads that JLCPCB will use. Found out now, it costs seconds. codes=False: only the request."""
    data = expect.load(b.folder / "expect.toml")
    out = [f"the request: {x}" for x in b.need] + [f"the request: {text}" for ok, text, _, _ in needs.paper(b) if not ok]
    out += [f"the request: {name}: {detail}" for name, _, detail in expect.ahead(b, data)] if data else ["expect.toml is missing. Write the wiring tests from the request, before the design"]
    checks = []
    if not codes:
        return out
    gates.known(b, jlcpart.lock(b.folder) if offline else jlcpart.survey(b, log=lambda s: None), checks)
    return out + [f"{c.name}: {c.detail}" for c in checks if c.verdict == "fail"]


def by_hand(b, log):
    """The layout as the designer drew it in layout.py. Nothing is searched and nothing is moved: what does not fit is named, with its place."""
    p = pen.draw(b, log)
    log(f"layout.py: {len(b.parts)} parts, {len(p.tracks)} tracks, {len(p.vias)} vias, in {len(p.steps)} steps")
    save_placement(b, b.keep)
    return p


def build(folder, seconds=60, again=False, log=print, easyeda=False, offline=False, auto=False):
    t0 = time.time()
    b = load(folder)
    b.easyeda_models, b.offline = easyeda, offline
    log(f"{b.title}: {len(b.parts)} parts, {len(b.nets)} nets, {len(b.calcs)} calculations, {b.size[0]:g} x {b.size[1]:g} mm, {len(b.layers)} layers")
    bad = b.problems()
    if bad:
        raise Stop("the description does not hold together:\n  - " + "\n  - ".join(bad))
    try_out(b, log)
    bad = on_paper(b, offline)
    if bad:
        raise Stop("not worth a layout yet:\n  - " + "\n  - ".join(bad))
    if pen.exists(b) and not auto:
        faults = by_hand(b, log).faults()
        for kind, text, x, y in faults[:40]:
            log(f"  {kind}: {text}" + (f" at ({x:.2f}, {y:.2f})" if x is not None else ""))
        bad = b.problems()
        if bad:
            raise Stop("after the layout:\n  - " + "\n  - ".join(bad))
        pro = write(b, log)
        log(f"written to {pro.root} in {time.time() - t0:.0f} s")
        return b, pro
    candidates = do_place(b, seconds, log, again)
    bad = b.problems()
    if bad:
        raise Stop("after placement:\n  - " + "\n  - ".join(bad))
    fresh = "design" not in candidates[0]              # a saved placement belongs to its owner: report its faults, do not move it
    prove(b, candidates, log, (lambda lap: place.solve(b, seconds=seconds, log=log, lap=lap)) if fresh else None)
    pro = write(b, log)
    log(f"written to {pro.root} in {time.time() - t0:.0f} s")
    return b, pro
