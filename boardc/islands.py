"""Parts of a board that no wire joins to the rest: the field side of optocouplers, the contacts of a relay, the far side of a transformer.

Which nets those are is found, not declared: follow the wires from GND through every part, but never across one that isolates. What is not reached is a side of its own. The designer
says where it lives, how far everything else has to stay away, and who says that this is enough:

    b.island("Field", ["GND_F"], box=(0, 0, 30, 60), gap=2.0, why="24 V inputs of a machine: against noise, not for safety")

The box touches the edge of the board. Its ground is poured inside it on every layer, the ground of the board outside, and the border runs down the middle of the gap. A part that
isolates stands across the border. The gap is measured on the finished copper, on every layer, between everything on one side and everything on the other.

This tool does not know the law. For voltages that can hurt somebody the gap comes from a standard and from a person who knows it: b.hazard() keeps the order sheet closed until then."""
import math
from dataclasses import dataclass

import numpy as np

from . import bench
from .model import DesignError
from .place import turn


@dataclass
class Island:
    name: str
    nets: list                       # what lives there, by one net of each separate circuit
    boxes: list                      # rectangles, mm
    gap: float
    why: str


def groups(b, p):
    """[[pad numbers]] of the sides of a part that isolates, or None."""
    if p.isolates:
        return [[str(q) for q in g] for g in p.isolates]
    k = bench.card(b, p) or {}
    if "isolates" in k:
        return [[str(q) for q in g] for g in k["isolates"]]
    if k.get("model") == "opto":
        return [[str(x) for x in pair] for a, c, col, em in k["channels"] for pair in ((a, c), (col, em))]
    if k.get("model") == "relay":
        return [[str(q) for q in k["coil"]["pins"]], *[[str(q) for q in c if q] for c in k["contacts"]]]
    return None


def domains(b):
    """[set of nets], the one with GND first. Two nets are in one domain when any part that does not isolate joins them."""
    up = {n: n for n in b.nets}

    def root(n):
        while up[n] != n:
            up[n] = up[up[n]]
            n = up[n]
        return n
    for p in b.parts.values():
        g = groups(b, p) if p.assemble != "none" else None
        for pins in g or [list(p.pins)]:
            nets = [p.pins[q] for q in pins if q in p.pins]
            for n in nets[1:]:
                up[root(n)] = root(nets[0])
    for c in b.choices:
        nets = [*c.nets, *b.parts[c.ref].pins.values()]
        for n in nets[1:]:
            up[root(n)] = root(nets[0])
    out = {}
    for n in b.nets:
        out.setdefault(root(n), set()).add(n)
    return sorted(out.values(), key=lambda s: "GND" not in s)


def where(b):
    """{net: number of its island, from 1}. What is not in it belongs to the rest of the board. Raises when a separate circuit has no place."""
    out = {}
    for d in domains(b)[1:]:
        hit = [i for i, q in enumerate(b.islands, 1) if set(q.nets) & d]
        if hit:
            out.update({n: hit[0] for n in d})
    return out


def problems(b):
    out = []
    for d in domains(b)[1:]:
        used = sorted(n for n in d if b.on(n))
        if used and not any(set(q.nets) & d for q in b.islands):
            out.append(f"nothing joins {', '.join(used[:4])}{' and others' if len(used) > 4 else ''} to GND. If a part isolates them on purpose, say where they live: b.island(name, [\"{used[0]}\"], box=..., gap=..., why=...)")
    if b.islands and not out:
        stand = across(b)
        for p in b.parts.values():
            s = sides(b, p, where(b)) if groups(b, p) and p.assemble != "none" and not p.fixed else {}
            if len(s) == 2 and p.ref not in stand and border(b, b.islands[max(s) - 1]):
                out.append(f"{p.ref} ({p.value}): its pads are mixed, so no straight border runs between its two sides. Take a part whose sides face each other, or give the island a second box that reaches round, and draw this place in layout.py")
    known = {n for d in domains(b)[1:] for n in d}
    for q in b.islands:
        if lost := [n for n in q.nets if n not in known]:
            out.append(f"island {q.name}: {', '.join(lost)} {'is' if len(lost) == 1 else 'are'} joined to GND by some part, so nothing is isolated there")
    return out


# --- on the board ---------------------------------------------------------------------------------------------------------------------

def depth(b, ny, nx, g):
    """{island or 0: millimetres that copper may still grow at each cell before it enters the gap}. Negative in the gap and on the wrong side."""
    yy, xx = np.mgrid[0:ny, 0:nx] * float(g)
    return {i: room(b, i, xx, yy) for i in range(len(b.islands) + 1)}


