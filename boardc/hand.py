"""What somebody changed by hand in KiCad goes back into layout.py.

A person sees in a minute what a machine searches for in an hour, and KiCad is where a person draws. But the next build writes the KiCad files again. So `boardc adopt` compares the
board with the drawing, part by part and wire by wire, and writes the differences down as lines of layout.py. Then it draws the result and compares once more, so nothing gets lost
without a word."""
import math
import re
import time

from . import build, pcb, pen, planes, sketch
from .sexp import kid, kids, parse

NEAR = 0.002                                                 # mm. KiCad stores nanometres, layout.py a tenth of a micrometre


def _net_names(b, tree):
    """KiCad's name of a net -> ours, told by the pads that lie on it."""
    out = {}
    for f in kids(tree, "footprint"):
        ref = next((p[2] for p in kids(f, "property") if p[1] == "Reference"), "")
        if ref in b.parts:
            for q in kids(f, "pad"):
                net = kid(q, "net")
                if net and str(q[1]) in b.parts[ref].pins:
                    out[net[-1]] = b.parts[ref].pins[str(q[1])]
    return out


def _arc(a, m, z):
    """The corners of a line that follows an arc through three points, 10 degrees at a time."""
    (ax, ay), (bx, by), (cx, cy) = a, m, z
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-9:
        return [a, z]
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    r, t0, tm, t1 = math.dist(a, (ux, uy)), *(math.atan2(y - uy, x - ux) for x, y in (a, m, z))
    turn = (t1 - t0) % math.tau
    if (tm - t0) % math.tau > turn:
        turn -= math.tau
    n = max(2, math.ceil(abs(turn) / math.radians(10)))
    return [a, *((ux + r * math.cos(t0 + turn * i / n), uy + r * math.sin(t0 + turn * i / n)) for i in range(1, n)), z]


def read(b):
    """(tracks {net: [(layer, a, z, width)]}, vias {net: [(x, y)]}, areas [(name, net, layer, corners)], what cannot be taken over) of the KiCad board as it is now."""
    tree = parse((b.folder / "kicad" / f"{b.name}.kicad_pcb").read_text(encoding="utf-8"))
    ours, tracks, vias, areas, said = _net_names(b, tree), {}, {}, [], []
    at = lambda g, k: (round(float(kid(g, k)[1]) - pcb.OX, 4), round(float(kid(g, k)[2]) - pcb.OY, 4))
    for f in kids(tree, "footprint"):
        ref = next((p[2] for p in kids(f, "property") if p[1] == "Reference"), "")
        if ref not in b.parts:
            said.append(f"{ref or 'a footprint'} is not in board.py. A part belongs there first")
        elif (kid(f, "layer")[1] == "B.Cu") != (b.parts[ref].side == "bottom"):
            said.append(f'{ref} is on the other side now. Say it in board.py: side="{"bottom" if kid(f, "layer")[1] == "B.Cu" else "top"}"')
    for g in tree:
        if not isinstance(g, list) or g[0] not in ("segment", "arc", "via", "zone"):
            continue
        net = (kid(g, "net") or [""])[-1]
        name = ours.get(net)
        if not name:
            if g[0] != "zone":
                said.append(f"a {g[0]} on {net or 'no net'} at {at(g, 'at' if g[0] == 'via' else 'start')}: no part of board.py is on that net")
        elif g[0] == "via":
            vias.setdefault(name, []).append(at(g, "at"))
            if abs(float(kid(g, "size")[1]) - b.stack.limits["via"]) > 1e-3 or abs(float(kid(g, "drill")[1]) - b.stack.limits["drill"]) > 1e-3:
                said.append(f"a via of {name} at {at(g, 'at')} has another size. All vias of this tool are {b.stack.limits['via']:g}/{b.stack.limits['drill']:g} mm")
        elif g[0] == "zone":
            label, layer, outline = kid(g, "name"), kid(g, "layer") or kid(g, "layers"), kid(kid(g, "polygon"), "pts") if kid(g, "polygon") else None
            if outline and len(layer) == 2:
                areas.append((label[1] if label else "", name, layer[1], [(round(float(q[1]) - pcb.OX, 3), round(float(q[2]) - pcb.OY, 3)) for q in kids(outline, "xy")]))
        else:
            pts = [at(g, "start"), at(g, "end")] if g[0] == "segment" else _arc(at(g, "start"), at(g, "mid"), at(g, "end"))
            tracks.setdefault(name, []).extend((kid(g, "layer")[1], u, v, round(float(kid(g, "width")[1]), 4)) for u, v in zip(pts, pts[1:]) if math.dist(u, v) > 1e-4)
    return tracks, vias, areas, said


