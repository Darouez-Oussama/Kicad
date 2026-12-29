"""Routing by negotiated congestion (PathFinder): every net takes its best path, overlaps get dearer each round, and nets
give way until nobody overlaps. Works on a 0.1 mm grid with exact pad shapes, in minutes instead of hours.

What it knows that a general autorouter does not:
  widths come from the current and impedance of each net, and neck down only beside pads
  ground and rail pads drop into their plane with as many vias as the current needs
  differential pairs travel as one wide track and are split afterwards, so they stay coupled
  fast signals prefer the layer over the ground plane"""
import math
import time
from dataclasses import dataclass, field

import numpy as np
from numba import njit

from . import calc
from .place import pad_xy, turn

G = 0.1            # grid, mm
SLACK = 0.02       # grid moves cut corners by up to this much


@dataclass
class Track:
    net: str
    layer: str
    x0: float
    y0: float
    x1: float
    y1: float
    w: float


@dataclass
class Via:
    net: str
    x: float
    y: float
    d: float
    drill: float
    why: str = ""


@dataclass
class Wire:
    """One net's own routing state."""
    net: str
    k: int                      # class of its normal width
    kn: int                     # class of its necked width
    kv: int
    pads: list                  # connections to make, as lists of (layer, y, x) start cells, one per pad
    layers: tuple
    order: float = 0.0
    paths: list = field(default_factory=list)     # arrays (n, 4): layer, y, x, class
    vias: list = field(default_factory=list)
    open: int = 0


# --- numba kernels ------------------------------------------------------------------------------

@njit(cache=True)
def _stamp_pad(blk, hs, layer, cx, cy, w, h, rr, ang, clr, net, ny, nx):
    """Mark cells too close to a pad. Its own net may still pass."""
    c, s = math.cos(ang), math.sin(ang)
    for k in range(len(hs)):
        need = hs[k] + clr
        R = math.hypot(w, h) / 2 + need
        for y in range(max(0, int((cy - R) / G)), min(ny, int((cy + R) / G) + 2)):
            for x in range(max(0, int((cx - R) / G)), min(nx, int((cx + R) / G) + 2)):
                dx, dy = x * G - cx, y * G - cy
                u, v = abs(dx * c - dy * s) - (w / 2 - rr), abs(dx * s + dy * c) - (h / 2 - rr)
                d = math.hypot(max(u, 0.0), max(v, 0.0)) + min(max(u, v), 0.0) - rr
                if d < need:
                    old = blk[k, layer, y, x]
                    if old == 0:
                        blk[k, layer, y, x] = net
                    elif old != net:
                        blk[k, layer, y, x] = -1


@njit(cache=True)
def _stamp_seg(occ, hs, layer, x0, y0, x1, y1, r, sign, ny, nx):
    """Add or remove one track (centre line, r = half width + clearance) from the congestion maps."""
    dx, dy = x1 - x0, y1 - y0
    L2 = dx * dx + dy * dy
    for k in range(len(hs)):
        need = r + hs[k]
        n2 = need * need
        for y in range(max(0, int((min(y0, y1) - need) / G)), min(ny, int((max(y0, y1) + need) / G) + 2)):
            py = y * G
            for x in range(max(0, int((min(x0, x1) - need) / G)), min(nx, int((max(x0, x1) + need) / G) + 2)):
                px = x * G
                t = 0.0 if L2 == 0 else min(1.0, max(0.0, ((px - x0) * dx + (py - y0) * dy) / L2))
                ex, ey = px - x0 - t * dx, py - y0 - t * dy
                if ex * ex + ey * ey < n2:
                    occ[k, layer, y, x] += sign


@njit(cache=True)
def _push(heap, keys, n, node, key):
    i = n
    while i > 0:
        p = (i - 1) >> 1
        if keys[p] <= key:
            break
        heap[i], keys[i] = heap[p], keys[p]
        i = p
    heap[i], keys[i] = node, key
    return n + 1


@njit(cache=True)
def _pop(heap, keys, n):
    top = heap[0]
    n -= 1
    node, key = heap[n], keys[n]
    i = 0
    while True:
        c = 2 * i + 1
        if c >= n:
            break
        if c + 1 < n and keys[c + 1] < keys[c]:
            c += 1
        if keys[c] >= key:
            break
        heap[i], keys[i] = heap[c], keys[c]
        i = c
    heap[i], keys[i] = node, key
    return top, n


DX = np.array([1, 1, 0, -1, -1, -1, 0, 1])
DY = np.array([0, 1, 1, 1, 0, -1, -1, -1])


@njit(cache=True)
def _search(blk, occ, hist, net, k, kn, kv, zone, lcost, dcost, pres, hard, src, tgt, plane, novia, cost, came, stamp, run, heap, keys, via_cost, bend):
    """A* from the source cells to the nearest target cell, or, when plane is given, to any spot where a via reaches the plane.

    came packs the previous move. Returns the end node (-1: no path)."""
    K, L, ny, nx = blk.shape
    n = 0
    L * ny * nx
    x0 = y0 = 1 << 30
    x1 = y1 = -1
    for i in range(len(tgt)):
        y0, y1, x0, x1 = min(y0, tgt[i, 1]), max(y1, tgt[i, 1]), min(x0, tgt[i, 2]), max(x1, tgt[i, 2])
    tap = len(plane) > 1
    for i in range(len(tgt)):
        node = (tgt[i, 0] * ny + tgt[i, 1]) * nx + tgt[i, 2]
        stamp[node] = -run                                   # marks a target until it is visited
    lmin = lcost.min()
    for i in range(len(src)):
        node = (src[i, 0] * ny + src[i, 1]) * nx + src[i, 2]
        if stamp[node] == -run:
            came[node] = -1
            return node
        cost[node], came[node], stamp[node] = 0.0, -1, run
        n = _push(heap, keys, n, node, 0.0)
    closed = 0
    while n:
        node, n = _pop(heap, keys, n)
        l, rest = node // (ny * nx), node % (ny * nx)
        y, x = rest // nx, rest % nx
        g = cost[node]
        if came[node] >= 64:
            continue                                         # already expanded
        code = came[node]
        came[node] = code + 64 if code >= 0 else 127
        prev = code & 15 if code >= 0 else 15
        # goal tests
        if tap:
            if plane[y, x] and not novia[y, x]:
                ok = True
                o = 0
                for q in range(L):
                    b = blk[kv, q, y, x]
                    if b != 0 and b != net:
                        ok = False
                    o += occ[kv, q, y, x]
                if ok and o == 0:
                    return node
        for d in range(8):
            if prev < 8:
                turnby = abs(d - prev)
                turnby = min(turnby, 8 - turnby)
                if turnby > 2:
                    continue
            else:
                turnby = 0
            yy, xx = y + DY[d], x + DX[d]
            if yy < 0 or xx < 0 or yy >= ny or xx >= nx:
                continue
            b, o, extra = blk[k, l, yy, xx], occ[k, l, yy, xx], 0.0
            if (b != 0 and b != net) or (hard and o > 0):
                if kn == k or not zone[yy, xx]:
                    continue
                b, o = blk[kn, l, yy, xx], occ[kn, l, yy, xx]
                if (b != 0 and b != net) or (hard and o > 0):
                    continue
                extra = 0.6
            step = 1.4142 if d & 1 else 1.0
            c = step * (lcost[l] * dcost[l, d & 3] + extra + hist[l, yy, xx] + (pres * min(o, 4) if o > 0 else 0.0)) + bend * turnby * turnby
            m = (l * ny + yy) * nx + xx
            new = g + c
            seen = stamp[m]
            if seen == -run:
                cost[m], came[m], stamp[m] = new, d, run     # reached a target
                return m
            if seen == run and new >= cost[m] - 1e-6:
                continue
            if seen == run and came[m] >= 64:
                continue
            cost[m], came[m], stamp[m] = new, d, run
            if tap:
                h = 0.0
            else:
                ax = x0 - xx if xx < x0 else (xx - x1 if xx > x1 else 0)
                ay = y0 - yy if yy < y0 else (yy - y1 if yy > y1 else 0)
                h = (max(ax, ay) + 0.4142 * min(ax, ay)) * lmin
            if n < len(heap) - 2:
                n = _push(heap, keys, n, m, new + h)
        if L > 1 and prev != 9 and not novia[y, x]:
            ok, o = True, 0
            for q in range(L):
                b = blk[kv, q, y, x]
                if b != 0 and b != net:
                    ok = False
                o += occ[kv, q, y, x]
            if ok and not (hard and o > 0):
                for q in range(L):
                    if q == l or lcost[q] > 50:
                        continue
                    b = blk[k, q, y, x]
                    m = (q * ny + y) * nx + x
                    new = g + via_cost + hist[q, y, x] + (pres * min(o, 4) if o > 0 else 0.0)
                    if stamp[m] == -run:
                        cost[m], came[m], stamp[m] = new, 9, run
                        return m
                    if stamp[m] == run and (new >= cost[m] - 1e-6 or came[m] >= 64):
                        continue
                    cost[m], came[m], stamp[m] = new, 9, run
                    ax = x0 - x if x < x0 else (x - x1 if x > x1 else 0)
                    ay = y0 - y if y < y0 else (y - y1 if y > y1 else 0)
                    h = 0.0 if tap else (max(ax, ay) + 0.4142 * min(ax, ay)) * lmin
                    if n < len(heap) - 2:
                        n = _push(heap, keys, n, m, new + h)
        closed += 1
    return -1


