"""The finished board as physics sees it. Everything here is read back from the .kicad_pcb after KiCad has poured the zones, so it
judges the copper that will be etched and not what the router believes it drew.

  supply nets    a resistor network of every track, via and pour, solved for voltage drop and for the current in each piece
  fast nets      is there unbroken ground under the track, and a ground via beside each layer change?
  pairs          length and skew, measured along the copper from pad to pad
  heat           a two-dimensional solution of the board as a cooling fin"""
import functools
import heapq
import math
import re
from collections import defaultdict

import numpy as np
from PIL import Image, ImageDraw
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve

from . import calc
from .library import free_form
from .model import STILL_AIR
from .place import turn
from .sexp import kid, kids, parse, val


class Copper:
    """Tracks, vias, pads and filled areas of a .kicad_pcb, in board millimetres."""

    def __init__(self, path, origin=(50.0, 50.0)):
        t = parse(open(path, encoding="utf-8").read())
        ox, oy = origin
        self.layers = [l[1] for l in kid(t, "layers")[1:] if l[1].endswith(".Cu")]
        self.layers.sort(key=lambda n: 0 if n == "F.Cu" else 99 if n == "B.Cu" else int(n[2:-3]))
        thick = {l[1]: float(val(l, "thickness", 0)) for l in kids(kid(kid(t, "setup"), "stackup"), "layer")}
        order = [l[1] for l in kids(kid(kid(t, "setup"), "stackup"), "layer")]
        self.t = {l: thick[l] for l in self.layers}
        self.z = {}
        depth = 0.0
        for l in order:
            if l in self.layers:
                self.z[l] = depth
            if l in self.layers or l.startswith("dielectric"):
                depth += thick[l]
        self.tracks, self.vias, self.pads, self.fills = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)
        xy = lambda n: (float(n[1]) - ox, float(n[2]) - oy)
        for n in t:
            if not isinstance(n, list):
                continue
            net = kid(n, "net")
            net = net[-1] if net else ""
            if n[0] == "segment":
                self.tracks[net].append((val(n, "layer"), *xy(kid(n, "start")), *xy(kid(n, "end")), float(val(n, "width"))))
            elif n[0] == "via":
                self.vias[net].append((*xy(kid(n, "at")), float(val(n, "size")), float(val(n, "drill"))))
            elif n[0] == "zone" and not kid(n, "keepout"):
                for f in kids(n, "filled_polygon"):
                    self.fills[net].append((val(f, "layer"), [xy(p) for p in kids(kid(f, "pts"), "xy")]))
            elif n[0] == "footprint":
                ref = next(p[2] for p in kids(n, "property") if p[1] == "Reference")
                at = kid(n, "at")
                a = math.radians(float(at[3]) if len(at) > 3 else 0)
                fx, fy = xy(at)
                for p in kids(n, "pad"):
                    k = kid(p, "net")
                    if not k:
                        continue
                    pa = kid(p, "at")
                    px, py = float(pa[1]), float(pa[2])
                    x, y = fx + px * math.cos(a) + py * math.sin(a), fy - px * math.sin(a) + py * math.cos(a)
                    pr = math.radians(float(pa[3]) if len(pa) > 3 else 0)
                    w, h = float(kid(p, "size")[1]), float(kid(p, "size")[2])
                    if p[3] == "custom":
                        x, y, w, h = free_form(p, x, y, pr, w, h)
                    ls = kid(p, "layers")[1:]
                    on = self.layers if "*.Cu" in ls else [l for l in self.layers if l in ls]
                    if on:
                        self.pads[k[-1]].append(dict(ref=ref, num=p[1], x=x, y=y, w=w, h=h, a=pr, layers=on, drill=p[2] == "thru_hole"))
        xs = [float(p[i]) - ox for g in kids(t, "gr_line") if val(g, "layer") == "Edge.Cuts" for p in (kid(g, "start"), kid(g, "end")) for i in (1,)]
        ys = [float(p[2]) - oy for g in kids(t, "gr_line") if val(g, "layer") == "Edge.Cuts" for p in (kid(g, "start"), kid(g, "end"))]
        self.size = max(xs), max(ys)

    def raster(self, net, layer, g):
        """Filled areas of a net on one layer as a boolean image."""
        W, H = self.size
        im = Image.new("1", (int(W / g) + 1, int(H / g) + 1))
        d = ImageDraw.Draw(im)
        for l, pts in self.fills.get(net, []):
            if l == layer and len(pts) > 2:
                d.polygon([(x / g, y / g) for x, y in pts], fill=1)
        return np.array(im, bool)

    @staticmethod
    def inside(pad, x, y, grow=0.0):
        dx, dy = x - pad["x"], y - pad["y"]
        c, s = math.cos(pad["a"]), math.sin(pad["a"])
        return abs(dx * c - dy * s) <= pad["w"] / 2 + grow and abs(dx * s + dy * c) <= pad["h"] / 2 + grow


