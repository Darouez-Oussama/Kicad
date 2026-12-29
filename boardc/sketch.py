"""A first drawing, to be improved, and where it is weakest.

A large board deserves a layout with a reason for every step. But an empty page with 180 parts takes hours, and the automatic layout cannot be edited. So the placer makes the first
sketch, `boardc sketch` writes it down as layout.py, and the wires stay with the router. The designer then takes over one group after the other: moves its parts, draws its copper, and
says why. Whatever is still left to the router finds its way round that again, so the board is whole after every change.

`boardc draw` ends with the weakest spots of the drawing, worst first. A designer who works with coordinates does not see that a wire goes round half the board: a number does."""
import math

from . import build, pen, place, planes

TODO = "found by the placer. Say why, or change it"
OHM = 0.49e-3                                                # of a square of 35 um copper


# --- writing it down -----------------------------------------------------------------------------------------------------------------

def _call(name, refs, b, say=lambda r: "", width=150):
    """p.place(...) lines of a readable length."""
    out, line = [], []
    for r in refs:
        p = b.parts[r]
        item = f"{r}=({p.x:g}, {p.y:g}" + (f", {p.rot:g})" if p.rot % 360 else ")")
        if line and len(", ".join([*line, item])) > width:
            out.append(line)
            line = []
        line.append(item)
    return [f"    p.{name}({', '.join(x)})" for x in [*out, line] if x]


def _kinds(b, nets):
    """The nets in the order in which they deserve the free space: fast ones, heavy ones, and the rest."""
    fast = [n for n in nets if b.nets[n].kind not in ("power", "switch") and (b.nets[n].edge_ns and b.nets[n].edge_ns <= 5 or b.nets[n].mate or b.nets[n].kind == "clock")]
    heavy = sorted((n for n in nets if n not in fast and (b.nets[n].kind in ("power", "switch") or b.nets[n].amps >= 0.3)), key=lambda n: -b.nets[n].amps)
    return fast, heavy, [n for n in nets if n not in fast and n not in heavy]


def text(b, masks, narrow=()):
    """layout.py for the board as it is placed now. narrow: nets that found no way once the others were there."""
    q = lambda names: ", ".join(f'"{n}"' for n in names)
    t = [f'"""The layout of {b.title}. The first sketch is the placer\'s: whatever still says "{TODO.split(".")[0]}" has no reason yet.', "",
         "Take over one group at a time: move its parts, replace its nets in p.route() by p.track(), p.area() and p.pair(), and write down why. `boardc draw` names what does not fit, and the weakest",
         'spots. docs/draw-a-board.md lists the tools."""', "", "", "def draw(p):"]
    order = sorted(masks, key=lambda r: -int(masks[r].sum()))
    for i, rail in enumerate(order):
        if i == 0:
            t.append(f'    p.plane("{rail}")')
            continue
        for ring in planes.outlines(masks[rail]):
            t.append(f'    p.plane("{rail}", {", ".join(f"({x:.4g}, {y:.4g})" for x, y in _simple(ring))})')
    t += ["", "    # --- places ---"]
    for g in b.groups:
        refs = [p.ref for p in b.parts.values() if p.group == g and not p.fixed]
        if refs:
            main = [p for p in (b.parts[r] for r in refs) if p.ref[0] in "UJLQY"]
            t += ["", f'    p.step("{g}", "{TODO}")' + (f"          # {', '.join(f'{p.ref} {p.value}' for p in main[:5])}" if main else ""), *_call("place", refs, b)]
    picks = {}
    for c in b.choices:
        if c.picked >= 0:
            p = b.parts[c.ref]
            picks.setdefault(c.ref, []).extend((n, k) for n, k in zip(c.nets, c.options[c.picked][0]))
    if picks:
        t += ["", '    p.step("Pins", "' + TODO + '")']
        for ref, rows in picks.items():
            t.append(f"    p.pins(\"{ref}\", **{{" + ", ".join(f'"{n}": "{k}"' for n, k in rows) + "})")
    t += ["", "    # --- copper: the most delicate first ---"]
    inner = ["GND", *order]
    used = {n for p in b.parts.values() for n in p.pins.values()}
    count = {n: len(b.on(n)) for n in used}
    fast, heavy, rest = _kinds(b, [n for n in b.nets if n in used and n not in inner and n not in narrow and count[n] > 1])
    if hot := [p.ref for p in b.parts.values() if p.watts > 0.2 and _pad(p)]:
        t += ["", '    p.step("Cooling", "The vias under a chip are where its pad is, so everything else goes round them")', *[f'    p.cool("{r}")' for r in hot]]
    for title, why, nets in (("Narrow places", "The router found no way for these once the others were there, so they come first", list(narrow)),
                             ("Fast wires", "Short and without a via, over unbroken ground. Draw these first: p.pair and p.track", fast), ("Planes", "A via beside every pad that belongs to a plane", None),
                             ("Heavy wires", "Wide and short. Draw them as p.area", heavy), ("Slow wires", "Nothing here is fast or carries current, so the router may find the way", rest)):
        if nets is None:
            t += ["", f'    p.step("{title}", "{why}")', f"    p.taps({q(inner)})"]
        elif nets:
            t += ["", f'    p.step("{title}", "{why}")', *_wrap("p.route", nets, q)]
    return "\n".join([*t, "    p.stitch()", ""])


