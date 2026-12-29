"""Sharing one inner layer between the supplies.

Every rail first gets a corridor that joins all its connections, as wide as its current asks for. The space that is left
goes to whichever rail is nearest. The result is a set of areas that touch but never overlap, which KiCad then pours."""
import heapq
import math

import numpy as np

from . import calc
from .place import pad_xy, turn
from .route import piercing

G = 0.5


def choose(board):
    """Rails worth an area, most deserving first: the one with most connections, then heavy currents. The rest are tracks."""
    if len(board.layers) == 2:
        return []
    size = {n.name: len(board.on(n.name)) for n in board.nets.values()}
    apart = {}
    if board.islands:
        from . import islands
        apart = islands.where(board)                         # what lives on an island has too few pins there for an area of its own
    out = [n for n in board.nets.values() if n.kind == "power" and n.amps and size[n.name] >= 5 and n.name not in apart]
    out.sort(key=lambda n: -size[n.name])
    # every further area is one more edge that a bottom-side signal could cross, so only real currents earn one
    local = [n.name for n in board.nets.values() if n.area]
    return local + [n.name for n in out[:1] + sorted([n for n in out[1:] if n.amps >= 1.0 and span(board, n.name) > 25], key=lambda n: -n.amps) if n.name not in local]


def span(board, net):
    """How far apart a net's pads are. A supply that stays within a few parts is better off as one wide track on top, without vias."""
    pts = [pad_xy(p, n)[0] for p, n in board.on(net)]
    return max(math.dist(a, b) for a in pts for b in pts)


def share(board, rails, layer=None):
    """partition(), dropping the least deserving rail until every remaining one is in a single piece. Areas on one layer
    cannot cross, so a rail that would be cut in two is better off as a track."""
    rails, dropped = list(rails), []
    while rails:
        masks, width, cut = partition(board, rails, layer)
        if not cut:
            return masks, width, dropped
        dropped.append(cut[-1])
        rails.remove(cut[-1])
    return {}, {}, dropped


def partition(board, rails, layer=None):
    """({rail: boolean raster} on a 0.5 mm grid, corridor width of each, rails that ended up in pieces)."""
    layer = layer or board.stack.power
    W, H = board.size
    ny, nx = int(H / G) + 1, int(W / G) + 1
    owner = np.zeros((ny, nx), np.int16)
    edge = int(math.ceil(0.5 / G))
    blocked = np.zeros((ny, nx), bool)
    blocked[:edge] = blocked[-edge:] = blocked[:, :edge] = blocked[:, -edge:] = True
    sea = None
    if board.islands:
        from . import islands
        sea = islands.depth(board, ny, nx, G)[0] < 0.2
        blocked |= sea
    holes = np.zeros((ny, nx), bool)                         # vias in cooling pads and drilled pads: a corridor goes round them
    for p in board.parts.values():
        for q in p.fp.pads:
            if q.kind != "smd":
                x, y = turn(q.x, q.y, p.rot)
                at, r = [(p.x + x, p.y + y)], max(q.w, q.h) / 2 + 0.2
            else:
                at, r = piercing(p, q, board.stack.limits) if p.pins.get(q.number) == "GND" else [], board.stack.limits["via"] / 2 + 0.2
            for x, y in at:
                a, b, m = y / G, x / G, r / G + 0.5
                for v in range(max(0, int(a - m)), min(ny, int(a + m) + 2)):
                    for u in range(max(0, int(b - m)), min(nx, int(b + m) + 2)):
                        holes[v, u] |= math.dist((v, u), (a, b)) <= m
    t = board.stack.copper[board.layers.index(layer)].um / 1000
    width, spots, cut = {}, {}, []
    for r in rails:
        spots[r] = sorted({(int(round(y / G)), int(round(x / G))) for p, n in board.on(r) for x, y in pad_xy(p, n)[:1]})
    for i, r in reversed(list(enumerate(rails, 1))):  # every rail's own landing spots are its own
        for y, x in spots[r]:
            owner[max(0, y - 1):y + 2, max(0, x - 1):x + 2] = i
    for i, r in enumerate(rails, 1):
        net = board.nets[r]
        want = max(1.0, calc.track_width(max(net.amps, 0.05), max(net.dT, 20), t, inner=True))
        half = max(1, int(round(min(want, 12) / 2 / G)))
        tree, left = {spots[r][0]}, set(spots[r][1:])
        others = (owner != 0) & (owner != i)                 # a corridor needs a cell of room on both sides: vias and clearances eat thinner ones
        near = others.copy()
        near[1:] |= others[:-1]; near[:-1] |= others[1:]
        side = near.copy()
        near[:, 1:] |= side[:, :-1]; near[:, :-1] |= side[:, 1:]
        while left:
            dist, prev, heap = {}, {}, []
            for c in tree:
                dist[c] = 0
                heapq.heappush(heap, (0, c))
            goal = None
            while heap:
                d, c = heapq.heappop(heap)
                if d > dist[c]:
                    continue
                if c in left:
                    goal = c
                    break
                for dy, dx, s in ((0, 1, 1), (1, 0, 1), (0, -1, 1), (-1, 0, 1), (1, 1, 1.42), (1, -1, 1.42), (-1, 1, 1.42), (-1, -1, 1.42)):
                    y, x = c[0] + dy, c[1] + dx
                    if not (0 <= y < ny and 0 <= x < nx) or blocked[y, x]:
                        continue
                    o = owner[y, x]
                    if o not in (0, i) or o == 0 and (near[y, x] or holes[y, x]):
                        continue
                    n = d + s * (1.0 if o == 0 else 0.6)
                    if n < dist.get((y, x), 1e9):
                        dist[y, x], prev[y, x] = n, c
                        heapq.heappush(heap, (n, (y, x)))
            if goal is None:                          # walled in by the rails before it
                cut.append(r)
                break
            c = goal
            while c not in tree:
                tree.add(c)
                c = prev[c]
            left -= tree
        for y, x in tree:
            box = np.s_[max(0, y - half):y + half + 1, max(0, x - half):x + half + 1]
            owner[box] = np.where(owner[box] == 0, i, owner[box])
        width[r] = (2 * half + 1) * G
    # flood what is left from the corridors, so that no copper is wasted
    front = [(y, x) for y, x in zip(*np.nonzero(owner))]
    while front:
        nxt = []
        for y, x in front:
            for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0)):
                a, b = y + dy, x + dx
                if 0 <= a < ny and 0 <= b < nx and owner[a, b] == 0:
                    owner[a, b] = owner[y, x]
                    nxt.append((a, b))
        front = nxt
    if sea is not None:
        owner[sea] = 0
    owner = _tidy(owner, spots, rails)
    return {r: owner == i for i, r in enumerate(rails, 1)}, width, cut