def _joined(rows):
    """Straight wires as long as they go: KiCad joins what the router writes in pieces, and a comparison may not trip over that."""
    todo, out = {}, []
    for layer, a, z, w in rows:
        dx, dy = z[0] - a[0], z[1] - a[1]
        n = math.hypot(dx, dy)
        dx, dy = dx / n, dy / n
        if (round(dx, 3), round(dy, 3)) < (0, 0) or (abs(dx) < 1e-3 and dy < 0):
            dx, dy = -dx, -dy
        key = (layer, round(w, 3), round(math.atan2(dy, dx), 2), round((-a[0] * dy + a[1] * dx) / NEAR / 4))
        todo.setdefault(key, []).append((dx, dy, a, z))
    for (layer, w, _, _), pieces in todo.items():
        dx, dy = pieces[0][:2]
        spans = sorted(tuple(sorted(((p[0] * dx + p[1] * dy, p) for p in (a, z)))) for _, _, a, z in pieces)
        lo, hi = spans[0]
        for u, v in spans[1:]:
            if u[0] <= hi[0] + NEAR:
                hi = max(hi, v)
            else:
                out.append((layer, lo[1], hi[1], w))
                lo, hi = u, v
        out.append((layer, lo[1], hi[1], w))
    return out


def _same(a, z):
    near = lambda p, q: math.dist(p, q) <= NEAR * 2
    return a[0] == z[0] and abs(a[3] - z[3]) < 1e-3 and (near(a[1], z[1]) and near(a[2], z[2]) or near(a[1], z[2]) and near(a[2], z[1]))


def differences(b, tracks, vias, drawn, bored):
    """{net: (wires to take away, wires to add, vias to take away, vias to add)}, only for nets that differ."""
    out = {}
    for net in dict.fromkeys([*tracks, *vias, *drawn, *bored]):
        want, have = _joined(tracks.get(net, [])), _joined(drawn.get(net, []))
        less = [h for h in have if not any(_same(h, w) for w in want)]
        more = [w for w in want if not any(_same(h, w) for h in have)]
        gone = [v for v in dict.fromkeys(bored.get(net, [])) if not any(math.dist(v, q) <= NEAR * 2 for q in vias.get(net, []))]
        new = [v for v in dict.fromkeys(vias.get(net, [])) if not any(math.dist(v, q) <= NEAR * 2 for q in bored.get(net, []))]
        if less or more or gone or new:
            out[net] = (less, more, gone, new)
    return out


def _chains(rows):
    """Wires that follow one another, as (layer, width, points)."""
    left, out = list(rows), []
    while left:
        layer, a, z, w = left.pop(0)
        line, grown = [a, z], True
        while grown:
            grown = False
            for r in left:
                if r[0] == layer and abs(r[3] - w) < 1e-3:
                    end = next(((i, o) for i in (0, -1) for p, o in ((r[1], r[2]), (r[2], r[1])) if math.dist(line[i], p) <= NEAR), None)
                    if end:
                        line.insert(0, end[1]) if end[0] == 0 else line.append(end[1])
                        left.remove(r)
                        grown = True
                        break
        out.append((layer, w, line))
    return out


def lines(diff):
    """The differences as lines of layout.py."""
    say, t = lambda p: f"({p[0]:.7g}, {p[1]:.7g})", []
    for net, (less, more, gone, new) in diff.items():
        if less:
            t += _rows(f'    p.erase("{net}", ', [f'("{l}", {say(a)}, {say(z)})' for l, a, z, _ in less])
        if gone:
            t += _rows(f'    p.erase("{net}", ', [say(v) for v in gone])
        for layer, w, pts in _chains(more):
            t += _rows(f'    p.track("{net}", ', [say(pts[0]), *(f'"-", {say(q)}' for q in pts[1:])], f', w={w:g}, layer="{layer}")')
        if new:
            t += _rows(f'    p.via("{net}", ', [say(v) for v in new])
    return t


def _rows(head, items, tail=")", width=150):
    out, line = [], head
    for i, item in enumerate(items):
        last = i == len(items) - 1
        if len(line) + len(item) > width and line.strip() and line != head:
            out.append(line.rstrip())
            line = " " * len(head)
        line += item + (tail if last else ", ")
    return [*out, line]