@njit(cache=True)
def _trace(blk, occ, net, k, kn, zone, came, node, stamp, run, hard, out):
    """Walk back from the end node. Rows: layer, y, x, class used. A layer change appears as two rows at one place."""
    K, L, ny, nx = blk.shape
    m = 0
    while True:
        l, rest = node // (ny * nx), node % (ny * nx)
        y, x = rest // nx, rest % nx
        b = blk[k, l, y, x]
        kk = k if (b == 0 or b == net) and not (hard and occ[k, l, y, x] > 0) else kn
        out[m, 0], out[m, 1], out[m, 2], out[m, 3] = l, y, x, kk
        m += 1
        code = came[node]
        code = code - 64 if code >= 64 else code
        if came[node] == 127 or code < 0 or m >= len(out):
            return m
        if code == 9:
            node = node - l * ny * nx + (1 - l) * ny * nx if L == 2 else node
        else:
            node = (l * ny + y - DY[code]) * nx + x - DX[code]


@njit(cache=True)
def _seg_gap(ax, ay, bx, by, cx, cy, dx, dy):
    """Distance between two segments."""
    def pt(px, py, x0, y0, x1, y1):
        vx, vy = x1 - x0, y1 - y0
        n = vx * vx + vy * vy
        t = 0.0 if n == 0 else min(1.0, max(0.0, ((px - x0) * vx + (py - y0) * vy) / n))
        return math.hypot(px - x0 - t * vx, py - y0 - t * vy)
    d1 = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
    d2 = (bx - ax) * (dy - ay) - (by - ay) * (dx - ax)
    d3 = (dx - cx) * (ay - cy) - (dy - cy) * (ax - cx)
    d4 = (dx - cx) * (by - cy) - (dy - cy) * (bx - cx)
    if d1 * d2 < 0 and d3 * d4 < 0:
        return 0.0
    return min(pt(ax, ay, cx, cy, dx, dy), pt(bx, by, cx, cy, dx, dy), pt(cx, cy, ax, ay, bx, by), pt(dx, dy, ax, ay, bx, by))


@njit(cache=True)
def _conflicts(occ, path, kv, hist, bump):
    """Cells of a path that sit on someone else's copper. Raises their history."""
    c = 0
    for i in range(len(path)):
        l, y, x, k = path[i]
        if occ[k, l, y, x] > 0:
            c += 1
            hist[l, y, x] += bump
        if i and path[i - 1, 0] != l:
            for q in range(occ.shape[1]):
                if occ[kv, q, y, x] > 0:
                    c += 1
                    hist[q, y, x] += bump
    return c


# --- the router --------------------------------------------------------------------------------------

def cooling_pad(p, q):
    """The pad under the middle of a chip. Any other pad would lose its solder down a via."""
    return p.ref[0] == "U" and abs(q.x) < 0.4 and abs(q.y) < 0.4 and min(q.w, q.h) >= 1.4 and len(p.fp.pads) > 4


def piercing(p, q, lim):
    """Where the vias stand in an exposed pad, board coordinates. Empty for an ordinary pad."""
    small = min(q.w, q.h) < 2.0
    if q.kind != "smd" or small and not cooling_pad(p, q):
        return []
    pitch = 0.8 if small else 1.1
    nx, ny = (min(4, max(1, int((s - 0.7) / pitch + 1e-6) + 1)) for s in (q.w, q.h))
    out = []
    for i in range(nx):
        for j in range(ny):
            x, y = turn(q.x + (i - (nx - 1) / 2) * pitch, q.y + (j - (ny - 1) / 2) * pitch, p.rot)
            out.append((x + p.x, y + p.y))
    return out