def solve_net(cu, net, source, loads, g=0.25, temp=40.0):
    """Voltage drop of one supply net.

    source: (ref, {pad numbers}) held at 0 V. loads: {(ref, pad number): amps}. Returns None when source or loads are missing."""
    rho = calc.RHO * (1 + calc.ALPHA * (temp - 20))
    pads, tracks, vias = cu.pads.get(net, []), cu.tracks.get(net, []), cu.vias.get(net, [])
    ids, R = {}, []                                     # resistors: a, b, siemens, tag

    def node(k):
        return ids.setdefault(k, len(ids))
    masks = {l: cu.raster(net, l, g) for l in cu.layers if any(q[0] == l for q in cu.fills.get(net, []))}
    grids = {}
    for l, m in masks.items():
        base = len(ids)
        idx = np.full(m.shape, -1)
        idx[m] = np.arange(m.sum())
        for i in range(int(m.sum())):
            ids[("z", l, i)] = base + i
        idx[m] += base
        grids[l] = idx
        s = cu.t[l] / rho                               # siemens per square
        for a, b in ((idx[:, :-1], idx[:, 1:]), (idx[:-1], idx[1:])):
            ok = (a >= 0) & (b >= 0)
            R.append((a[ok], b[ok], np.full(ok.sum(), s), None))
    big = 1e7                                           # siemens: the same piece of metal

    def tie(n, l, x, y, r):
        """Join a node to the pour around a point."""
        if l not in grids:
            return
        idx = grids[l]
        k = max(1, int(round(r / g)))
        cy, cx = int(round(y / g)), int(round(x / g))
        box = idx[max(0, cy - k):cy + k + 1, max(0, cx - k):cx + k + 1]
        hit = box[box >= 0]
        if len(hit):
            R.append((np.full(len(hit), n), hit, np.full(len(hit), big), None))
    # tracks, split wherever something else touches them
    ends = [(t[0], t[1], t[2]) for t in tracks] + [(t[0], t[3], t[4]) for t in tracks]
    touch = defaultdict(list)
    for l, x, y in ends:
        touch[l].append((x, y))
    segs = []
    points = defaultdict(list)                          # layer -> (x, y, node, reach)
    for ti, (l, x0, y0, x1, y1, w) in enumerate(tracks):
        L = math.hypot(x1 - x0, y1 - y0)
        if L < 1e-6:
            continue
        cuts = {0.0, 1.0}
        for x, y in touch[l] + [(v[0], v[1]) for v in vias]:
            t = ((x - x0) * (x1 - x0) + (y - y0) * (y1 - y0)) / L / L
            if 0 < t < 1 and math.hypot(x - x0 - t * (x1 - x0), y - y0 - t * (y1 - y0)) <= w / 2 + 0.02:
                cuts.add(round(t, 5))
        if l in grids:
            cuts |= {round(i / max(1, int(L / g)), 5) for i in range(int(L / g) + 1)}
        cuts = sorted(cuts)
        names = [node(("t", ti, c)) for c in cuts]
        for c, n in zip(cuts, names):
            x, y = x0 + c * (x1 - x0), y0 + c * (y1 - y0)
            points[l].append((x, y, n, w / 2))
            tie(n, l, x, y, 0.0)
        for a, b, m, n in zip(cuts, cuts[1:], names, names[1:]):
            segs.append((len(segs), l, x0 + a * (x1 - x0), y0 + a * (y1 - y0), x0 + b * (x1 - x0), y0 + b * (y1 - y0), w, m, n))
            R.append((np.array([m]), np.array([n]), np.array([w * cu.t[l] / (rho * max((b - a) * L, 1e-6))]), ("track", len(segs) - 1)))
    for l, P in points.items():                         # track ends that meet
        A = np.array([(p[0], p[1]) for p in P])
        for i, (x, y, n, r) in enumerate(P):
            d = np.hypot(A[:, 0] - x, A[:, 1] - y)
            for j in np.nonzero(d < 0.03 + 0.5 * r)[0]:
                if j > i:
                    R.append((np.array([n]), np.array([P[j][2]]), np.array([big]), None))
    barrels = []
    for vi, (x, y, d, hole) in enumerate(vias):
        prev = None
        for l in cu.layers:
            n = node(("v", vi, l))
            tie(n, l, x, y, d / 2)
            for px, py, m, r in points[l]:
                if math.hypot(px - x, py - y) <= d / 2 + 0.05:
                    R.append((np.array([n]), np.array([m]), np.array([big]), None))
            if prev:
                R.append((np.array([prev[0]]), np.array([n]), np.array([1 / (rho * (cu.z[l] - cu.z[prev[1]]) / calc.via_area(hole))]), ("via", vi)))
                barrels.append(vi)
            prev = (n, l)
    pad_nodes = defaultdict(list)
    for pi, p in enumerate(pads):
        n = node(("p", pi))
        pad_nodes[p["ref"], p["num"]].append(n)
        for l in p["layers"]:
            for px, py, m, r in points[l]:
                if cu.inside(p, px, py, 0.03):
                    R.append((np.array([n]), np.array([m]), np.array([big]), None))
            for vi, (x, y, d, hole) in enumerate(vias):
                if cu.inside(p, x, y, d / 2):
                    R.append((np.array([n]), np.array([ids["v", vi, l]]), np.array([big]), None))
            tie(n, l, p["x"], p["y"], min(p["w"], p["h"]) / 2 + 0.3)
    if not R:
        return None
    a, b, s = (np.concatenate([np.atleast_1d(r[i]) for r in R]) for i in range(3))
    N = len(ids)
    A = coo_matrix((np.r_[s, s, -s, -s], (np.r_[a, b, a, b], np.r_[a, b, b, a])), shape=(N, N)).tocsr()
    src = [n for (ref, num), ns in pad_nodes.items() for n in ns if ref == source[0] and num in source[1]]
    I = np.zeros(N)
    missing = []
    for key, amps in loads.items():
        ns = pad_nodes.get(key, [])
        if not ns:
            missing.append(key)
        for n in ns:
            I[n] -= amps / len(ns)
    if not src or missing:
        return dict(error=f"no copper for {source if not src else missing}")
    # keep only what is connected to the source
    from scipy.sparse.csgraph import connected_components
    _, lab = connected_components(A, directed=False)
    live = np.isin(lab, np.unique(lab[src]))
    if any(not live[n] for key in loads for n in pad_nodes[key]):
        return dict(error="a load is not connected to its source by copper")
    fixed = np.zeros(N, bool)
    fixed[src] = True
    f = live & ~fixed
    V = np.zeros(N)
    V[f] = spsolve(A[f][:, f].tocsc(), I[f])
    out = dict(drops={key: -float(np.mean(V[ns])) for key in loads for ns in [pad_nodes[key]]}, tracks=[], vias=[], V=V, grids=grids, segs=segs, g=g)
    via_i = defaultdict(float)
    for r in R:
        if r[3] is None:
            continue
        i = abs(float(r[2][0] * (V[r[0][0]] - V[r[1][0]])))
        kind, k = r[3]
        if kind == "track":
            out["tracks"].append((i, segs[k]))
        else:
            via_i[k] = max(via_i[k], i)
    out["vias"] = [(i, vias[k]) for k, i in via_i.items()]
    return out