def _tidy(owner, spots, rails):
    """Islands without a connection join their neighbour."""
    from collections import Counter, deque
    ny, nx = owner.shape
    seen = np.zeros_like(owner, bool)
    for y0 in range(ny):
        for x0 in range(nx):
            if seen[y0, x0]:
                continue
            who, cells, rim, q = owner[y0, x0], [], Counter(), deque([(y0, x0)])
            seen[y0, x0] = True
            while q:
                y, x = q.popleft()
                cells.append((y, x))
                for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0)):
                    a, b = y + dy, x + dx
                    if 0 <= a < ny and 0 <= b < nx:
                        if owner[a, b] == who:
                            if not seen[a, b]:
                                seen[a, b] = True
                                q.append((a, b))
                        else:
                            rim[owner[a, b]] += 1
            if rim and who and not set(cells) & set(spots[rails[who - 1]]):
                new = rim.most_common(1)[0][0]
                for c in cells:
                    owner[c] = new
    return owner


def upsample(mask, ny, nx, g):
    """The raster at the router's resolution, shrunk a little so that vias land well inside."""
    m = mask.copy()
    m[1:] &= mask[:-1]; m[:-1] &= mask[1:]; m[:, 1:] &= mask[:, :-1]; m[:, :-1] &= mask[:, 1:]
    y = np.minimum((np.arange(ny) * g / G + 0.5).astype(int), mask.shape[0] - 1)
    x = np.minimum((np.arange(nx) * g / G + 0.5).astype(int), mask.shape[1] - 1)
    return m[np.ix_(y, x)]


def poured(masks, ny, nx, g):
    """{rail: raster at the router's resolution} of the areas as KiCad will pour them: the drawn outlines, and 0.2 mm less where a smaller area takes precedence."""
    from PIL import Image, ImageDraw
    from scipy.ndimage import distance_transform_edt
    drawn = []
    for rail, mask in masks.items():
        for ring in outlines(mask):
            im = Image.new("1", (nx, ny))
            ImageDraw.Draw(im).polygon([(x / g, y / g) for x, y in ring], fill=1)
            drawn.append((area(ring), rail, np.array(im, bool)))
    out, taken = {r: np.zeros((ny, nx), bool) for r in masks}, np.zeros((ny, nx), bool)
    for _, rail, im in sorted(drawn, key=lambda q: q[0]):        # an area inside another is smaller, and wins
        out[rail] |= im & (distance_transform_edt(~taken) * g > 0.2 if taken.any() else True)
        taken |= im
    return out