class Router:
    def __init__(self, board, classes, planes, clearance=None, seed=1):
        """planes: {net: boolean raster of where its plane is, or True for everywhere}."""
        self.b, self.classes = board, classes
        W, H = board.size
        self.ny, self.nx = int(round(H / G)) + 1, int(round(W / G)) + 1
        self.L = 2
        self.names = {"F.Cu": 0, "B.Cu": 1}
        self.clr = (clearance or max(0.15, board.stack.limits["clearance"])) + SLACK
        self.pairs = self._find_pairs()
        # distinct half widths
        hs = {round(c.width / 2, 4) for c in classes.values()} | {round(c.neck / 2, 4) for c in classes.values()}
        vs = {round(c.via / 2, 4) for c in classes.values()}
        fat = {round(classes[board.nets[p].cls].width + classes[board.nets[p].cls].gap / 2, 4) for p, _ in self.pairs}
        self.hs = np.array(sorted(hs | vs | fat))
        self.of = {round(float(h), 4): i for i, h in enumerate(self.hs)}
        K = len(self.hs)
        self.blk = np.zeros((K, 2, self.ny, self.nx), np.int16)
        self.occ = np.zeros_like(self.blk)
        self.hist = np.zeros((2, self.ny, self.nx), np.float32)
        self.novia = np.zeros((self.ny, self.nx), np.bool_)
        size = 2 * self.ny * self.nx
        self.cost, self.came, self.stamp = np.zeros(size, np.float32), np.zeros(size, np.int16), np.zeros(size, np.int32)
        self.heap, self.keys = np.zeros(size, np.int64), np.zeros(size, np.float32)
        self.run = 0
        self.code = {n: i + 1 for i, n in enumerate(board.nets)}
        self.fixed_vias, self.extra = [], []
        self.planes = {n: np.ones((self.ny, self.nx), np.bool_) if r is True else r for n, r in planes.items()}
        self.necks, self.taboo = {}, None
        self.areas = {}                                      # as KiCad will pour them, if somebody knows
        self.none = np.zeros((1, 1), np.bool_)
        self.buf = np.zeros((size // 4, 4), np.int32)
        self.shore, self.walls = {}, {}
        if board.islands:
            from . import islands
            home = islands.where(board)
            self.shore = islands.depth(board, self.ny, self.nx, G)
            self.side = {self.code[n]: i for n, i in home.items()} | {-(i + 2): home.get(p, 0) for i, (p, _) in enumerate(self.pairs)}
        self._obstacles()

    # --- static obstacles ------------------------------------------------------------------
    def _obstacles(self):
        b, lim = self.b, self.b.stack.limits
        for p in b.parts.values():
            for q in p.fp.pads:
                x, y = turn(q.x, q.y, p.rot)
                x, y = x + p.x, y + p.y
                net = self.code.get(p.pins.get(q.number, ""), -1)
                r = min(q.w, q.h) / 2 if q.shape in ("circle", "oval") else q.rr * min(q.w, q.h) if q.shape == "roundrect" else 0.0
                ang = math.radians(q.angle + p.rot)
                through = q.kind in ("thru_hole", "np_thru_hole")
                sides = [0, 1] if through or "*.Cu" in q.layers else [0] if "F.Cu" in q.layers else [1] if "B.Cu" in q.layers else []
                w, h, clr = q.w, q.h, max(self.clr, p.fp.clearance + SLACK if p.fp.clearance else 0)
                if q.kind == "np_thru_hole":
                    net, clr = -1, lim["hole_copper"] + SLACK
                    sides = [0, 1]
                for l in sides:
                    _stamp_pad(self.blk, self.hs, l, x, y, w, h, r, ang, clr, net, self.ny, self.nx)
                if q.kind == "smd" and {"F.Cu", "B.Cu"} & set(q.layers) and min(q.w, q.h) < 2.0:
                        self._disc_rect(x, y, w, h, ang, lim["drill"] / 2 + 0.05)
                if through:                            # vias keep their distance from every other hole, also on their own net
                    self._disc_rect(x, y, w, h, ang, max(0.0, max(q.drill, q.drill_h) / 2 + lim["drill"] / 2 + lim["hole_hole"] + 0.05 - min(w, h) / 2))
            if p.metal:                                # solder mask is no insulation: only ground may pass under a shell, on this side
                x0, y0, x1, y1 = p.metal
                x, y = turn((x0 + x1) / 2, (y0 + y1) / 2, p.rot)
                _stamp_pad(self.blk, self.hs, 0, x + p.x, y + p.y, x1 - x0, y1 - y0, 0.0, math.radians(p.rot), 0.05, self.code.get("GND", -1), self.ny, self.nx)
            for poly, sides, bans in p.fp.keepouts:
                pts = [(p.x + turn(*c, p.rot)[0], p.y + turn(*c, p.rot)[1]) for c in poly]
                if len(sides) == 2 and "tracks" in bans:
                    self._polygon(pts, 0.1)
                else:                                  # often drawn close round the pads, which then have to be reached through its notches: exact, not by cells
                    self._forbid(pts, sides if "tracks" in bans else (), "vias" in bans)
        for poly in b.keepouts:
            self._polygon(poly, 0.0)
        yy, xx = np.mgrid[0:self.ny, 0:self.nx] * G
        rc = b.corner
        dx, dy = np.maximum(np.maximum(rc - xx, xx - (b.size[0] - rc)), 0), np.maximum(np.maximum(rc - yy, yy - (b.size[1] - rc)), 0)
        round_ = np.hypot(dx, dy)                      # distance from the corner arc's centre
        for k, h in enumerate(self.hs):               # board edge
            self.blk[k][:, round_ > rc - lim["edge"] - h] = -1
            m = int(math.ceil((lim["edge"] + h) / G))
            for side in (np.s_[:, :m, :], np.s_[:, -m:, :], np.s_[:, :, :m], np.s_[:, :, -m:]):
                self.blk[k][side] = -1

    def _disc_rect(self, x, y, w, h, ang, grow):
        c, s = abs(math.cos(ang)), abs(math.sin(ang))
        hw, hh = (w * c + h * s) / 2 + grow, (w * s + h * c) / 2 + grow
        y0, y1, x0, x1 = (max(0, int(math.ceil((y - hh) / G))), int((y + hh) / G) + 1, max(0, int(math.ceil((x - hw) / G))), int((x + hw) / G) + 1)
        self.novia[y0:y1, x0:x1] = True

    def _polygon(self, pts, grow):
        from PIL import Image, ImageDraw
        im = Image.new("1", (self.nx, self.ny))
        ImageDraw.Draw(im).polygon([(x / G, y / G) for x, y in pts], fill=1, outline=1)
        m = np.array(im)
        for k, h in enumerate(self.hs):
            r = int(math.ceil((h + grow) / G))
            z = m.copy()
            for _ in range(r):
                z[1:] |= z[:-1].copy(); z[:-1] |= z[1:].copy(); z[:, 1:] |= z[:, :-1].copy(); z[:, :-1] |= z[:, 1:].copy()
            self.blk[k][:, z] = -1

    def _forbid(self, pts, sides, vias):
        """No track edge, or no via edge, inside this polygon."""
        far = max([*self.hs, self.b.stack.limits["via"] / 2]) + G
        x0, x1, y0, y1 = min(q[0] for q in pts) - far, max(q[0] for q in pts) + far, min(q[1] for q in pts) - far, max(q[1] for q in pts) + far
        win = np.s_[max(0, int(y0 / G)):min(self.ny, int(y1 / G) + 2), max(0, int(x0 / G)):min(self.nx, int(x1 / G) + 2)]
        yy, xx = np.mgrid[win] * G
        d, inside = np.full(xx.shape, 1e9), np.zeros(xx.shape, bool)
        for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
            dx, dy = bx - ax, by - ay
            t = np.clip(((xx - ax) * dx + (yy - ay) * dy) / max(dx * dx + dy * dy, 1e-12), 0, 1)
            d = np.minimum(d, np.hypot(xx - ax - t * dx, yy - ay - t * dy))
            if dy:
                inside ^= ((ay > yy) != (by > yy)) & (xx < (yy - ay) * dx / dy + ax)
        d[inside] = 0
        for k, h in enumerate(self.hs):
            for side in sides:
                self.blk[k][side][win][d < h] = -1
        if vias:
            self.novia[win][d < self.b.stack.limits["via"] / 2] = True

    # --- cells -----------------------------------------------------------------------------------
    def cell(self, x, y):
        return min(self.ny - 1, max(0, int(round(y / G)))), min(self.nx - 1, max(0, int(round(x / G))))

    def pad_cells(self, p, num, inside=0.0):
        """Start cells: the middle of each pad with this number, or its whole inner area when it is large."""
        out = []
        for q in p.fp.pads:
            if q.number != num:
                continue
            x, y = turn(q.x, q.y, p.rot)
            x, y = x + p.x, y + p.y
            w, h = (q.w, q.h) if round((p.rot + q.angle) / 90) % 2 == 0 else (q.h, q.w)
            hw, hh = max(0.0, w / 2 - 0.3), max(0.0, h / 2 - 0.3)
            layers = [0, 1] if q.kind == "thru_hole" else [0] if "F.Cu" in q.layers else [1]
            y0, x0 = self.cell(x - hw, y - hh)
            y1, x1 = self.cell(x + hw, y + hh)
            for l in layers:
                for yy in range(y0, y1 + 1):
                    for xx in range(x0, x1 + 1):
                        out.append((l, yy, xx))
        return out

    # --- differential pairs -------------------------------------------------------------------------
    def _find_pairs(self):
        out = []
        for n in self.b.nets.values():
            if n.mate and n.name < n.mate and n.cls and self.classes[n.cls].gap:
                ends = self._pair_ends(n.name, n.mate)
                if ends:
                    out.append((n.name, n.mate))
        return out

    def _pair_ends(self, p, n):
        """The two part-to-part ends of the longest stretch both nets share."""
        b = self.b
        spots = {}
        for part, num in b.on(p):
            for x, y in pad_xy(part, num):
                spots.setdefault(part.ref, ([], []))[0].append((x, y))
        for part, num in b.on(n):
            for x, y in pad_xy(part, num):
                spots.setdefault(part.ref, ([], []))[1].append((x, y))
        both = {r: s for r, s in spots.items() if s[0] and s[1] and r[0] not in "RC"}
        if len(both) < 2:
            return None
        centre = {r: np.mean(s[0] + s[1], axis=0) for r, s in both.items()}
        pts = list(both)
        edges = [(math.dist(centre[pts[i]], centre[pts[j]]), pts[i], pts[j]) for i, j in _mst([centre[r] for r in pts])]
        d, a, z = max(edges)
        if d < 7:
            return None

        def best(ref, other):
            t = centre[other] - centre[ref]
            t = t / np.linalg.norm(t)
            return min(((math.dist(u, v) - 1.0 * float(np.dot((np.array(u) + v) / 2 - centre[ref], t)), u, v) for u in both[ref][0] for v in both[ref][1]))[1:]
        return (a, best(a, z)), (z, best(z, a))

    def _gather(self, ref, u, v, k, toward):
        """A free spot in front of two pads where the pair can start."""
        self.b.parts[ref]
        mid = (np.array(u) + v) / 2
        side = np.array(v) - u
        side = side / (np.linalg.norm(side) + 1e-9)
        best = None
        for ang in (0, 45, -45, 90, -90):
            for sgn in (1, -1):
                d = np.array([-side[1], side[0]]) * sgn
                a = math.radians(ang)
                d = np.array([d[0] * math.cos(a) - d[1] * math.sin(a), d[0] * math.sin(a) + d[1] * math.cos(a)])
                for L in np.arange(0.5, 5.0, 0.2):
                    q = mid + d * L
                    y, x = self.cell(*q)
                    if self.blk[k, 0, y, x] == 0:
                        score = L + 0.02 * math.dist(q, toward) + abs(ang) / 60
                        if best is None or score < best[0]:
                            best = (score, (0, y, x))
                        break
        return best[1] if best else None

    # --- one connection ----------------------------------------------------------------------------------
    def _dive(self, w):
        """What a change of layer costs this wire. One via carries about 1 A, so 4 A need six of them, and the room for six."""
        i = self.b.nets[w["net"]].amps / calc.via_amps(self.b.stack.limits["drill"], 20)
        return 14.0 * (math.ceil(1.3 * i) if i > 3.1 else 1)          # below that, _thicken() in build.py adds the vias that are missing

    def _path(self, code, k, kn, kv, zone, lcost, src, tgt, pres, hard, plane=None, via=14.0, bend=0.35):
        self.run += 1
        if self.run > 2_000_000_000:
            self.run = 1
            self.stamp[:] = 0
        dc = np.ones((2, 4))
        hist = self.hist if not hard else self.flat
        if self.shore:                                       # a wall in the middle of the gap: every net stays on its side
            i = self.side.get(code, 0)
            half = float(max(self.hs[k], self.hs[kv]))
            if (i, half) not in self.walls:
                self.walls[i, half] = np.where(self.shore[i] < half, 1e4, 0).astype(np.float32)
            hist = hist + self.walls[i, half]
        end = _search(self.blk, self.occ, hist, code, k, kn, kv, zone, lcost, dc, pres, hard, np.array(src, np.int64).reshape(-1, 3),
                      np.array(tgt, np.int64).reshape(-1, 3), self.none if plane is None else plane, self.novia, self.cost, self.came, self.stamp, self.run, self.heap, self.keys, via, bend)
        if end < 0:
            return None
        n = _trace(self.blk, self.occ, code, k, kn, zone, self.came, end, self.stamp, self.run, hard, self.buf)
        if self.shore and (self.shore[self.side.get(code, 0)][self.buf[:n, 1], self.buf[:n, 2]] < -0.05).any():
            return None
        return self.buf[:n][::-1].copy()

    # --- wires -------------------------------------------------------------------------------------------------
    def _pads(self, net):
        """Physical pads of a net: dicts with cells, position, size. Pads that sit on one another count once."""
        out = []
        for p, num in self.b.on(net):
            for q in p.fp.pads:
                if q.number != num or not any(l.endswith(".Cu") for l in q.layers):
                    continue
                x, y = turn(q.x, q.y, p.rot)
                x, y = x + p.x, y + p.y
                w, h = (q.w, q.h) if round((p.rot + q.angle) / 90) % 2 == 0 else (q.h, q.w)
                out.append(dict(part=p, num=num, x=x, y=y, w=w, h=h, round=q.shape in ("circle", "oval"), th=q.kind == "thru_hole", smd=q.kind != "thru_hole", drill=q.drill,
                                back="F.Cu" not in q.layers and "*.Cu" not in q.layers))
        out.sort(key=lambda d: -d["w"] * d["h"])
        kept = []
        for d in out:
            host = next((k for k in kept if abs(k["x"] - d["x"]) < k["w"] / 2 and abs(k["y"] - d["y"]) < k["h"] / 2 and (k["smd"] == d["smd"] or d["drill"] < 0.5)), None)
            if host:
                host.setdefault("also", []).append(d)
                continue
            kept.append(d)
        for d in kept:
            f = 0.7 if d["round"] else 1.0              # stay inside round pads
            hw, hh = max(0.0, d["w"] / 2 * f - 0.3), max(0.0, d["h"] / 2 * f - 0.3)
            y0, x0 = self.cell(d["x"] - hw, d["y"] - hh)
            y1, x1 = self.cell(d["x"] + hw, d["y"] + hh)
            d["cells"] = [(l, y, x) for l in ([0, 1] if d["th"] else [1] if d["back"] else [0]) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]
        return kept

    def _k(self, half):
        return self.of[round(half, 4)]

    def _wires(self):
        b = self.b
        self.flat = np.zeros_like(self.hist)
        wires, paired = [], {}
        for i, (p, n) in enumerate(self.pairs):
            c = self.classes[b.nets[p].cls]
            w = dict(kind="trunk", net=f"{p}/{n}", nets=(p, n), code=-(i + 2), k=self._k(c.width + c.gap / 2), kn=self._k(c.width + c.gap / 2), kv=self._k(c.via / 2),
                     cls=c, lcost=np.array([1.0, 99.0]), rank=0, ends=self._pair_ends(p, n), paths=[], segs=[], vias=[], open=0)
            wires.append(w)
            for side, net in ((1, p), (-1, n)):
                paired[net] = (w, side)
        for n in b.nets.values():
            pads = self._pads(n.name)
            if len(pads) < 2 and n.name not in self.planes or not pads:
                continue
            c = self.classes[n.cls]
            fast = n.edge_ns and n.edge_ns <= 5
            two = len(b.layers) == 2
            lc = np.array([1.0, 3.5 if fast else 1.5 if two else 1.1])
            if n.layers:
                lc = np.array([1.0 if "F.Cu" in n.layers else 99.0, 1.0 if "B.Cu" in n.layers else 99.0])
            if n.kind == "ground":
                lc = np.array([1.0, 3.0])
            w = dict(kind="plane" if n.name in self.planes else "net", net=n.name, code=self.code[n.name], k=self._k(c.width / 2), kn=self._k(c.neck / 2), kv=self._k(c.via / 2), cls=c,
                     lcost=lc, pads=pads, paths=[], segs=[], vias=[], open=0, rank=1 if n.name in self.planes else 2)
            xs, ys = [d["x"] for d in pads], [d["y"] for d in pads]
            w["size"] = max(xs) - min(xs) + max(ys) - min(ys)
            if n.name in paired:
                w["trunk"], w["side"] = paired[n.name]
                w["rank"], w["kind"] = 0.5, "leg"
                w["lcost"] = np.array([1.0, 1.8])             # the coupled run keeps its layer; the last millimetres may dive under a pin
                w["trunk"].setdefault("legs", []).append(w)
            if w["kind"] == "plane":
                self._plan_plane(w, n)
            z = np.zeros((self.ny, self.nx), np.bool_)      # where this net may neck down
            for d in pads:
                r = 2.2
                y0, x0 = self.cell(d["x"] - d["w"] / 2 - r, d["y"] - d["h"] / 2 - r)
                y1, x1 = self.cell(d["x"] + d["w"] / 2 + r, d["y"] + d["h"] / 2 + r)
                z[y0:y1 + 1, x0:x1 + 1] = True
            w["zone"] = z
            wires.append(w)
        wires.sort(key=lambda w: (w["rank"], w.get("size", 0)))
        self.wires = wires

    def _plan_plane(self, w, net):
        """Which pads share a via: a decoupling capacitor and the pin it serves do, everything else gets its own."""
        pads = [d for d in w["pads"] if not d["th"]]
        at = {}
        for i, d in enumerate(pads):
            at.setdefault((d["part"].ref, d["num"]), []).append(i)
            for e in d.get("also", []):
                at.setdefault((e["part"].ref, e["num"]), []).append(i)
        links = []
        if net.kind != "ground":
            from .place import _pin_of
            for p in self.b.parts.values():
                for q in p.near:
                    num, other = self.b.pin(p, q.pin), _pin_of(self.b, q)
                    if p.pins.get(num) == net.name and self.b.parts[q.ref].pins.get(other) == net.name:
                        for i in at.get((p.ref, num), []):
                            for j in at.get((q.ref, other), []):
                                if i != j and math.dist((pads[i]["x"], pads[i]["y"]), (pads[j]["x"], pads[j]["y"])) < 7:
                                    links.append((i, j))
        w["taps"], w["links"], w["smd"] = [], links, pads
        for i, d in enumerate(pads):
            p = d["part"]
            amps = p.draws.get(net.name, 0.0) if net.kind != "ground" else 0.0
            if net.source and p.ref == net.source[0]:
                amps = max(amps, net.amps)
            if net.kind == "power" and p.ref[0] in "QFLJ" and len(p.pins) <= 9:
                amps = max(amps, net.amps)
            same = max(1, len(at.get((p.ref, d["num"]), [1])) * sum(1 for m, x in p.pins.items() if x == net.name))
            if net.kind == "ground" and (p.watts > 0.2 or p.ref[0] in "DJ" and min(d["w"], d["h"]) > 1.4):
                amps = max(amps, 1.0)
            d["pierced"] = any(abs(x - d["x"]) < d["w"] / 2 and abs(y - d["y"]) < d["h"] / 2 for x, y in self._pierced_at.get(net.name, []))
            d["vias"] = min(6, calc.vias_for(max(amps, 0.05) / same * 1.3, w["cls"].drill, max(net.dT, 10)))

    # --- copper of a wire -----------------------------------------------------------------------------------------
    def _segments(self, path):
        """Merge grid steps into straight tracks: (layer, x0, y0, x1, y1, half width). Returns (tracks, vias)."""
        segs, vias = [], []
        i, n = 0, len(path)
        while i < n - 1:
            l, y, x, k = path[i]
            if path[i + 1, 0] != l:
                vias.append((x * G, y * G))
                i += 1
                continue
            dy, dx = path[i + 1, 1] - y, path[i + 1, 2] - x
            kk = min(int(path[i, 3]), int(path[i + 1, 3]))        # a step is as wide as its narrower end allows
            j = i + 1
            while j < n - 1 and path[j + 1, 0] == l and path[j + 1, 1] - path[j, 1] == dy and path[j + 1, 2] - path[j, 2] == dx \
                    and min(int(path[j, 3]), int(path[j + 1, 3])) == kk:
                j += 1
            segs.append((int(l), x * G, y * G, path[j, 2] * G, path[j, 1] * G, float(self.hs[kk])))
            i = j
        return segs, vias

    def _stamp(self, segs, vias, rv, sign, clr=None):
        clr = self.clr if clr is None else clr
        for l, x0, y0, x1, y1, hw in segs:
            _stamp_seg(self.occ, self.hs, l, x0, y0, x1, y1, hw + clr, sign, self.ny, self.nx)
        for x, y in vias:
            for l in (0, 1):
                _stamp_seg(self.occ, self.hs, l, x, y, x, y, rv + clr, sign, self.ny, self.nx)

    def _copper(self, w):
        return w["segs"], w["vias"], float(self.hs[w["kv"]])

    def _side(self, trunk, side, out=0.0):
        """One half of a pair's trunk: the centre line moved sideways, and a little further out if asked."""
        pts, c = trunk.get("line", []), trunk["cls"]
        off = side * trunk.get("sense", 1) * ((c.width + c.gap) / 2 + out)
        if len(pts) < 2:
            return []
        P = np.array(pts, float)
        d = np.diff(P, axis=0)
        d /= np.linalg.norm(d, axis=1)[:, None]
        runs = [(P[i] + np.array([-d[i][1], d[i][0]]) * off, d[i]) for i in range(len(d))]       # each piece as a line: point, direction
        end = P[-1] + np.array([-d[-1][1], d[-1][0]]) * off
        while True:
            line = [runs[0][0]]
            for (p, u), (q, v) in zip(runs, runs[1:]):
                turn = u[0] * v[1] - u[1] * v[0]
                line.append(p + u * ((q[0] - p[0]) * v[1] - (q[1] - p[1]) * v[0]) / turn if abs(turn) > 1e-9 else q)
            line.append(end)
            back = [i for i, (_, u) in enumerate(runs) if np.dot(line[i + 1] - line[i], u) < 1e-6]
            if not back or len(runs) == 1:
                break
            i = min(back, key=lambda i: np.dot(line[i + 1] - line[i], runs[i][1]))               # a short piece on the inside of a bend turns back on itself
            if i == 0:
                runs[1] = (runs[1][0] + runs[1][1] * np.dot(runs[0][0] - runs[1][0], runs[1][1]), runs[1][1])
            elif i == len(runs) - 1:
                end = runs[-2][0] + runs[-2][1] * np.dot(end - runs[-2][0], runs[-2][1])
            del runs[i]
        return [(0, float(a[0]), float(a[1]), float(z[0]), float(z[1]), c.width / 2) for a, z in zip(line, line[1:])]

    # --- routing one wire -----------------------------------------------------------------------------------------------
    def _lift(self, w):
        """Take a wire's own copper (and what belongs to it) out of the maps."""
        self._stamp(*self._copper(w), -1)
        if w["kind"] == "trunk":
            for leg in w["legs"]:
                self._stamp(*self._copper(leg), -1)
        if w["kind"] == "leg":
            t = w["trunk"]
            mate = next(x for x in t["legs"] if x is not w)
            self._stamp(*self._copper(t), -1)
            self._stamp(*self._copper(mate), -1)
            tight = max(t["cls"].gap, self.b.stack.limits["clearance"]) + 0.006 if t["segs"] else self.clr
            self._stamp(self._side(t, mate["side"]), [], 0, 1, tight)
            self._stamp(*self._copper(mate), 1, tight)
            w["_mate"] = (self._side(t, mate["side"]), tight)

    def _drop(self, w):
        if w["kind"] == "leg":
            t = w["trunk"]
            mate = next(x for x in t["legs"] if x is not w)
            line, tight = w.pop("_mate")
            self._stamp(line, [], 0, -1, tight)
            self._stamp(*self._copper(mate), -1, tight)
            self._stamp(*self._copper(mate), 1)
            self._stamp(*self._copper(t), 1)
        if w["kind"] == "trunk":
            for leg in w["legs"]:
                self._stamp(*self._copper(leg), 1)
        self._stamp(*self._copper(w), 1)

    def _take(self, w, path):
        w["paths"].append(path)
        s, v = self._segments(path)
        w["segs"] += s
        w["vias"] += v
        for x, y in v:
            self._no_more_vias(w, x, y)

    def _no_more_vias(self, w, x, y):
        """Holes of one net must keep their distance too, or the drill wanders."""
        m = int((self.b.stack.limits["drill"] + self.b.stack.limits["hole_hole"]) / G) + 1
        yy, xx = self.cell(x, y)
        box = np.s_[max(0, yy - m):yy + m + 1, max(0, xx - m):xx + m + 1]
        w.setdefault("_nv", []).append((box, self.novia[box].copy()))
        self.novia[box] = True

    def _route(self, w, pres, hard):
        own = self.necks.get(w["net"])                       # its own vias do not cut an area
        if own is not None:
            self.novia[own] = self.taboo[own]
        self._route_inner(w, pres, hard)
        for box, old in reversed(w.pop("_nv", [])):
            self.novia[box] = old
        if own is not None:
            self.novia[own] = True

    def narrow(self, areas, half=1.1):
        """Take the areas as they will be poured. Where one is narrower than two vias of others side by side, only its own may stand."""
        from scipy.ndimage import distance_transform_edt, maximum_filter
        self.areas, self.taboo = areas, self.novia.copy()
        for net, a in areas.items():
            if a.any():
                inside = distance_transform_edt(a) * G                       # distance to the rim; the ridge of a corridor holds its half width
                r = int(half / G)
                wide = maximum_filter(np.where(inside >= half, 1, 0).astype(np.uint8), size=2 * r + 1) > 0
                self.necks[net] = a & ~wide
        for neck in self.necks.values():
            self.novia |= neck

    def _route_inner(self, w, pres, hard):
        w["paths"], w["segs"], w["vias"], w["open"], w["ashore"] = [], [], [], 0, []
        if w["kind"] == "trunk":
            return self._route_trunk(w, pres, hard)
        if w["kind"] == "plane":
            return self._route_plane(w, pres, hard)
        pads = list(w["pads"])
        tree = []
        if w["kind"] == "leg" and w["trunk"]["segs"]:
            for l, x0, y0, x1, y1, _ in self._side(w["trunk"], w["side"], out=0.07):
                n = max(1, int(math.dist((x0, y0), (x1, y1)) / G))
                for t in np.linspace(0, 1, n + 1):
                    tree.append((0, *self.cell(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)))
            legal = [c for c in tree if self.blk[w["kn"], c[0], c[1], c[2]] in (0, w["code"])]
            tree = legal or tree
        if not tree:
            first = pads.pop(0)
            tree = list(first["cells"])
        while pads:
            T = np.array(tree)[:: max(1, len(tree) // 60)]
            best = min(pads, key=lambda d: np.min(np.hypot(T[:, 1] * G - d["y"], T[:, 2] * G - d["x"])))
            pads.remove(best)
            path = self._path(w["code"], w["k"], w["kn"], w["kv"], w["zone"], w["lcost"], tree, best["cells"], pres, hard, via=self._dive(w))
            if path is None:
                w["open"] += 1
                w.setdefault("lost", []).append(f"{best['part'].ref}.{best['num']}")
                tree += best["cells"]
                continue
            self._take(w, path)
            tree += [tuple(c[:3]) for c in path] + best["cells"]
        if w["kind"] == "leg" and w["trunk"]["segs"]:
            self._weld(w)

    def _weld(self, w):
        """Join leg tracks (on the grid) to their trunk (off the grid) with a stub."""
        side = self._side(w["trunk"], w["side"])
        w["joints"] = []
        for path in w["paths"]:
            x, y = path[0, 2] * G, path[0, 1] * G
            best = None
            for i, (l, x0, y0, x1, y1, hw) in enumerate(side):
                d = np.array([x1 - x0, y1 - y0])
                t = min(1, max(0, float(np.dot([x - x0, y - y0], d) / (d @ d + 1e-12))))
                q = (x0 + t * d[0], y0 + t * d[1])
                e = math.dist(q, (x, y))
                if best is None or e < best[0]:
                    best = (e, q, hw, i + t)
            if best and best[0] < 0.25:
                w["joints"].append(best[3])
            if best and 1e-4 < best[0] < 0.25:
                w["segs"].append((0, x, y, best[1][0], best[1][1], float(self.hs[min(path[0, 3], w["kn"])])))

    def _route_trunk(self, w, pres, hard):
        (a, (_, pa, na)), (z, (_, pz, nz)) = [(r, (0, *e)) for r, e in w["ends"]]
        k = w["k"]
        s, t = self._gather(a, pa, na, k, pz), self._gather(z, pz, nz, k, pa)
        w["line"] = []
        if not s or not t:
            return
        path = self._path(w["code"], k, k, w["kv"], np.zeros((self.ny, self.nx), np.bool_), w["lcost"], [s], [t], pres, hard, bend=1.2)
        if path is None:
            return
        self._take(w, path)
        w["line"] = [(q[1], q[2]) for q in w["segs"]] + [w["segs"][-1][3:5]] if w["segs"] else []
        if len(w["line"]) > 1:
            d = np.array(w["line"][1]) - w["line"][0]
            n = np.array([-d[1], d[0]])
            w["sense"] = 1 if np.dot(n, np.array(pa) - na) > 0 else -1
            d = np.array(w["line"][-1]) - w["line"][-2]
            w["twisted"] = (np.dot([-d[1], d[0]], np.array(pz) - nz) > 0) != (w["sense"] > 0)

    def _route_plane(self, w, pres, hard):
        pads = w["smd"]
        plane = self.planes[w["net"]]
        group = list(range(len(pads)))

        def find(i):
            while group[i] != i:
                i = group[i]
            return i
        cells = {i: list(d["cells"]) for i, d in enumerate(pads)}
        for i, j in w["links"]:
            a, c = find(i), find(j)
            if a == c:
                continue
            path = self._path(w["code"], w["k"], w["kn"], w["kv"], w["zone"], w["lcost"] * [1, 9], cells[a], pads[j]["cells"], pres, hard, via=self._dive(w))
            if path is not None and len(path) < 90:
                self._take(w, path)
                group[c] = a
                cells[a] += [tuple(q[:3]) for q in path] + cells[c]
        need, start = {}, {}
        for i, d in enumerate(pads):
            r = find(i)
            need[r] = max(need.get(r, 0), d["vias"])
            if "C" == d["part"].ref[0] or r not in start:
                start[r] = d["cells"] if d["part"].ref[0] == "C" else cells[r]
        for r in need:
            if pads[r].get("pierced"):
                continue
            hit = 0
            for _ in range(need[r]):
                src = start[r] if hit == 0 else cells[r]
                path = self._path(w["code"], w["k"], w["kn"], w["kv"], w["zone"], w["lcost"], src, [], pres, hard, plane=plane, via=60.0)
                if path is None:
                    break
                x, y = path[-1, 2] * G, path[-1, 1] * G
                if len(path) > 1:
                    s, v = self._segments(path)
                    w["segs"] += s
                    w["vias"] += v
                w["paths"].append(path)
                w["vias"].append((x, y))
                w["ashore"].append((x, y))                   # the other vias are layer changes of a track
                cells[r] += [tuple(q[:3]) for q in path]
                self._no_more_vias(w, x, y)
                hit += 1
            if not hit:
                w["open"] += 1
                w.setdefault("lost", []).append(f"{pads[r]['part'].ref}.{pads[r]['num']}")

    # --- all of them ------------------------------------------------------------------------------------------------------
    def run_all(self, rounds=40, log=print, budget=240, extra=60):
        self._pierce()
        self._wires()
        t0 = time.time()
        pres = 0.6
        todo = self.wires
        history = []
        for it in range(rounds):
            for w in todo:
                self._lift(w)
                self._route(w, pres, False)
                self._drop(w)
            bad = []
            for w in self.wires:
                self._lift(w)
                c = sum(_conflicts(self.occ, p, w["kv"], self.hist, 0.4 + 0.1 * it) for p in w["paths"])
                self._drop(w)
                if c:
                    bad.append(w)
            history.append(len(bad))
            log(f"  round {it + 1}: {len(bad)} nets still overlap, {sum(w['open'] for w in self.wires)} open, {time.time() - t0:.0f} s")
            if not bad or time.time() - t0 > budget:
                break
            pres = min(pres * 1.6, 400)
            if it > 24 and min(history[-8:]) >= min(history[:-8]):      # going round in circles
                break
            todo = bad if it % 6 != 5 else self.wires
            names = {id(w) for w in todo}                  # a trunk takes its legs along
            todo = [w for w in self.wires if id(w) in names or (w["kind"] == "leg" and id(w["trunk"]) in names)]
        # last pass: hard obstacles only, shortest path, and anything that cannot be legal stays open
        for w in self.wires:
            self._lift(w)
            keep = {k: w.get(k) for k in ("paths", "segs", "vias", "open", "ashore", "line", "sense", "twisted", "joints")}
            clean = not any(_conflicts(self.occ, p, w["kv"], self.flat, 0) for p in w["paths"])
            w.pop("lost", None)
            if w["kind"] != "trunk" or not clean:
                self._route(w, 0.0, True)
                if clean and w["open"] > (keep["open"] or 0):
                    w.update(keep)
            self._drop(w)
        self.history = history
        self._last_mile(log, time.time(), extra)
        self._mainland(log, extra)
        left = sum(w["open"] for w in self.wires)
        names = sorted({w["net"] for w in self.wires if w["open"]})
        log(f"routing: {len(self.wires)} nets, {left} connections open{' (' + ', '.join(names[:8]) + ')' if names else ''}, {time.time() - t0:.0f} s, overlaps per round {history}")
        return left

    def _filled(self, net, more=()):
        """The area of a supply on its inner layer as it will be filled: its share, less a ring round everything that passes through. Returns (pieces, numbered from 1; 0 is no copper)."""
        from PIL import Image, ImageDraw
        from scipy import ndimage
        lim, keep = self.b.stack.limits, 0.2                 # the clearance that pcb.zone() asks for, and as thin as it may get
        img = Image.new("L", (self.nx, self.ny), 0)
        d = ImageDraw.Draw(img)

        def ring(x, y, r):
            r = (r + keep) / G
            d.ellipse([x / G - r, y / G - r, x / G + r, y / G + r], fill=1)
        for w in self.wires:
            if w["net"] != net:
                for x, y in w["vias"]:
                    ring(x, y, w["cls"].via / 2)
        for n, x, y in [*self.pierced, *(("GND", x, y) for x, y, _ in more)]:
            if n != net:
                ring(x, y, lim["via"] / 2)
        for p in self.b.parts.values():
            for q in p.fp.pads:
                if q.kind != "smd" and p.pins.get(q.number) != net:
                    x, y = turn(q.x, q.y, p.rot)
                    ring(p.x + x, p.y + y, max(q.w, q.h) / 2)
        free = self.areas.get(net, self.planes[net]) & (np.array(img) == 0)
        thick = ndimage.binary_opening(free, structure=np.ones((3, 3), bool), iterations=max(1, int(round(0.1 / G))))
        return ndimage.label(thick)[0]

    def _mainland(self, log, extra, laps=5):
        """Vias of other nets can cut a supply area in pieces, although each of its own vias stands inside it. What is not on the main piece gets another way to it."""
        whole = {n: m for n, m in self.planes.items() if n not in self.b.grounds}
        for lap in range(laps + 1):
            lost = []
            for w in (w for w in self.wires if w["kind"] == "plane" and w["net"] in whole and w.get("ashore")):
                self.planes[w["net"]] = whole[w["net"]]
                part = self._filled(w["net"])
                spots = [part[self.cell(x, y)] for x, y in w["ashore"]]
                on = [k for k in spots if k]
                main = max(set(on), key=on.count) if on else 0
                if any(k != main for k in spots) or not main:
                    lost.append((w, whole[w["net"]] & (part == main) if main else whole[w["net"]], sum(k != main for k in spots)))
            if not lost:
                return
            if lap == laps:
                for w, _, n in lost:                         # honest: KiCad would find it too
                    w["open"] += n
                    w.setdefault("lost", []).append(f"{n} vias beside the main area of {w['net']}")
                return
            log("  supply areas: " + ", ".join(f"{n} vias of {w['net']} beside its main piece" for w, _, n in lost))
            for w, land, _ in lost:
                self.planes[w["net"]] = land
                self._redo(w)
            if any(w["open"] for w in self.wires):
                self._last_mile(log, time.time(), extra)

    def _harmless(self, spots):
        """Ground vias that leave every supply area in one piece."""
        rails = [w for w in self.wires if w["kind"] == "plane" and w["net"] not in self.b.grounds and w.get("ashore")]

        def whole(vias):
            for w in rails:
                part = self._filled(w["net"], vias)
                if len({part[self.cell(x, y)] for x, y in w["ashore"]} | {-1}) != 2:
                    return False
            return True
        if not rails or not whole([]) or whole(spots):       # nothing to lose, already lost, or no harm
            return spots
        keep, todo = [], [spots]
        while todo:                                          # halves, until the ones that cut are alone
            some = todo.pop()
            if whole(keep + some):
                keep += some
            elif len(some) > 1:
                todo += [some[len(some) // 2:], some[:len(some) // 2]]
        return keep

    STATE = ("paths", "segs", "vias", "open", "ashore", "line", "sense", "twisted", "joints", "lost")

    def _save(self, wires):
        return [(w, {k: w.get(k) for k in self.STATE}) for w in wires]

    def _restore(self, saved):
        for w, st in saved:
            for k, v in st.items():
                if v is None:
                    w.pop(k, None)
                else:
                    w[k] = v

    def _redo(self, w, pres=0.0, hard=True):
        self._lift(w)
        w.pop("lost", None)
        self._route(w, pres, hard)
        self._drop(w)

    def _score(self):
        """(open connections, millimetres of track): what the last stages try to lower. Fast signals and vias weigh more."""
        cost = 0.0
        for w in self.wires:
            n = self.b.nets.get(w["net"])
            heavy = 3.0 if w["kind"] in ("leg", "trunk") or n is not None and n.edge_ns and n.edge_ns <= 5 else 1.0
            cost += heavy * sum(math.hypot(q[3] - q[1], q[4] - q[2]) for q in w["segs"]) + 1.5 * heavy * len(w["vias"])
        return sum(w["open"] for w in self.wires), cost

    def _push(self, w, pres, rng):
        """Draw a net straight through its neighbours, move exactly those neighbours, and keep the result only if the board got better."""
        before = self._score()
        saved, occ = self._save(self.wires), self.occ.copy()
        self._redo(w, pres=pres, hard=False)
        victims = [q for q in self.wires if q is not w and (q["segs"] or q["vias"]) and self._touches(w, q)]
        if w["kind"] == "leg":
            victims = [q for q in victims if q is not w["trunk"] and q not in w["trunk"]["legs"]]
        for q in victims:                                  # out of the way
            self._lift(q)
            q["paths"], q["segs"], q["vias"] = [], [], []
            self._drop(q)
        self._redo(w)
        rng.shuffle(victims)
        victims.sort(key=lambda q: q["rank"])
        for q in victims:
            self._redo(q)
            if q["kind"] == "trunk":
                for leg in q["legs"]:
                    self._redo(leg)
        for q in self.wires:                               # a second chance for whoever lost
            if q["open"]:
                self._redo(q)
        after = self._score()
        if after[0] < before[0] or after[0] == before[0] and after[1] < before[1] - 0.5:
            return len(victims)
        self._restore(saved)
        self.occ[:] = occ
        return None

    def _last_mile(self, log, t0, budget, tries=60):
        """First whatever is still open, then whatever goes a long way round."""
        import random
        rng = random.Random(1)
        stuck = 0
        while self._score()[0] and stuck < tries and time.time() - t0 < budget:
            w = rng.choice([q for q in self.wires if q["open"]])
            moved = self._push(w, rng.choice([2.0, 6.0, 20.0, 60.0]), rng)
            stuck = stuck + 1 if moved is None else 0
            if moved is not None:
                log(f"  last mile: {self._score()[0]} open after moving {moved} neighbours of {w['net']}")
        if self._score()[0]:
            return
        gain = self._score()[1]
        done = 0
        for pres in (1.0, 6.0):
            for w in sorted((q for q in self.wires if q["kind"] in ("net", "leg")), key=lambda q: -self._detour(q)):
                if self._detour(w) < 5 or time.time() - t0 > budget + 20 or done > 40:
                    break
                done += 1
                self._push(w, pres, rng)
        if done:
            log(f"  detours: {done} tried, {gain - self._score()[1]:.0f} mm saved")

    def _detour(self, w):
        """How much longer a net is than a direct connection of its pads would be, mm. Fast nets count threefold."""
        pts = [(d["x"], d["y"]) for d in w["pads"]]
        if w["kind"] == "leg" and w["trunk"]["segs"]:      # the coupled run is common ground: only the ends are judged
            line = w["trunk"]["line"]
            direct = sum(min(math.dist(p, q) for q in line) for p in pts)
        else:
            direct = sum(math.dist(pts[i], pts[j]) for i, j in _mst(pts))
        length = sum(math.hypot(q[3] - q[1], q[4] - q[2]) for q in w["segs"])
        n = self.b.nets.get(w["net"])
        return (length - 1.25 * direct) * (3 if n is not None and n.edge_ns and n.edge_ns <= 5 else 1)

    def _touches(self, w, q):
        """Does copper of q lie on the drawn path of w?"""
        ks, r = self.hs, self.clr
        for l, x0, y0, x1, y1, hw in w["segs"]:
            for m, a0, b0, a1, b1, h2 in q["segs"]:
                if l == m and _seg_gap(x0, y0, x1, y1, a0, b0, a1, b1) < hw + h2 + r - 1e-6:
                    return True
            for x, y in q["vias"]:
                if _seg_gap(x0, y0, x1, y1, x, y, x, y) < hw + float(ks[q["kv"]]) + r - 1e-6:
                    return True
        for x, y in w["vias"]:
            for m, a0, b0, a1, b1, h2 in q["segs"]:
                if _seg_gap(x, y, x, y, a0, b0, a1, b1) < h2 + float(ks[w["kv"]]) + r - 1e-6:
                    return True
            for a, c in q["vias"]:
                if math.dist((x, y), (a, c)) < float(ks[w["kv"]]) + float(ks[q["kv"]]) + r - 1e-6:
                    return True
        return False

    def _pierce(self):
        """Vias inside exposed pads, before anything else takes the space underneath."""
        lim = self.b.stack.limits
        self.pierced = []
        for p in self.b.parts.values():
            for num, net in p.pins.items():
                if net not in self.planes:
                    continue
                if any(q.number == num and q.kind == "thru_hole" for q in p.fp.pads):
                    continue                           # the footprint brings its own thermal holes
                for q in p.fp.pads:
                    if q.number != num:
                        continue
                    for x, y in piercing(p, q, lim):
                        cy, cx = self.cell(x, y)
                        near = any(math.dist((x, y), (a, c)) < lim["drill"] + lim["hole_hole"] + 0.05 for _, a, c in self.pierced)
                        if self.planes[net][cy, cx] and not near:
                            self.pierced.append((net, x, y))
                            m = int((lim["drill"] + lim["hole_hole"]) / G) + 1
                            self.novia[max(0, cy - m):cy + m + 1, max(0, cx - m):cx + m + 1] = True
                            for l in (0, 1):
                                _stamp_pad(self.blk, self.hs, l, x, y, lim["via"], lim["via"], lim["via"] / 2, 0.0, self.clr, self.code[net], self.ny, self.nx)
        spots = {}
        for net, x, y in self.pierced:
            spots.setdefault(net, []).append((x, y))
        self._pierced_at = spots

    def stitch(self, net="GND", pitch=5.0, beside=()):
        """Ground vias on a loose grid, and one beside every fast signal's layer change."""
        kv, code, out = self._k(self.classes[self.b.nets[net].cls].via / 2), self.code[net], []

        def free(y, x):
            if not (0 <= y < self.ny and 0 <= x < self.nx) or self.novia[y, x] or net in self.planes and not self.planes[net][y, x]:
                return False
            return all(self.blk[kv, l, y, x] in (0, code) and self.occ[kv, l, y, x] == 0 for l in (0, 1))

        def put(y, x, why):
            out.append((x * G, y * G, why))
            self._stamp([], [(x * G, y * G)], float(self.hs[kv]), 1)
        for x, y in beside:
            cy, cx = self.cell(x, y)
            best = min(((math.hypot(dy, dx), cy + dy, cx + dx) for dy in range(-15, 16) for dx in range(-15, 16) if free(cy + dy, cx + dx)), default=None)
            if best:
                put(best[1], best[2], "return path beside a signal via")
        step = int(pitch / G)
        for y in range(int(1.0 / G), self.ny, step):
            for x in range(int(1.0 / G), self.nx, step):
                best = min(((math.hypot(dy, dx), y + dy, x + dx) for dy in range(-12, 13, 3) for dx in range(-12, 13, 3) if free(y + dy, x + dx)), default=None)
                if best:
                    put(best[1], best[2], "stitching")
        return self._harmless(out)

    def result(self):
        """(tracks, vias) as real copper."""
        tracks, vias = [], []
        side = ("F.Cu", "B.Cu")
        for w in self.wires:
            c = w["cls"]
            if w["kind"] == "trunk":
                for leg in w["legs"]:
                    line, j = self._side(w, leg["side"]), leg.get("joints") or [0, 1e9]
                    a, z = min(j), max(j)                       # copper beyond the last joint would be a stub
                    for i, (l, x0, y0, x1, y1, hw) in enumerate(line):
                        u, v = max(0.0, a - i), min(1.0, z - i)
                        if v - u > 1e-6:
                            tracks.append(Track(leg["net"], side[l], x0 + u * (x1 - x0), y0 + u * (y1 - y0), x0 + v * (x1 - x0), y0 + v * (y1 - y0), 2 * hw))
                continue
            tracks += [Track(w["net"], side[l], x0, y0, x1, y1, 2 * hw) for l, x0, y0, x1, y1, hw in w["segs"] if (x0, y0) != (x1, y1)]
            vias += [Via(w["net"], x, y, c.via, c.drill) for x, y in dict.fromkeys(w["vias"])]
        lim = self.b.stack.limits
        vias += [Via(n, x, y, lim["via"], lim["drill"], "in pad") for n, x, y in self.pierced]
        return tracks, vias


def _mst(points):
    left, out = set(range(1, len(points))), []
    dist = {i: (math.dist(points[0], points[i]), 0) for i in left}
    while left:
        i = min(left, key=lambda k: dist[k][0])
        out.append((dist[i][1], i))
        left.remove(i)
        for k in left:
            d = math.dist(points[i], points[k])
            if d < dist[k][0]:
                dist[k] = (d, i)
    return out