def track_rise(amps, w, t, inner):
    """Temperature rise from the IPC-2221 chart, solved for dT."""
    mil2 = w * t / 0.0254 ** 2
    return (amps / ((0.024 if inner else 0.048) * mil2 ** 0.725)) ** (1 / 0.44) if amps > 0 else 0.0


def area_rise(cu, r):
    """The hottest neck of the areas of a solved net: (K, amps, width, layer, x, y). A neck carries what crosses it, and gets as warm as a track of its width."""
    from scipy.ndimage import distance_transform_edt, maximum_filter
    best, g = None, r["g"]
    for l, idx in r["grids"].items():
        on = np.pad(idx >= 0, 1)
        if not on.any():
            continue
        V = np.where(on, r["V"][np.maximum(np.pad(idx, 1), 0)], np.nan)
        s = cu.t[l] / (calc.RHO * (1 + calc.ALPHA * 20))
        flow = []
        for axis in (0, 1):
            d = np.nan_to_num(np.diff(V, axis=axis)) * s / g                  # A/mm across each edge between two cells
            z = np.zeros([1 if k == axis else n for k, n in enumerate(V.shape)])
            flow.append((np.concatenate([z, d], axis) + np.concatenate([d, z], axis)) / 2)
        J = np.hypot(*flow)
        far = distance_transform_edt(on)
        spine = on & (far >= maximum_filter(far, 3) - 1e-9)                   # the middle line, where the distance to both sides is the width
        width = (2 * far - 1) * g
        for y, x in zip(*np.nonzero(spine & (J * width > 0.05))):
            i, w = float(J[y, x] * width[y, x]), float(width[y, x])
            k = track_rise(i, w, cu.t[l], l not in ("F.Cu", "B.Cu"))
            if best is None or k > best[0]:
                best = (k, i, w, l, (x - 1) * g, (y - 1) * g)
    return best