def _place(page, ref, spot):
    """Move a part in the text. Where layout.py says it in another way than p.place(), a line of its own goes before the first copper."""
    new = f"{ref}=({spot[0]:g}, {spot[1]:g}" + (f", {spot[2]:g})" if spot[2] % 360 else ")")
    inside = re.compile(rf"(p\.place\([^#\n]*?)\b{re.escape(ref)}=\([^()]*\)")
    if len(inside.findall(page)) == 1:
        return inside.sub(lambda m: m[1] + new, page)
    first = re.search(r"(?m)^    p\.(track|route|pair|lines|taps|tap|cool|via|area|stitch|map|width)\b", page)
    i = first.start() if first else len(page)
    return page[:i] + f"    p.place({new})          # moved in KiCad\n" + page[i:]


def _drawing(b):
    """(tracks, vias) of the drawing on this board, in the shape of read()."""
    tracks, vias = {}, {}
    for t in b.routing["tracks"]:
        tracks.setdefault(t.net, []).append((t.layer, (t.x0, t.y0), (t.x1, t.y1), t.w))
    for v in b.routing["vias"]:
        vias.setdefault(v.net, []).append((v.x, v.y))
    return tracks, vias


def adopt(folder, log=print):
    """Parts and copper of the KiCad board into layout.py, which is made if there is none. What was changed, and what could not be taken over."""
    b = build.load(folder)
    path, fresh = b.folder / "layout.py", not pen.exists(b)
    data, _ = build.from_kicad(b)
    tracks, vias, areas, said = read(b)
    if fresh:
        masks, _, _ = planes.share(b, planes.choose(b))
        page = re.sub(r"(?ms)^    # --- copper: the most delicate first ---.*", "", sketch.text(b, masks)).rstrip() + "\n"
        page = page.replace("Take over one group at a time: move its parts, replace its nets in p.route() by p.track(), p.area() and p.pair(), and write down why.", "Every wire is where it was in KiCad.")
        moved = []
    else:
        page = path.read_text(encoding="utf-8")
        pen.draw(b, lambda s: None)
        moved = [r for r, q in data["parts"].items() if not b.parts[r].fixed and (abs(b.parts[r].x - q[0]) > NEAR or abs(b.parts[r].y - q[1]) > NEAR or abs((b.parts[r].rot - q[2] + 180) % 360 - 180) > 0.01)]
        for r in moved:
            page = _place(page, r, data["parts"][r])
    was = path.read_text(encoding="utf-8") if not fresh else None
    try:
        path.write_text(page, encoding="utf-8")
        b = build.load(folder)
        pen.draw(b, lambda s: None)
        diff = differences(b, tracks, vias, *_drawing(b))
        known = {(p["name"], p["layer"]) for p in b.pours}
        extra = [f'    p.area("{net}", "{layer}", {", ".join(f"({x:g}, {y:g})" for x, y in pts)}, name="{name or net}")' for name, net, layer, pts in areas
                 if layer in ("F.Cu", "B.Cu") and (name, layer) not in known and not name.startswith((*b.grounds, "teardrop", "$"))]
        drawn = {(p["name"], p["layer"]): p["points"] for p in b.pours}
        for name, net, layer, pts in areas:
            mine = drawn.get((name, layer))
            if mine and (len(mine) != len(pts) or any(min(math.dist(q, z) for z in mine) > 0.01 for q in pts)):
                said.append(f'the area {name} of {net} has another shape now: p.area("{net}", "{layer}", {", ".join(f"({x:g}, {y:g})" for x, y in pts)}, name="{name}")')
        if diff or extra:
            page = page.rstrip() + f'\n\n    p.step("From KiCad, {time.strftime("%Y-%m-%d")}", "{"The copper as it was" if fresh else "Changed by hand there. Say why"}")\n' + "\n".join([*lines(diff), *extra]) + "\n"
            path.write_text(page, encoding="utf-8")
            b = build.load(folder)
            pen.draw(b, lambda s: None)
            rest = differences(b, tracks, vias, *_drawing(b))
            if rest:
                raise build.Stop(f"the copper of {', '.join(list(rest)[:6])} could not be written down exactly. layout.py is as it was")
    except Exception:
        path.write_text(was, encoding="utf-8") if was is not None else path.unlink(missing_ok=True)
        raise
    log(f"layout.py {'holds the whole board now' if fresh else 'follows KiCad'}: {len(moved)} parts moved, " + (f"copper of {len(diff)} nets " + ("written down" if fresh else f"changed: {', '.join(list(diff)[:8])}") if diff else "no copper changed") + (f", {len(extra)} areas added" if extra else ""))
    for line in said:
        log(f"  not taken over: {line}")
    return dict(moved=moved, nets=list(diff), areas=len(extra), said=said)
