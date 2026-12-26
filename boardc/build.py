"""The compiler driver: board.py in, KiCad project out, every stage checked before the next may start."""
import hashlib
import json
import runpy
import time
from pathlib import Path

from pcbgate import kicad

from . import catalogue, library, pcb, place, planes, route, rules, sch
from .model import Board, DesignError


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
    if (folder / "lib").is_dir():
        from .model import add_library
        add_library(folder / "lib")
    ns = runpy.run_path(str(src))
    boards = [v for v in ns.values() if isinstance(v, Board)]
    if len(boards) != 1:
        raise Stop(f"{src} must define exactly one Board, found {len(boards)}")
    b = boards[0]
    b.folder = folder
    return b


def fingerprint(b):
    """Changes when anything that placement depends on changes."""
    parts = [(p.ref, p.footprint, sorted(p.pins.items()), p.edge, p.slide, p.fixed, p.gap, p.overhang, [(n.pin, n.ref, n.other, n.mm, n.weight) for n in p.near], sorted(p.draws.items())) for p in b.parts.values()]
    nets = [(n.name, n.kind, n.amps, n.weight, n.mate) for n in b.nets.values()]
    picks = [(c.ref, c.nets, len(c.options)) for c in b.choices]
    return hashlib.sha256(json.dumps([b.size, parts, nets, picks, b.apart], default=str).encode()).hexdigest()[:16]


def do_place(b, seconds, log, again=False):
    """Candidates to route, best first. The saved placement is used alone while the design has not changed."""
    path, key = b.folder / "placement.json", fingerprint(b)
    if path.exists() and not again:
        data = json.loads(path.read_text())
        if data["design"] == key:
            place.apply(b, data)
            clash = place.overlaps(b)
            if clash:
                raise Stop("placement.json has overlapping parts: " + "; ".join(clash[:5]))
            log("placement: taken from placement.json, the design has not changed")
            return [data]
    return place.solve(b, seconds=seconds, log=log)


def save_placement(b, sol):
    (b.folder / "placement.json").write_text(json.dumps({"design": fingerprint(b), **sol}, indent=1) + "\n")


def prove(b, candidates, log, most=6):
    """A placement is only as good as its routing, so route the candidates until one leaves nothing open. Keeps the best."""
    best = None
    for i, sol in enumerate(candidates[:most]):
        place.apply(b, sol)
        left = do_route(b, log, extra=60 if len(candidates) == 1 else 14)
        score = (left, len(b.routing["vias"]))
        if best is None or score < best[0]:
            best = (score, sol, b.routing)
        if not left:
            break
        if i + 1 < min(most, len(candidates)):
            log(f"  {left} open: trying the next placement")
    place.apply(b, best[1])
    b.routing = best[2]
    save_placement(b, best[1])
    return best[0][0]


def do_route(b, log, rounds=40, budget=200, extra=60):
    rails = planes.choose(b)
    masks, widths, dropped = planes.share(b, rails)
    if rails:
        log(f"inner power layer: {', '.join(masks) or 'none'}" + (f"; as tracks instead: {', '.join(dropped)}" if dropped else ""))
    ny, nx = int(round(b.size[1] / route.G)) + 1, int(round(b.size[0] / route.G)) + 1
    where = {"GND": True, **{r: planes.upsample(m, ny, nx, route.G) for r, m in masks.items()}}
    classes = rules.compile_rules(b, where)
    r = route.Router(b, classes, where)
    left = r.run_all(rounds=rounds, log=log, budget=budget, extra=extra)
    fast = [(x, y) for w in r.wires if w["kind"] in ("net", "leg") and (b.nets[w["net"]].edge_ns or 99) <= 5 for x, y in w["vias"]]
    stitches = r.stitch(beside=fast)
    tracks, vias = r.result()
    lim = b.stack.limits
    vias += [route.Via("GND", x, y, lim["via"], lim["drill"], why) for x, y, why in stitches]
    b.routing = dict(router=r, tracks=tracks, vias=vias, classes=classes, masks=masks, plane_width=widths, open=left)
    return left


def write(b, log):
    """Schematic, board, project and rules. The board's net names come from KiCad's own netlist of the schematic."""
    out = b.folder / "kicad"
    out.mkdir(exist_ok=True)
    where = sch.write(b, out)
    pro = kicad.Project(out, b.name)
    if not pro.file("pro").exists():
        pro.file("pro").write_text(json.dumps({"meta": {"filename": f"{b.name}.kicad_pro", "version": 3}}))
    netlist = kicad.read_netlist(pro)
    names, pin_net = sch.verify(b, netlist)
    log(f"schematic: {len(b.parts)} parts, {len(names)} nets, KiCad's netlist equals board.py")
    r = b.routing
    w = pcb.Writer(b, names, pin_net, where)
    w.outline()
    refs, legends, plate = w.plan_silk(r["vias"])
    for p in b.parts.values():
        w.footprint(p, refs[p.ref])
    for text, x, y, a, size in legends:
        w.text(text, x, y, a, size)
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
        w.zone("GND", layer, full, f"GND {layer}", priority=0)
    for z in b.pours:
        w.zone(z["net"], z["layer"], z["points"], z.get("name", z["net"]), priority=20, solid=True)
    w.write(pro.file("pcb"))
    pro.file("pro").write_text(json.dumps(pcb.project(b, r["classes"], names), indent=2) + "\n")
    pro.file("dru").write_text(pcb.design_rules(b, r["classes"], names))
    b.net_names = names
    b.unlabelled = [k for k, v in refs.items() if v is None and b.parts[k].assemble != "none"]
    return pro


def build(folder, seconds=40, again=False, log=print):
    t0 = time.time()
    b = load(folder)
    log(f"{b.title}: {len(b.parts)} parts, {len(b.nets)} nets, {len(b.calcs)} calculations, {b.size[0]:g} x {b.size[1]:g} mm, {len(b.layers)} layers")
    bad = b.problems()
    if bad:
        raise Stop("the description does not hold together:\n  - " + "\n  - ".join(bad))
    candidates = do_place(b, seconds, log, again)
    bad = b.problems()
    if bad:
        raise Stop("after placement:\n  - " + "\n  - ".join(bad))
    prove(b, candidates, log)
    pro = write(b, log)
    log(f"written to {pro.root} in {time.time() - t0:.0f} s")
    return b, pro