def _carriers(board, net, source):
    """The parts that a heavy current can leave this net through: transistors, coils, fuses, terminals, shunts. Not a capacitor, a clamp or a test point."""
    for q in board.parts.values():
        pins = [m for m, x in q.pins.items() if x == net.name]
        shunt = q.ref[0] == "R" and re.match(r"0?\.\d+\b|\d+m\b", q.value)
        if pins and q.ref != source and (re.match(r"[JQLFK]\d", q.ref) or shunt):
            yield q, pins


def supplies(board, cu, names):
    """Solve every net that carries a stated current. Returns rows for the report."""
    rows = []
    for n in board.nets.values():
        if n.kind not in ("power", "switch") or not n.source:
            continue
        ref, pin = n.source
        p = board.parts[ref]
        nums = {q for q in board.pin_numbers(p, pin)}
        loads = {}
        for q in board.parts.values():
            amps = q.draws.get(n.name, 0)
            pins = [m for m, x in q.pins.items() if x == n.name]
            if amps and pins and q.ref != ref:
                for m in pins:
                    loads[q.ref, m] = amps / len(pins)
        guess = [loads] if loads else [{(q.ref, m): n.amps / len(pins) for m in pins} for q, pins in _carriers(board, n, ref)] if n.amps >= 0.5 else []
        if not guess:
            continue
        tried = [(solve_net(cu, names.get(n.name, n.name), (ref, nums), load), load) for load in guess]          # nobody says who draws it: then all of it goes to each one that can, and the worst counts
        r, loads = max(tried, key=lambda q: math.inf if not q[0] or "error" in q[0] else max(q[0]["drops"].values()))
        row = dict(net=n.name, amps=sum(loads.values()), budget=n.drop, dT=max(n.dT, 10), result=r)
        if not r or "error" in r:
            row["error"] = (r or {}).get("error", "no copper")
        else:
            worst = max(r["drops"].items(), key=lambda kv: kv[1])
            row.update(drop=worst[1], where=f"{worst[0][0]}.{worst[0][1]}")
            hot = max(((track_rise(i, s[6], cu.t[s[1]], s[1] not in ("F.Cu", "B.Cu")), i, s) for i, s in r["tracks"]), default=None, key=lambda q: q[0])
            row["track"] = hot
            row["via"] = max(r["vias"], default=None, key=lambda q: q[0])
            row["area"] = area_rise(cu, r) if r["grids"] else None
        rows.append(row)
    return rows


