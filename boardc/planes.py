"""Sharing one inner layer between the supplies.

Every rail first gets a corridor that joins all its connections, as wide as its current asks for. The space that is left
goes to whichever rail is nearest. The result is a set of areas that touch but never overlap, which KiCad then pours."""
import heapq
import math

import numpy as np

from . import calc
from .place import pad_xy

G = 0.5


def choose(board):
    """Rails worth an area, most deserving first: the one with most connections, then heavy currents. The rest are tracks."""
    if len(board.layers) == 2:
        return []
    size = {n.name: len(board.on(n.name)) for n in board.nets.values()}
    out = [n for n in board.nets.values() if n.kind == "power" and n.amps and size[n.name] >= 5]
    out.sort(key=lambda n: -size[n.name])
    # every further area is one more edge that a bottom-side signal could cross, so only real currents earn one
    local = [n.name for n in board.nets.values() if n.area]
    return local + [n.name for n in out[:1] + sorted([n for n in out[1:] if n.amps >= 1.0 and span(board, n.name) > 25], key=lambda n: -n.amps) if n.name not in local]


def span(board, net):
    """How far apart a net's pads are. A supply that stays within a few parts is better off as one wide track on top, without vias."""
    pts = [pad_xy(p, n)[0] for p, n in board.on(net)]
    return max(math.dist(a, b) for a in pts for b in pts)


def share(board, rails, layer="In2.Cu"):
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


def partition(board, rails, layer="In2.Cu"):
    """({rail: boolean raster} on a 0.5 mm grid, corridor width of each, rails that ended up in pieces)."""
    W, H = board.size
    ny, nx = int(H / G) + 1, int(W / G) + 1
    owner = np.zeros((ny, nx), np.int16)
    edge = int(math.ceil(0.5 / G))
    blocked = np.zeros((ny, nx), bool)
    blocked[:edge] = blocked[-edge:] = blocked[:, :edge] = blocked[:, -edge:] = True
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
                    if o not in (0, i):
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


def area(ring):
    return abs(sum(u[0] * v[1] - v[0] * u[1] for u, v in zip(ring, ring[1:] + ring[:1]))) / 2


def outlines(mask):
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
            out.append([((x - 1.5) * G, (y - 1.5) * G) for x, y in pts])
    return out