def room(b, i, x, y):
    """The same at one point, or at many. The edge of the board is no border."""
    W, H = b.size

    def to(q):                                               # distance to a box from outside, and to its rim from inside, negative there
        x0, y0, x1, y1 = q
        far = 1e6
        l, r, t, d = (x - x0 if x0 > 0 else far + 0 * x), (x1 - x if x1 < W else far + 0 * x), (y - y0 if y0 > 0 else far + 0 * y), (y1 - y if y1 < H else far + 0 * y)
        dx, dy = np.maximum(np.maximum(-l, -r), 0), np.maximum(np.maximum(-t, -d), 0)
        inside = np.minimum(np.minimum(l, r), np.minimum(t, d))
        return np.where((dx <= 0) & (dy <= 0), -inside, np.hypot(dx, dy))
    if not b.islands:
        return np.full(np.shape(x), 1e6)
    if i:
        return np.max([-to(q) for q in b.islands[i - 1].boxes], axis=0) - b.islands[i - 1].gap / 2
    return np.min([to(q) - k.gap / 2 for k in b.islands for q in k.boxes], axis=0)


def rings(b, i, g=0.2):
    """Outlines of the copper of an island, or of the rest of the board: half the gap from the border."""
    from . import planes
    W, H = b.size
    ny, nx = int(round(H / g)) + 1, int(round(W / g)) + 1
    ok = depth(b, ny, nx, g)[i] >= g / 2 - 1e-6                # a cell is drawn half its size to each side
    edge = max(1, int(math.ceil((b.stack.limits["edge"] + 0.05) / g)))
    ok[:edge] = ok[-edge:] = ok[:, :edge] = ok[:, -edge:] = False
    return planes.outlines(ok, g)


def border(b, q):
    """("x" or "y", where, +1 when the island is on the low side) if the border of this island is one straight line, else None."""
    W, H = b.size
    if len(q.boxes) != 1:
        return None
    x0, y0, x1, y1 = q.boxes[0]
    if y0 <= 0 and y1 >= H and (x0 <= 0) != (x1 >= W):
        return ("x", x1, 1) if x0 <= 0 else ("x", x0, -1)
    if x0 <= 0 and x1 >= W and (y0 <= 0) != (y1 >= H):
        return ("y", y1, 1) if y0 <= 0 else ("y", y0, -1)
    return None


def sides(b, p, home):
    """{island or 0: [(x, y) of its pads, in footprint coordinates]} of a part that isolates."""
    out = {}
    for f in p.fp.pads:
        if f.number in p.pins:
            out.setdefault(home.get(p.pins[f.number], 0), []).append((f.x, f.y))
    return out


def across(b):
    """{ref: (turn, "x" or "y", coordinate)} for parts that stand across a straight border: turned with each side to its own, and centred on it."""
    home, out = where(b), {}
    for p in b.parts.values():
        s = sides(b, p, home) if groups(b, p) else {}
        if len(s) != 2 or p.fixed:
            continue
        (i, mine), = [(k, v) for k, v in s.items() if k] if 0 in s else [(max(s), s[max(s)])]
        rest = next(v for k, v in s.items() if k != i)
        line = border(b, b.islands[i - 1])
        if not line:
            continue
        axis, at, low = line
        best = None
        for r in p.rots:
            u = [turn(x, y, r)[axis == "y"] for x, y in mine]
            v = [turn(x, y, r)[axis == "y"] for x, y in rest]
            free, middle = (min(v) - max(u), (min(v) + max(u)) / 2) if low == 1 else (min(u) - max(v), (min(u) + max(v)) / 2)
            if best is None or free > best[0]:
                best = (free, r, middle)
        if best and best[0] > 0:
            out[p.ref] = (best[1], axis, at - best[2])
    return out