def _graph(cu, net):
    """Shortest copper distance between pads. Nodes are track ends, vias and pads."""
    nodes, adj = [], defaultdict(list)
    tr = cu.tracks.get(net, [])
    for i, (l, x0, y0, x1, y1, w) in enumerate(tr):
        cuts = [(0.0, x0, y0), (1.0, x1, y1)]
        L = math.hypot(x1 - x0, y1 - y0) or 1e-9
        for m, xa, ya, xb, yb, _ in tr:
            if m == l:
                for x, y in ((xa, ya), (xb, yb)):
                    t = ((x - x0) * (x1 - x0) + (y - y0) * (y1 - y0)) / L / L
                    if 0.0 < t < 1.0 and math.hypot(x - x0 - t * (x1 - x0), y - y0 - t * (y1 - y0)) < w / 2:
                        cuts.append((t, x, y))
        cuts.sort()
        prev = None
        for t, x, y in cuts:
            k = len(nodes)
            nodes.append((l, x, y, w / 2))
            if prev is not None:
                d = (t - prev[1]) * L
                adj[prev[0]].append((k, d)), adj[k].append((prev[0], d))
            prev = (k, t)
    for x, y, d, _ in cu.vias.get(net, []):
        ks = []
        for l in ("F.Cu", "B.Cu"):
            nodes.append((l, x, y, d / 2))
            ks.append(len(nodes) - 1)
        h = abs(cu.z["B.Cu"] - cu.z["F.Cu"])
        adj[ks[0]].append((ks[1], h)), adj[ks[1]].append((ks[0], h))
    P = {}
    for p in cu.pads.get(net, []):
        k = len(nodes)
        nodes.append(("*", p["x"], p["y"], 0))
        P.setdefault((p["ref"], p["num"]), k)
        for j, (l, x, y, r) in enumerate(nodes[:k]):
            if (l in p["layers"]) and cu.inside(p, x, y, 0.02):
                d = math.hypot(x - p["x"], y - p["y"]) * 0.5
                adj[k].append((j, d)), adj[j].append((k, d))
    n = len(nodes)
    for i in range(n):
        for j in range(i + 1, n):
            a, b = nodes[i], nodes[j]
            if a[0] == b[0] != "*" and math.hypot(a[1] - b[1], a[2] - b[2]) < 0.06:
                adj[i].append((j, 0)), adj[j].append((i, 0))
    return P, adj


def distance(cu, net, a, z):
    """Copper length between two pads. a and z may be lists: a USB-C socket has each contact twice, and the nearest one counts."""
    if isinstance(a, list) or isinstance(z, list):
        got = [distance(cu, net, i, j) for i in (a if isinstance(a, list) else [a]) for j in (z if isinstance(z, list) else [z])]
        return min((g for g in got if g is not None), default=None)
    P, adj = _graph(cu, net)
    if a not in P or z not in P:
        return None
    dist, heap = {P[a]: 0.0}, [(0.0, P[a])]
    while heap:
        d, k = heapq.heappop(heap)
        if k == P[z]:
            return d
        if d > dist[k]:
            continue
        for j, w in adj[k]:
            if d + w < dist.get(j, 1e18):
                dist[j] = d + w
                heapq.heappush(heap, (d + w, j))
    return None


def clamps(board, cu, names):
    """How far each surge clamp hangs beside the way from the connector to the chip. A fast edge goes past a clamp that has to be reached by a detour."""
    out = {}
    for d in board.parts.values():
        if d.symbol.split(":")[0] != "Power_Protection":
            continue
        for pad, net in d.pins.items():
            if board.nets[net].kind in ("ground", "power"):
                continue
            ends = {k: [(p.ref, m) for p in board.parts.values() if p.ref[0] == k and not p.ref.startswith("JP") and p is not d for m, x in p.pins.items() if x == net] for k in "JU"}
            if ends["J"] and ends["U"]:
                real = names.get(net, net)
                a, b, c = (distance(cu, real, u, v) for u, v in ((ends["J"], [(d.ref, pad)]), ([(d.ref, pad)], ends["U"]), (ends["J"], ends["U"])))
                if a and b and c:
                    stub = max(0.0, (a + b - c) / 2)
                    out[d.ref, net] = min(stub, out.get((d.ref, net), stub))              # an array with two pads per line counts once
    return [dict(ref=r, net=n, stub=s) for (r, n), s in out.items()]


def _apart(cu, a, b, near=0.8, step=0.2):
    """Millimetres of net a's tracks that have no track of net b beside them (centre to centre, same layer). There the two are single tracks, not a pair."""
    out = 0.0
    for l, x0, y0, x1, y1, w in cu.tracks.get(a, []):
        L = math.hypot(x1 - x0, y1 - y0)
        k = max(1, int(L / step))
        t = (np.arange(k) + 0.5) / k
        px, py = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
        best = np.full(k, 1e9)
        for m, u0, v0, u1, v1, _ in cu.tracks.get(b, []):
            if m != l:
                continue
            q = (u1 - u0) ** 2 + (v1 - v0) ** 2
            s = np.clip(((px - u0) * (u1 - u0) + (py - v0) * (v1 - v0)) / q, 0, 1) if q else 0.0
            best = np.minimum(best, np.hypot(px - u0 - s * (u1 - u0), py - v0 - s * (v1 - v0)))
        out += L / k * float((best > near).sum())
    return out