def _wrap(call, nets, q, width=150):
    rows, line = [], []
    for n in nets:
        if line and len(q([*line, n])) > width:
            rows.append(line)
            line = []
        line.append(n)
    rows.append(line)
    return [f"    {call}(" + (",\n" + " " * (5 + len(call))).join(q(r) for r in rows) + ")"]


def _pad(p):
    from . import route
    return any(route.cooling_pad(p, q) and q.number and not any(o.number == q.number and o.kind == "thru_hole" for o in p.fp.pads) for q in p.fp.pads)


def _simple(ring):
    """Corners only."""
    out = []
    n = len(ring)
    for i in range(n):
        (ax, ay), (bx, by), (cx, cy) = ring[i - 1], ring[i], ring[(i + 1) % n]
        if abs((bx - ax) * (cy - by) - (by - ay) * (cx - bx)) > 1e-6:
            out.append((bx, by))
    return out


def write(folder, seconds=40, log=print):
    """layout.py from the placement of the last build, or from a new one."""
    import json
    b = build.load(folder)
    if pen.exists(b):
        raise build.Stop("there is a layout.py already. It is yours, so it stays. Rename it if you want a new sketch")
    path = b.folder / "placement.json"
    data = json.loads(path.read_text()) if path.exists() else {}
    if data.get("design") == b.key:
        log("the placement of the last build")
    else:
        build.try_out(b, log)                                # a circuit that is not finished is not worth a place
        data = place.solve(b, seconds=seconds, log=log)[0]
    place.apply(b, data)
    masks, _, _ = planes.share(b, planes.choose(b))
    out, narrow, best = b.folder / "layout.py", [], None
    for _ in range(3):                                       # nets that stay open get their turn before the others
        page = text(b, masks, narrow)
        out.write_text(page, encoding="utf-8")
        p = pen.draw(build.load(folder), lambda s: None)
        lost = list(dict.fromkeys(t.split(":")[0] for kind, t, _, _ in p.faults() if kind == "open"))
        if best is None or len(lost) < best[0]:
            best = (len(lost), page)
        fresh = [n for n in lost if n not in narrow and n in b.nets and b.nets[n].kind != "ground" and n not in masks]
        if not fresh:
            break
        fresh = list(dict.fromkeys(m for n in fresh for m in (n, b.nets[n].mate) if m))          # the two wires of a pair stay together
        narrow = [*fresh, *narrow]
        log(f"no way for {', '.join(fresh)}: they come first in the next try")
    out.write_text(best[1], encoding="utf-8")
    return out