def area(ring):
    return abs(sum(u[0] * v[1] - v[0] * u[1] for u, v in zip(ring, ring[1:] + ring[:1]))) / 2


def widened(b, net, tracks, grow, g=0.2):
    """[(layer, outline)]: an area along the wires of one net, `grow` mm wider than they are on each side and round their pads. KiCad cuts out whatever else is there."""
    W, H = b.size
    m = b.stack.limits["edge"] + 0.05
    ny, nx = int(round(H / g)), int(round(W / g))
    Y, X = np.mgrid[0:ny, 0:nx] * g + g / 2
    out = []
    for layer in b.stack.signal:
        mine = [t for t in tracks if t.net == net and t.layer == layer]
        if not mine:
            continue
        on = np.zeros((ny, nx), bool)
        for t in mine:
            dx, dy = t.x1 - t.x0, t.y1 - t.y0
            u = np.clip(((X - t.x0) * dx + (Y - t.y0) * dy) / max(dx * dx + dy * dy, 1e-9), 0, 1)
            on |= np.hypot(X - t.x0 - u * dx, Y - t.y0 - u * dy) <= t.w / 2 + grow
        for p, number in b.on(net):
            for (x, y), q in zip(pad_xy(p, number), [q for q in p.fp.pads if q.number == number]):
                if layer in q.layers or q.kind == "thru_hole":
                    w, h = (q.w, q.h) if round((p.rot + q.angle) / 90) % 2 == 0 else (q.h, q.w)
                    on |= (abs(X - x) <= w / 2 + grow / 2) & (abs(Y - y) <= h / 2 + grow / 2)
        on &= (X > m) & (X < W - m) & (Y > m) & (Y < H - m)
        out += [(layer, ring) for ring in outlines(on, g)]
    return out


def meet(P, Q):
    """Do two outlines touch or overlap?"""
    from .pen import _within
    side = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    for a, b in zip(P, [*P[1:], P[0]]):
        for c, d in zip(Q, [*Q[1:], Q[0]]):
            if max(a[0], b[0]) >= min(c[0], d[0]) and max(c[0], d[0]) >= min(a[0], b[0]) and max(a[1], b[1]) >= min(c[1], d[1]) and max(c[1], d[1]) >= min(a[1], b[1]):
                if side(a, b, c) * side(a, b, d) <= 0 and side(c, d, a) * side(c, d, b) <= 0:
                    return True
    return _within(Q, *P[0]) or _within(P, *Q[0])


def outlines(mask, g=G):
    """Boundary polygons of a raster area, as lists of (x, y) in mm. Holes are cut by neighbouring areas, so only outer rims."""
    ny, nx = mask.shape
    m = np.zeros((ny + 2, nx + 2), bool)
    m[1:-1, 1:-1] = mask
    edges = {}
    ys, xs = np.nonzero(m)
    for y, x in zip(ys, xs):                          # directed so that the area lies on the right
        if not m[y - 1, x]: edges.setdefault((x, y), []).append((x + 1, y))
        if not m[y, x + 1]: edges.setdefault((x + 1, y), []).append((x + 1, y + 1))
        if not m[y + 1, x]: edges.setdefault((x + 1, y + 1), []).append((x, y + 1))
        if not m[y, x - 1]: edges.setdefault((x, y + 1), []).append((x, y))
    out = []
    while edges:
        a = next(iter(edges))
        ring, p = [a], a
        while True:
            opts = edges[p]
            if len(opts) > 1 and len(ring) > 1:       # at a pinch take the turn that keeps the ring simple
                d = (p[0] - ring[-2][0], p[1] - ring[-2][1])
                opts.sort(key=lambda q: -(d[0] * (q[1] - p[1]) - d[1] * (q[0] - p[0])))
            q = opts.pop(0)
            if not opts:
                del edges[p]
            if q == a:
                break
            ring.append(q)
            p = q
        if sum(u[0] * v[1] - v[0] * u[1] for u, v in zip(ring, ring[1:] + ring[:1])) > 0:
            pts = [p for o, p, n in zip(ring[-1:] + ring[:-1], ring, ring[1:] + ring[:1]) if not ((o[0] == p[0] == n[0]) or (o[1] == p[1] == n[1]))]
            out.append([((x - 1.5) * g, (y - 1.5) * g) for x, y in pts])
    return out