def signals(board, cu, names):
    """Return paths, layer changes, lengths and pair skew of everything with a fast edge."""
    g = 0.1
    two = len(cu.layers) == 2
    ref = {"F.Cu": cu.layers[1], "B.Cu": cu.layers[-2], **({} if two else {l: board.stack.beside(l) for l in board.stack.signal if l not in ("F.Cu", "B.Cu")})}
    supply = board.stack.power                              # the layer where a track may find a supply below it instead of ground
    grounds = [names.get(n, n) for n in board.grounds]
    gnd = {l: functools.reduce(np.logical_or, [cu.raster(n, l, g) for n in grounds]) for l in set(ref.values())}
    power = {} if two else {n: cu.raster(names.get(n, n), supply, g) for n in (m.name for m in board.nets.values() if m.kind == "power") if any(l == supply for l, _ in cu.fills.get(names.get(n, n), []))}
    holes = np.array([(v[0], v[1]) for v in (q for n in grounds for q in cu.vias.get(n, []))] or [(1e9, 1e9)])
    rows = []
    for n in board.nets.values():
        if not n.edge_ns or n.kind == "switch":
            continue
        net = names.get(n.name, n.name)
        if not cu.tracks.get(net):
            continue
        bare = worst = total = below = 0.0
        beneath, far = set(), 0.0
        for l, x0, y0, x1, y1, w in cu.tracks[net]:
            L = math.hypot(x1 - x0, y1 - y0)
            total += L
            below += L if l == "B.Cu" else 0.0
            k = max(1, int(L / g))
            run = 0.0
            for i in range(k + 1):
                x, y = x0 + (x1 - x0) * i / k, y0 + (y1 - y0) * i / k
                iy, ix = int(round(y / g)), int(round(x / g))
                m = gnd[ref[l]]
                ok = 0 <= iy < m.shape[0] and 0 <= ix < m.shape[1] and m[iy, ix]
                under = "GND" if ok else next((r for r, q in power.items() if ref[l] == supply and q[iy, ix]), None)
                if under is None:
                    run += L / k if k else 0
                    bare += L / (k + 1)
                    worst = max(worst, run)
                else:
                    run = 0.0
                    if l == "B.Cu":
                        beneath.add(under)
        for x, y, d, _ in cu.vias.get(net, []):
            far = max(far, float(np.min(np.hypot(holes[:, 0] - x, holes[:, 1] - y))))
        rows.append(dict(net=n.name, length=total, vias=len(cu.vias.get(net, [])), bare=bare, gap=worst, splits=max(0, len(beneath) - 1), over=sorted(beneath), below=below, via_gnd=far, edge=n.edge_ns, max_mm=n.max_mm,
                         critical=calc.critical_mm(n.edge_ns)))
    pairs = []
    for n in board.nets.values():
        if n.mate and n.name < n.mate:
            a, b = names.get(n.name, n.name), names.get(n.mate, n.mate)
            shared = [(p.ref, [(p.ref, m) for m, x in p.pins.items() if x == n.name], [(p.ref, m) for m, x in p.pins.items() if x == n.mate]) for p in board.parts.values()
                      if n.name in p.pins.values() and n.mate in p.pins.values() and p.ref[0] in "UJ"]
            for u, v in zip(shared, shared[1:]):
                d1, d2 = distance(cu, a, u[1], v[1]), distance(cu, b, u[2], v[2])
                if d1 and d2:
                    pairs.append(dict(apart=max(_apart(cu, a, b), _apart(cu, b, a)), critical=calc.critical_mm(n.edge_ns or 4), pair=f"{n.name} / {n.mate}", where=f"{u[0]} to {v[0]}", a=d1, b=d2, skew=abs(d1 - d2), ps=calc.delay_ns(abs(d1 - d2)) * 1000, z=n.zdiff, edge=n.edge_ns))
    return rows, pairs


COVER = {"outer": 0.7, "inner": 0.9}      # how much of a finished board of this tool is copper, for a board that is only placed