# --- where it is weakest --------------------------------------------------------------------------------------------------------------

def _tree(pts):
    """Length of the shortest tree between these points, in the metric of tracks."""
    if len(pts) < 2:
        return 0.0
    d = lambda a, z: max(abs(a[0] - z[0]), abs(a[1] - z[1])) + (math.sqrt(2) - 1) * min(abs(a[0] - z[0]), abs(a[1] - z[1]))
    left, near, total = set(range(1, len(pts))), {i: d(pts[0], pts[i]) for i in range(1, len(pts))}, 0.0
    while left:
        i = min(left, key=near.get)
        total += near[i]
        left.remove(i)
        for j in left:
            near[j] = min(near[j], d(pts[i], pts[j]))
    return total


def weak(p, most=8):
    """[(weight, text, x, y)]: what a better drawing would change first. None of it is a fault."""
    from .place import pad_xy
    b, out = p.b, []
    inner = {"GND", *p.rails()}
    by, holes = {}, {}
    for t in p.tracks:
        by.setdefault(t.net, []).append(t)
    for v in p.vias:
        holes.setdefault(v.net, []).append(v)
    for net, ts in by.items():
        n = b.nets.get(net)
        if n is None or net in inner:
            continue
        have = sum(math.dist((t.x0, t.y0), (t.x1, t.y1)) for t in ts)
        pads = [min(pad_xy(q, k), key=lambda s: s) for q, k in b.on(net)]
        best = _tree(pads)
        mid = max(ts, key=lambda t: math.dist((t.x0, t.y0), (t.x1, t.y1)))
        x, y = (mid.x0 + mid.x1) / 2, (mid.y0 + mid.y1) / 2
        fast = n.kind == "clock" or bool(n.edge_ns and n.edge_ns <= 5) or bool(n.mate)
        extra, vias = have - best, len(holes.get(net, [])) if n.kind not in ("power", "switch") else 0
        if extra > 8 and have > 1.35 * best:
            out.append((extra * (3 if fast else 1.5 if n.amps >= 0.3 else 0.6), f"{net} takes {have:.0f} mm where {best:.0f} would do: move or turn a part at one end, or give it another pin", x, y))
        if vias and (fast or vias > 2):
            out.append((vias * (8 if fast else 2.5), f"{net}{' is fast and' if fast else ''} changes its layer {vias} times", x, y))
        if n.amps >= 0.3 and not any(q["net"] == net for q in b.pours):
            mv = n.amps * OHM * sum(math.dist((t.x0, t.y0), (t.x1, t.y1)) / t.w for t in ts) * 1e3
            room = (n.drop or 0.05) * 1e3
            if mv > 0.3 * room:
                out.append((25 * min(mv / room, 3), f"{net} carries {n.amps:g} A in tracks and loses up to {mv:.0f} mV: draw it as an area", x, y))
    for a, z, d, m, why in place.near_report(b):
        if d > m:
            x, y = pad_xy(b.parts[a], next(iter(b.parts[a].pins)))[0]
            w = next((n.weight for n in b.parts[a].near if z.startswith(n.ref + ".")), 5)
            out.append((w * (d / m) * 1.2, f"{a} ({b.parts[a].value}) stands {d:.1f} mm from {z}, wanted {m:g}" + (f": {why}" if why else ""), x, y))
    return sorted(out, key=lambda q: -q[0])[:most]


def too_big(b):
    """Why the automatic layout is not the last word on this board, or ""."""
    n, amps = sum(p.assemble != "none" for p in b.parts.values()), max((q.amps for q in b.nets.values() if q.kind in ("power", "switch")), default=0)
    fast = sorted({q.name for q in b.nets.values() if q.edge_ns and q.edge_ns <= 2 and q.kind not in ("power", "switch")})
    why = ([f"{n} parts"] if n > 100 else []) + ([f"{amps:g} A"] if amps >= 1.5 else []) + ([f"{len(fast)} fast wires"] if len(fast) > 8 else [])
    return " and ".join(why)