def homes(b):
    """{ref: area} for the parts of each side, so that the placer keeps them on it. The floor plan of the designer goes first."""
    if not b.islands:
        return {}
    home, stand, out = where(b), across(b), {}
    W, H = b.size
    for p in b.parts.values():
        if p.ref in stand or p.fixed or p.ref in b.homes:
            continue
        s = {home.get(n, 0) for n in p.pins.values()}
        if len(s) != 1:
            continue
        i = s.pop()
        reach = max(abs(v) for v in p.fp.court) if i else 0
        if i:
            x0, y0, x1, y1 = max(b.islands[i - 1].boxes, key=lambda q: (q[2] - q[0]) * (q[3] - q[1]))
            g = b.islands[i - 1].gap / 2
            box = (x0 + (g if x0 > 0 else 0), y0 + (g if y0 > 0 else 0), x1 - (g if x1 < W else 0), y1 - (g if y1 < H else 0))
        else:
            box = [0.0, 0.0, W, H]
            for q in b.islands:
                line = border(b, q)
                if line:
                    axis, at, low = line
                    k = 0 if axis == "x" else 1
                    box[k if low == 1 else k + 2] = (max if low == 1 else min)(box[k if low == 1 else k + 2], at + low * q.gap / 2)
            reach = max(abs(v) for v in p.fp.court)
            box = tuple(box)
        reach = min(reach, (box[2] - box[0]) / 2 - 0.1, (box[3] - box[1]) / 2 - 0.1)
        if p.edge:
            continue
        out[p.ref] = (box[0] + reach, box[1] + reach, box[2] - reach, box[3] - reach)
    return out


def astray(b):
    """Pads that stand on the wrong side, or too close to the border: [text]."""
    if not b.islands:
        return []
    g, (W, H), home = 0.1, b.size, where(b)
    d = depth(b, int(round(H / g)) + 1, int(round(W / g)) + 1, g)
    out = []
    for p in b.parts.values():
        for q in p.fp.pads:
            net = p.pins.get(q.number)
            if net is None:
                continue
            u, v = turn(q.x, q.y, p.rot)
            x, y = p.x + u, p.y + v
            i = home.get(net, 0)
            half = min(q.w, q.h) / 2
            if not (0 <= x <= W and 0 <= y <= H):
                continue
            free = d[i][int(round(y / g)), int(round(x / g))] - half
            if free < -0.15:
                out.append(f"{p.ref}.{q.number} ({net}) stands {-free:.1f} mm too far towards the {'rest of the board' if i else 'island'}")
    return list(dict.fromkeys(out))


def measured(b, cu, names):
    """[(island, smallest distance between its copper and anything else, layer, x, y)] on the finished board."""
    from scipy.ndimage import distance_transform_edt
    home, out, g = where(b), [], 0.1
    real = {names.get(n, n): i for n, i in home.items()}
    all_ = set(cu.tracks) | set(cu.vias) | set(cu.pads) | set(cu.fills)
    for i, q in enumerate(b.islands, 1):
        best = None
        for layer in cu.layers:
            here, there = None, None
            for net in all_:
                r = cu.raster(net, layer, g)
                if real.get(net, 0) == i:
                    here = r if here is None else here | r
                else:
                    there = r if there is None else there | r
            if here is None or there is None or not here.any() or not there.any():
                continue
            d = distance_transform_edt(~there) * g
            d[~here] = 1e9
            y, x = np.unravel_index(np.argmin(d), d.shape)
            if best is None or d[y, x] < best[0]:
                best = (float(d[y, x]), layer, x * g, y * g)
        if best:
            out.append((q, *best))
    return out


def make(b, name, nets, box, gap, why):
    if len(why.split()) < 5:
        raise DesignError(f"island {name}: say in a sentence what the gap is for, and who or what says that {gap:g} mm are enough")
    boxes = [tuple(map(float, q)) for q in ([box] if isinstance(box[0], (int, float)) else box)]
    W, H = b.size
    for x0, y0, x1, y1 in boxes:
        if not (x0 < x1 and y0 < y1):
            raise DesignError(f"island {name}: a box is (left, top, right, bottom) in mm")
    if not any(x0 <= 0 or y0 <= 0 or x1 >= W or y1 >= H for x0, y0, x1, y1 in boxes):
        raise DesignError(f"island {name}: it has to touch the edge of the board")
    for n in nets:
        if str(n).upper().startswith(("GND", "0V", "COM_")):
            b.net(n, kind="ground", v=(0, 0))
    for p in b.parts.values():                               # a screw joins what it touches: here it gets a hole without copper
        if p.ref[0] == "H" and p.fixed and any(x0 - gap <= p.fixed[0] <= x1 + gap and y0 - gap <= p.fixed[1] <= y1 + gap for x0, y0, x1, y1 in boxes) and p.pins:
            size = p.value
            p.symbol, p.footprint, p.pins = "Mechanical:MountingHole", {"M3": "MountingHole:MountingHole_3.2mm_M3", "M2.5": "MountingHole:MountingHole_2.7mm_M2.5", "M2": "MountingHole:MountingHole_2.2mm_M2"}[size], {}
    b.islands.append(Island(name, [str(n) for n in nets], boxes, float(gap), why))