def _spread(cu, nx, ny, g):
    """W/K per square of the board: copper spreads the heat, FR-4 barely does."""
    W, H = cu.size
    kt = np.full((ny, nx), 0.3e-3 * 1.6 * 1000 / 1000)                         # FR-4, 0.3 W/mK x 1.6 mm
    f = 0.25
    for l in cu.layers:
        im = np.zeros((int(H / f) + 1, int(W / f) + 1), bool)
        for net in cu.fills:
            im |= cu.raster(net, l, f)
        pic = Image.fromarray(im)                       # pads and tracks conduct too
        d = ImageDraw.Draw(pic)
        for pads in cu.pads.values():
            for p in pads:
                if l in p["layers"]:
                    r = (p["w"], p["h"]) if abs(math.cos(p["a"])) > 0.7 else (p["h"], p["w"])
                    d.rectangle([(p["x"] - r[0] / 2) / f, (p["y"] - r[1] / 2) / f, (p["x"] + r[0] / 2) / f, (p["y"] + r[1] / 2) / f], fill=1)
        for tracks in cu.tracks.values():
            for tl, x0, y0, x1, y1, w in tracks:
                if tl == l:
                    d.line([(x0 / f, y0 / f), (x1 / f, y1 / f)], fill=1, width=max(1, int(w / f)))
        im = np.array(pic, bool)
        q = int(g / f)
        part = im[:ny * q, :nx * q].reshape(ny, q, nx, q).mean((1, 3))
        kt += 390e-3 * cu.t[l] * part
    return kt


def heat(board, cu=None, h=STILL_AIR, g=1.0, state=None):
    """Board temperature above ambient, K, as an image, in one state of the board. Both faces cool to still air. Without cu: an estimate from the placement alone."""
    nx, ny = int(board.size[0] / g), int(board.size[1] / g)
    if cu:
        kt = _spread(cu, nx, ny, g)
    else:
        kt = np.full((ny, nx), 0.48e-3 + 390e-3 * sum(t * COVER["outer" if l in ("F.Cu", "B.Cu") else "inner"] for l, t in ((c.name, c.um / 1000) for c in board.stack.copper)))
    P = np.zeros((ny, nx))
    watts = board.burning(state)
    for p in board.parts.values():
        w = watts[p.ref]
        if w:
            x0, y0, x1, y1 = footing(p)
            a, b, c, d = max(0, int(y0 / g)), min(ny, int(y1 / g) + 1), max(0, int(x0 / g)), min(nx, int(x1 / g) + 1)
            P[a:b, c:d] += w / max(1, (b - a) * (d - c))
    idx = np.arange(nx * ny).reshape(ny, nx)
    a = np.r_[idx[:, :-1].ravel(), idx[:-1].ravel()]
    b = np.r_[idx[:, 1:].ravel(), idx[1:].ravel()]
    s = np.r_[(2 * kt[:, :-1] * kt[:, 1:] / (kt[:, :-1] + kt[:, 1:])).ravel(), (2 * kt[:-1] * kt[1:] / (kt[:-1] + kt[1:])).ravel()]
    air = np.full(nx * ny, 2 * h * (g * 1e-3) ** 2)
    N = nx * ny
    A = coo_matrix((np.r_[s, s, -s, -s, air], (np.r_[a, b, a, b, idx.ravel()], np.r_[a, b, b, a, idx.ravel()])), shape=(N, N)).tocsc()
    T = spsolve(A, P.ravel()).reshape(ny, nx)
    return T, g


def vias_in(cu, p, q):
    """How many vias stand in pad q of part p."""
    cx, cy = turn(q.x, q.y, p.rot)
    w, h = (q.w, q.h) if p.rot % 180 == 0 else (q.h, q.w)
    return sum(abs(x - p.x - cx) < w / 2 and abs(y - p.y - cy) < h / 2 for vias in cu.vias.values() for x, y, *_ in vias)


def footing(p):
    """The area through which a part's heat enters the board: where its pads are, not its courtyard (a radio module's holds a bare antenna)."""
    pts = [turn(q.x + sx * q.w / 2, q.y + sy * q.h / 2, p.rot) for q in p.fp.pads if q.number for sx in (-1, 1) for sy in (-1, 1)]
    pts = pts or [(0.0, 0.0)]                                # a hole without copper
    return p.x + min(a for a, _ in pts), p.y + min(b for _, b in pts), p.x + max(a for a, _ in pts), p.y + max(b for _, b in pts)


def local_rise(T, g, p):
    x0, y0, x1, y1 = footing(p)
    box = T[max(0, int(y0 / g)):int(y1 / g) + 1, max(0, int(x0 / g)):int(x1 / g) + 1]
    return float(box.mean()) if box.size else 0.0
