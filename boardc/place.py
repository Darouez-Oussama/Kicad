"""Placement: positions, rotations and pin assignment, solved together.

Simulated annealing over one cost, in millimetres of equivalent track:

  length      minimum spanning tree of every net, weighted by what the net carries
  crossings   every pair of connections that cross costs a via or a detour
  facing      a signal that leaves a chip on the side away from its target must wrap around the chip
  near        "this capacitor belongs within 2 mm of that pin"
  corridor    nothing may stand between the two ends of a differential pair
  escape      the first millimetres in front of a chip's working pins stay free, except for parts on that same net
  trunk       supply current counts by the ampere, from its source to each part that draws it
  apart       noisy and sensitive parts keep their distance
  overlap     courtyards, escape rings and the board edge

A move can shift, turn or swap parts, slide a connector along its edge, or give a peripheral different pins
(another timer, another gate of the same buffer). Because one cost judges all of them, the chip ends up turned
the right way with each interface on the side that faces its connector."""
import math
import os
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from numba import njit

from .model import DesignError

EDGE = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}


def turn(x, y, rot):
    """KiCad rotates counter-clockwise on a y-down page."""
    r = int(round(rot / 90)) % 4
    return ((x, y), (y, -x), (-x, -y), (-y, x))[r]


def label_side(p):
    """Where a connector's printed legend goes, in footprint coordinates: away from the cable."""
    return {"N": "S", "S": "N", "E": "W", "W": "E"}[p.face] if p.face else "E"


def pin_pitch(p):
    at = [(q.x, q.y) for q in p.fp.pads if q.number in p.labels]
    return min((max(abs(a[0] - b[0]), abs(a[1] - b[1])) for i, a in enumerate(at) for b in at[i + 1:]), default=99)


def printable(p):
    """1 mm letters, turned if they are long, and 0.4 mm between two of them. Finer connectors get their name only."""
    return bool(p.labels) and pin_pitch(p) >= 1.4


def _rects(p, names=True):
    """Courtyard rectangles of a part, plus room for the legend of a connector."""
    out = list(_court(p.fp))
    if printable(p) and (names or len(p.labels) > 1):
        at = [(q.x, q.y) for q in p.fp.pads if q.number in p.labels]
        x0, y0, x1, y1 = p.fp.court
        wide = max(len(t) for t in p.labels.values()) * 0.95
        deep = 1.8 if len(at) > 1 and wide < pin_pitch(p) - 0.2 else wide + 0.6          # a test point has its whole name beside it
        u0, u1, v0, v1 = min(a[0] for a in at) - 1, max(a[0] for a in at) + 1, min(a[1] for a in at) - 1, max(a[1] for a in at) + 1
        out.append({"N": (u0, y0 - deep, u1, y0), "S": (u0, y1, u1, y1 + deep), "E": (x1, v0, x1 + deep, v1), "W": (x0 - deep, v0, x0, v1)}[label_side(p)])
    return out + _ink(p.fp)


def _ink(fp):
    """Printed outlines that reach past the courtyard, one box per side: pin 1 triangles and diode bars do. Two of them must not touch."""
    x0, y0, x1, y1 = fp.court
    side = {}
    for a, b, c, d in fp.ink:
        k = "W" if a < x0 - .01 else "E" if c > x1 + .01 else "N" if b < y0 - .01 else "S" if d > y1 + .01 else None
        if k:
            q = side.get(k, (a, b, c, d))
            side[k] = min(q[0], a), min(q[1], b), max(q[2], c), max(q[3], d)
    return list(side.values())


def _court(fp):
    """Courtyard as rectangles. T and L shapes (radio modules) would waste half a board as one box."""
    pts = [p for s in fp.court_poly for p in s]
    if len(fp.court_poly) <= 4 or any(len(s) == 2 and s[0][0] != s[1][0] and s[0][1] != s[1][1] and len(fp.court_poly) > 1
                                      for s in fp.court_poly):
        return [fp.court]
    vert = [(s[0][0], min(s[0][1], s[1][1]), max(s[0][1], s[1][1])) for s in fp.court_poly if len(s) == 2 and s[0][0] == s[1][0]]
    ys = sorted({round(p[1], 4) for p in pts})
    out = []
    for a, b in zip(ys, ys[1:]):
        if b - a < 0.01:
            continue
        mid = (a + b) / 2
        xs = sorted(v[0] for v in vert if v[1] < mid < v[2])
        out += [(l, a, r, b) for l, r in zip(xs[::2], xs[1::2])]
    return out if 0 < len(out) <= 6 else [fp.court]


@njit(cache=True, nogil=True)
def _mst(xs, ys, k, ex):
    """Prim. ex receives (k-1) edges as x0,y0,x1,y1,i,j. Returns the length."""
    if k < 2:
        return 0.0
    done = np.zeros(k, np.bool_)
    dist = np.full(k, 1e18)
    par = np.zeros(k, np.int64)
    done[0] = True
    for j in range(1, k):
        dist[j] = abs(xs[j] - xs[0]) + abs(ys[j] - ys[0])
    total = 0.0
    for e in range(k - 1):
        b, bd = -1, 1e18
        for j in range(k):
            if not done[j] and dist[j] < bd:
                b, bd = j, dist[j]
        done[b] = True
        i = par[b]
        ex[e, 0], ex[e, 1], ex[e, 2], ex[e, 3], ex[e, 4], ex[e, 5] = xs[i], ys[i], xs[b], ys[b], i, b
        total += math.hypot(xs[b] - xs[i], ys[b] - ys[i])
        for j in range(k):
            if not done[j]:
                d = abs(xs[j] - xs[b]) + abs(ys[j] - ys[b])
                if d < dist[j]:
                    dist[j], par[j] = d, b
    return total


@njit(cache=True, nogil=True)
def _cross(a, b, c, d, e, f, g, h):
    """Do segments (a,b)-(c,d) and (e,f)-(g,h) cross in their interiors?"""
    if max(a, c) < min(e, g) or max(e, g) < min(a, c) or max(b, d) < min(f, h) or max(f, h) < min(b, d):
        return False
    d1 = (c - a) * (f - b) - (d - b) * (e - a)
    d2 = (c - a) * (h - b) - (d - b) * (g - a)
    d3 = (g - e) * (b - f) - (h - f) * (a - e)
    d4 = (g - e) * (d - f) - (h - f) * (c - e)
    return d1 * d2 < -1e-9 and d3 * d4 < -1e-9


# Constant data and mutable state, as flat arrays so that numba can compile everything.
Data = namedtuple("Data", "W H lockx locky rmask margin reach rects nrect gap pox poy nrm ppart net_off net_w net_mate quiet "
                          "near apart ch_net ch_slot ch_first ch_n ch_k opt_pads opt_res edge span home touch lane heads kids slot_net ray w_cross w_face w_over snap side")
State = namedtuple("State", "X Y R net_pad pick pad_used res_used E nlen nface tx ty")


@njit(cache=True, nogil=True)
def _px(D, S, p):
    return S.X[D.ppart[p]] + D.pox[p, S.R[D.ppart[p]]]


@njit(cache=True, nogil=True)
def _py(D, S, p):
    return S.Y[D.ppart[p]] + D.poy[p, S.R[D.ppart[p]]]


@njit(cache=True, nogil=True)
def _eval_net(D, S, n):
    """Tree, length and facing cost of one net, stored in S."""
    a, k = D.net_off[n], D.net_off[n + 1] - D.net_off[n]
    for j in range(k):
        S.tx[j], S.ty[j] = _px(D, S, S.net_pad[a + j]), _py(D, S, S.net_pad[a + j])
    S.nlen[n] = _mst(S.tx, S.ty, k, S.E[n])
    face = 0.0
    if not D.quiet[n]:
        for e in range(k - 1):
            t = S.E[n, e]
            dx, dy = t[2] - t[0], t[3] - t[1]
            d = math.hypot(dx, dy) + 1e-9
            for end in range(2):
                p = S.net_pad[a + int(t[4 + end])]
                r = S.R[D.ppart[p]]
                back = -(dx * D.nrm[p, r, 0] + dy * D.nrm[p, r, 1]) * (1.0 if end == 0 else -1.0) / d
                if back > 0:
                    face += back * min(d, 12.0)
    S.nface[n] = face


@njit(cache=True, nogil=True)
def _crossings(D, S, n):
    if D.quiet[n]:
        return 0.0
    c, N = 0.0, len(D.net_off) - 1
    for e in range(D.net_off[n + 1] - D.net_off[n] - 1):
        t = S.E[n, e]
        for m in range(N):
            if m == n or D.quiet[m]:
                continue
            for f in range(D.net_off[m + 1] - D.net_off[m] - 1):
                u = S.E[m, f]
                if _cross(t[0], t[1], t[2], t[3], u[0], u[1], u[2], u[3]):
                    c += 6.0 if D.net_mate[n] == m else 1.0
    return c


@njit(cache=True, nogil=True)
def _overlap(D, S, i):
    """Depth of every courtyard conflict of part i, and of the board outline."""
    s, ri, X, Y = 0.0, S.R[i], S.X, S.Y
    e, m = D.edge[i], D.margin[i]
    if e < 4:                                           # a connector stays in the range that was asked for along its edge
        at = X[i] if e == 0 or e == 2 else Y[i]
        s += (max(0.0, D.span[i, 0] - at) + max(0.0, at - D.span[i, 1])) * 12.0
    for a in range(D.nrect[i]):
        q = D.rects[i, a, ri]
        ax0, ay0, ax1, ay1 = X[i] + q[0], Y[i] + q[1], X[i] + q[2], Y[i] + q[3]
        if e != 4:                                      # 4: fixed by hand, may hang over
            out = 0.0
            if e != 3: out += max(0.0, m - ax0)
            if e != 1: out += max(0.0, ax1 - (D.W - m))
            if e != 0: out += max(0.0, m - ay0)
            if e != 2: out += max(0.0, ay1 - (D.H - m))
            s += out * 12.0
        for j in range(len(X)):
            if j == i or D.side[i] & D.side[j] == 0:         # on the other side of the board
                continue
            g = max(D.gap[i], D.gap[j])
            far = D.reach[i] + D.reach[j] + g
            if abs(X[i] - X[j]) > far or abs(Y[i] - Y[j]) > far:
                continue
            rj = S.R[j]
            for b in range(D.nrect[j]):
                w = D.rects[j, b, rj]
                ox = min(ax1, X[j] + w[2]) - max(ax0, X[j] + w[0]) + g
                if ox <= 1e-6:
                    continue
                oy = min(ay1, Y[j] + w[3]) - max(ay0, Y[j] + w[1]) + g
                if oy > 1e-6:
                    s += min(ox, oy) * (2.0 + min(max(ox, oy), 6.0))
    return s


@njit(cache=True, nogil=True)
def _clip(x0, y0, x1, y1, a, b, c, d):
    """Length of a segment inside a rectangle (Liang-Barsky)."""
    dx, dy, lo, hi = x1 - x0, y1 - y0, 0.0, 1.0
    for p, q in ((-dx, x0 - a), (dx, c - x0), (-dy, y0 - b), (dy, d - y0)):
        if p == 0:
            if q < 0:
                return 0.0
        elif p < 0:
            lo = max(lo, q / p)
        else:
            hi = min(hi, q / p)
    return max(0.0, hi - lo) * math.hypot(dx, dy)


@njit(cache=True, nogil=True)
def _blocks(D, S, i, n):
    """How much of net n's straight path part i stands on."""
    if D.touch[i, n] or D.side[i] == 2:                      # such paths run on top
        return 0.0
    s, r = 0.0, S.R[i]
    for e in range(D.net_off[n + 1] - D.net_off[n] - 1):
        t = S.E[n, e]
        for a in range(D.nrect[i]):
            q = D.rects[i, a, r]
            s += _clip(t[0], t[1], t[2], t[3], S.X[i] + q[0], S.Y[i] + q[1], S.X[i] + q[2], S.Y[i] + q[3])
    return s


@njit(cache=True, nogil=True)
def _lanes_of_part(D, S, i):
    s = 0.0
    for n in range(len(D.lane)):
        if D.lane[n]:
            s += D.lane[n] * _blocks(D, S, i, n)
    return s


@njit(cache=True, nogil=True)
def _lane_of_net(D, S, n):
    s = 0.0
    if D.lane[n]:
        for i in range(len(S.X)):
            s += D.lane[n] * _blocks(D, S, i, n)
    return s


@njit(cache=True, nogil=True)
def _ray(D, S, k, i):
    """How deep part i stands in front of the pin that slot k uses."""
    p = S.net_pad[k]
    j = D.ppart[p]
    if D.ray[p] <= 0 or i == j or D.side[i] & D.side[j] == 0 or D.quiet[D.slot_net[k]] or D.touch[i, D.slot_net[k]]:
        return 0.0
    r = S.R[j]
    nx, ny = D.nrm[p, r, 0], D.nrm[p, r, 1]
    if nx == 0 and ny == 0:
        return 0.0
    x, y = _px(D, S, p), _py(D, S, p)
    far = D.ray[p] + D.reach[i] + 1.0
    if abs(S.X[i] - x) > far or abs(S.Y[i] - y) > far:
        return 0.0
    s, q = 0.0, S.R[i]
    for a in range(D.nrect[i]):
        w = D.rects[i, a, q]
        s += _clip(x, y, x + nx * D.ray[p], y + ny * D.ray[p], S.X[i] + w[0], S.Y[i] + w[1], S.X[i] + w[2], S.Y[i] + w[3])
    return s * 1.6


@njit(cache=True, nogil=True)
def _rays_of_part(D, S, i):
    s = 0.0
    for k in range(len(D.slot_net)):
        if S.net_pad[k] < 0:
            continue
        if D.ppart[S.net_pad[k]] == i:
            for j in range(len(S.X)):
                s += _ray(D, S, k, j)
        else:
            s += _ray(D, S, k, i)
    return s


@njit(cache=True, nogil=True)
def _rays_of_choice(D, S, c):
    s = 0.0
    for q in range(D.ch_k[c]):
        for j in range(len(S.X)):
            s += _ray(D, S, D.ch_slot[c, q], j)
    return s


@njit(cache=True, nogil=True)
def _near(D, S, i):
    s = 0.0
    for q in range(len(D.near)):
        pa, pb = int(D.near[q, 0]), int(D.near[q, 1])
        if pb < 0:                                      # the pin is still being chosen: look it up
            pb = S.net_pad[-pb - 1]
        if D.ppart[pa] == i or D.ppart[pb] == i:
            d = math.hypot(_px(D, S, pa) - _px(D, S, pb), _py(D, S, pa) - _py(D, S, pb))
            s += D.near[q, 3] * (0.35 * d + max(0.0, d - D.near[q, 2]) * 3.0)
    for q in range(len(D.apart)):
        a, b = int(D.apart[q, 0]), int(D.apart[q, 1])
        if a == i or b == i:
            s += max(0.0, D.apart[q, 2] - math.hypot(S.X[a] - S.X[b], S.Y[a] - S.Y[b])) * D.apart[q, 3]
    return s


@njit(cache=True, nogil=True)
def _home(D, S, i):
    """Millimetres outside the area that the floor plan gives this part."""
    h = D.home[i]
    return 6.0 * (max(0.0, h[0] - S.X[i], S.X[i] - h[2]) + max(0.0, h[1] - S.Y[i], S.Y[i] - h[3]))


@njit(cache=True, nogil=True)
def _near_choice(D, S, c):
    """The part of the near cost that depends on which pins choice c uses."""
    s = 0.0
    for q in range(len(D.near)):
        slot = -int(D.near[q, 1]) - 1
        if slot < 0:
            continue
        for k in range(D.ch_k[c]):
            if D.ch_slot[c, k] == slot:
                pa, pb = int(D.near[q, 0]), S.net_pad[slot]
                d = math.hypot(_px(D, S, pa) - _px(D, S, pb), _py(D, S, pa) - _py(D, S, pb))
                s += D.near[q, 3] * (0.35 * d + max(0.0, d - D.near[q, 2]) * 3.0)
    return s


@njit(cache=True, nogil=True)
def _can_pick(D, S, c, o):
    row = D.ch_first[c] + o
    for k in range(D.ch_k[c]):
        u = S.pad_used[D.opt_pads[row, k]]
        if u and u != c + 1:
            return False
    for k in range(D.opt_res.shape[1]):
        r = D.opt_res[row, k]
        if r >= 0 and S.res_used[r] and S.res_used[r] != c + 1:
            return False
    return True


@njit(cache=True, nogil=True)
def _set_pick(D, S, c, o):
    if S.pick[c] >= 0:
        old = D.ch_first[c] + S.pick[c]
        for k in range(D.ch_k[c]):
            S.pad_used[D.opt_pads[old, k]] = 0
        for k in range(D.opt_res.shape[1]):
            if D.opt_res[old, k] >= 0:
                S.res_used[D.opt_res[old, k]] = 0
    S.pick[c] = o
    if o >= 0:
        new = D.ch_first[c] + o
        for k in range(D.ch_k[c]):
            S.pad_used[D.opt_pads[new, k]] = c + 1
            S.net_pad[D.ch_slot[c, k]] = D.opt_pads[new, k]
        for k in range(D.opt_res.shape[1]):
            if D.opt_res[new, k] >= 0:
                S.res_used[D.opt_res[new, k]] = c + 1


@njit(cache=True, nogil=True)
def _first_picks(D, S):
    """A legal pin assignment to start from: the most constrained choice goes first, with random restarts."""
    order = np.argsort(D.ch_n)
    for attempt in range(2000):
        good = True
        for c in order:
            start = np.random.randint(D.ch_n[c])
            hit = False
            for s in range(D.ch_n[c]):
                o = (start + s) % D.ch_n[c]
                if _can_pick(D, S, c, o):
                    _set_pick(D, S, c, o)
                    hit = True
                    break
            if not hit:
                good = False
                break
        if good:
            return True
        for c in range(len(D.ch_n)):
            _set_pick(D, S, c, -1)
    return False


@njit(cache=True, nogil=True)
def _score(D, S):
    """total, length, crossings, facing, overlap, near"""
    length = face = cr = over = near = wire = 0.0
    for n in range(len(D.net_off) - 1):
        wire += D.net_w[n] * S.nlen[n]
        if not D.quiet[n]:
            length += S.nlen[n]
            face += S.nface[n]
        cr += _crossings(D, S, n)
        near += 2 * _lane_of_net(D, S, n)
    for i in range(len(S.X)):
        over += _overlap(D, S, i)
        near += _near(D, S, i) + _rays_of_part(D, S, i) + 2 * _home(D, S, i)
    return np.array([wire + D.w_face * face + D.w_cross * cr / 2 + D.w_over * over / 2 + near / 2, length, cr / 2, face, over / 2, near / 2])


@njit(cache=True, nogil=True)
def _refresh(D, S):
    for n in range(len(D.net_off) - 1):
        _eval_net(D, S, n)


@njit(cache=True, nogil=True)
def _own(D, S, i, wo):
    return wo * _overlap(D, S, i) + _near(D, S, i) + _home(D, S, i) + _lanes_of_part(D, S, i) + _rays_of_part(D, S, i)


@njit(cache=True, nogil=True)
def _anneal(D, S, seed, moves, t0, t1):
    np.random.seed(seed)
    P, N, C = len(S.X), len(D.net_off) - 1, len(D.ch_n)
    X, Y, R = S.X, S.Y, S.R
    if C and S.pick[0] < 0 and not _first_picks(D, S):
        return np.array([-1.0, 0, 0, 0, 0, 0])
    _refresh(D, S)
    mv = np.array([i for i in range(P) if not (D.lockx[i] and D.locky[i])])
    if not len(mv) and not C:
        return _score(D, S)
    keepL, keepF, keepE = np.zeros(N), np.zeros(N), np.zeros_like(S.E)
    changed, mark = np.zeros(N + 8, np.int64), np.full(N, -1, np.int64)
    gang, oldX, oldY, oldR = np.zeros(P, np.int64), np.zeros(P), np.zeros(P), np.zeros(P, np.int64)
    best, bX, bY, bR, bP = 1e18, X.copy(), Y.copy(), R.copy(), S.pick.copy()
    big = max(D.W, D.H)
    for step in range(moves + 1):
        f = step / moves
        if step == moves or (f > 0.75 and step % 20000 == 0):
            t = _score(D, S)[0]
            if t < best:
                best = t
                bX[:], bY[:], bR[:], bP[:] = X, Y, R, S.pick
            if step == moves:
                break
        T = t0 * (t1 / t0) ** f
        wo = D.w_over * (0.03 + 0.97 * min(1.0, 1.25 * f) ** 2) if t0 > 20 else D.w_over
        wc = D.w_cross * min(1.0, 0.2 + 1.6 * f) if t0 > 20 else D.w_cross
        reach = max(3 * D.snap, 0.5 * big * (1 - f) ** 1.7 * (1.0 if t0 > 20 else 0.2))
        limit = -T * math.log(max(np.random.random(), 1e-300))      # accept when the cost rises by less than this
        kind = np.random.random()
        c = c2 = old = old2 = -1
        g = nch = 0
        before = after = 0.0
        if C and (kind < 0.10 or not len(mv)):                      # --- other pins
            c = np.random.randint(C)
            o = np.random.randint(D.ch_n[c])
            old = S.pick[c]
            if o == old:
                continue
            before = _near_choice(D, S, c) + _rays_of_choice(D, S, c)
            if _can_pick(D, S, c, o):
                _set_pick(D, S, c, o)
            else:                                                   # taken: trade with the owner if both are single pins
                own = S.pad_used[D.opt_pads[D.ch_first[c] + o, 0]] - 1
                if D.ch_k[c] != 1 or own < 0 or own == c or D.ch_k[own] != 1:
                    continue
                want, o2 = D.opt_pads[D.ch_first[c] + old, 0], -1
                for q in range(D.ch_n[own]):
                    if D.opt_pads[D.ch_first[own] + q, 0] == want:
                        o2 = q
                        break
                if o2 < 0:
                    continue
                c2, old2 = own, S.pick[own]
                before += _near_choice(D, S, c2) + _rays_of_choice(D, S, c2)
                _set_pick(D, S, c2, -1)
                _set_pick(D, S, c, -1)
                ok = _can_pick(D, S, c, o)
                if ok:
                    _set_pick(D, S, c, o)
                    ok = _can_pick(D, S, c2, o2)
                    if ok:
                        _set_pick(D, S, c2, o2)
                if not ok:
                    _set_pick(D, S, c, -1)
                    _set_pick(D, S, c, old)
                    _set_pick(D, S, c2, old2)
                    continue
            after = _near_choice(D, S, c) + _rays_of_choice(D, S, c)
            for k in range(D.ch_k[c]):
                changed[nch] = D.ch_net[c, k]
                nch += 1
            if c2 >= 0:
                after += _near_choice(D, S, c2) + _rays_of_choice(D, S, c2)
                changed[nch] = D.ch_net[c2, 0]
                nch += 1
        else:                                                       # --- moving parts: collect who moves
            i = mv[np.random.randint(len(mv))]
            free = not D.lockx[i] and not D.locky[i]
            if kind < 0.28 and len(D.heads):                        # a chip with everything that belongs to it
                i = D.heads[np.random.randint(len(D.heads))]
                gang[0], g = i, 1
                for j in D.kids[i]:
                    if j < 0:
                        break
                    gang[g] = j
                    g += 1
            elif kind < 0.36 and free:                              # two parts trade places
                j = mv[np.random.randint(len(mv))]
                if j == i or D.lockx[j] or D.locky[j]:
                    continue
                gang[0], gang[1], g = i, j, 2
            elif kind < 0.50 and len(D.near):                       # a part goes beside the pin it belongs to
                q = np.random.randint(len(D.near))
                i = D.ppart[int(D.near[q, 0])]
                if D.lockx[i] or D.locky[i]:
                    continue
                gang[0], g = i, 1
            else:
                gang[0], g = i, 1
            for m in range(g):
                j = gang[m]
                oldX[m], oldY[m], oldR[m] = X[j], Y[j], R[j]
                before += _own(D, S, j, wo)
            if kind < 0.28 and len(D.heads):
                if np.random.random() < 0.3 and not D.lockx[i] and not D.locky[i]:
                    turns = 1 + np.random.randint(3)                # rigid rotation about the chip
                    if not (D.rmask[i] >> ((R[i] + turns) % 4)) & 1:
                        continue
                    for m in range(g):
                        j = gang[m]
                        dx, dy = X[j] - oldX[0], Y[j] - oldY[0]
                        for _ in range(turns):
                            dx, dy = dy, -dx
                        X[j], Y[j], R[j] = oldX[0] + dx, oldY[0] + dy, (R[j] + turns) % 4
                else:
                    dx = 0.0 if D.lockx[i] else round((np.random.random() * 2 - 1) * reach / D.snap) * D.snap
                    dy = 0.0 if D.locky[i] else round((np.random.random() * 2 - 1) * reach / D.snap) * D.snap
                    for m in range(g):
                        X[gang[m]] += dx
                        Y[gang[m]] += dy
            elif g == 2:
                X[i], Y[i], X[gang[1]], Y[gang[1]] = X[gang[1]], Y[gang[1]], X[i], Y[i]
            elif kind < 0.50 and len(D.near):
                pa, pb = int(D.near[q, 0]), int(D.near[q, 1])
                if pb < 0:
                    pb = S.net_pad[-pb - 1]
                r = np.random.randint(4)
                if (D.rmask[i] >> r) & 1:
                    R[i] = r
                rb = R[D.ppart[pb]]
                nx, ny = D.nrm[pb, rb, 0], D.nrm[pb, rb, 1]
                out, side = np.random.random() * D.near[q, 2] * 1.3 + 0.3, (np.random.random() - 0.5) * 3.0
                if nx == 0 and ny == 0:
                    a = np.random.random() * 6.2832
                    nx, ny = math.cos(a), math.sin(a)
                X[i] = _px(D, S, pb) + nx * out - ny * side - D.pox[pa, R[i]]
                Y[i] = _py(D, S, pb) + ny * out + nx * side - D.poy[pa, R[i]]
            else:
                if np.random.random() < 0.25:
                    r = np.random.randint(4)
                    if (D.rmask[i] >> r) & 1:
                        R[i] = r
                    elif D.rmask[i] != (1 << R[i]):
                        continue
                if R[i] == oldR[0]:
                    if not D.lockx[i]:
                        X[i] += (np.random.random() * 2 - 1) * reach
                    if not D.locky[i]:
                        Y[i] += (np.random.random() * 2 - 1) * reach
            if g == 1:
                if not D.lockx[i]:
                    X[i] = round(min(max(X[i], 0.0), D.W) / D.snap) * D.snap
                if not D.locky[i]:
                    Y[i] = round(min(max(Y[i], 0.0), D.H) / D.snap) * D.snap
            for m in range(g):
                after += _own(D, S, gang[m], wo)
                for n in range(N):
                    if D.touch[gang[m], n] and mark[n] != step:
                        mark[n] = step
                        changed[nch] = n
                        nch += 1
        # nets: length, facing and corridors first; crossings only if the move is still alive
        cb = ca = 0.0
        for q in range(nch):
            n = changed[q]
            before += D.net_w[n] * S.nlen[n] + D.w_face * S.nface[n] + _lane_of_net(D, S, n)
            keepL[n], keepF[n] = S.nlen[n], S.nface[n]
            keepE[n] = S.E[n]
        dead = False
        for q in range(nch):
            n = changed[q]
            _eval_net(D, S, n)
            after += D.net_w[n] * S.nlen[n] + D.w_face * S.nface[n] + _lane_of_net(D, S, n)
        if after - before > limit + 60 * wc:
            dead = True
        if not dead:
            for q in range(nch):
                ca += _crossings(D, S, changed[q])
            for q in range(nch):                                    # put the old trees back to count what was there
                n = changed[q]
                keepE[n], S.E[n] = S.E[n].copy(), keepE[n].copy()
            for q in range(nch):
                cb += _crossings(D, S, changed[q])
            for q in range(nch):
                n = changed[q]
                keepE[n], S.E[n] = S.E[n].copy(), keepE[n].copy()
        if dead or after - before + wc * (ca - cb) > limit:
            for q in range(nch):
                n = changed[q]
                S.nlen[n], S.nface[n] = keepL[n], keepF[n]
                S.E[n] = keepE[n]
            if c >= 0:
                _set_pick(D, S, c, -1)
                if c2 >= 0:
                    _set_pick(D, S, c2, -1)
                    _set_pick(D, S, c2, old2)
                _set_pick(D, S, c, old)
            for m in range(g):
                X[gang[m]], Y[gang[m]], R[gang[m]] = oldX[m], oldY[m], oldR[m]
    X[:], Y[:], R[:] = bX, bY, bR
    for c in range(C):
        _set_pick(D, S, c, -1)
    for c in range(C):
        _set_pick(D, S, c, bP[c])
    _refresh(D, S)
    return _score(D, S)


# --- from a Board to arrays and back -------------------------------------------------------------

def _normals(p, fp):
    """Which way each pad leaves its chip. Zero for two-pin parts, connectors in rows and pads under the body."""
    out = {}
    pads = [q for q in fp.pads if q.number]
    if len({q.number for q in pads}) < 5:
        return out
    xs, ys = [q.x for q in pads], [q.y for q in pads]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    hx, hy = (max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2
    two_rows = len({round(y, 2) for y in ys}) == 2, len({round(x, 2) for x in xs}) == 2
    for q in pads:
        u, v = (q.x - cx) / hx if hx > .5 else 0, (q.y - cy) / hy if hy > .5 else 0
        if max(abs(u), abs(v)) < 0.8:
            continue
        if two_rows[0] or (not two_rows[1] and abs(v) > abs(u)):
            out[q.number] = (0, math.copysign(1, v)) if abs(v) > .8 else (0, 0)
        else:
            out[q.number] = (math.copysign(1, u), 0) if abs(u) > .8 else (0, 0)
    return out


def edge_rotation(p):
    """The rotation that turns a connector's mouth towards its board edge."""
    want = EDGE[p.edge]
    for r in (0, 90, 180, 270):
        if turn(*EDGE[p.face or "S"], r) == want or tuple(round(v) for v in turn(*EDGE[p.face or "S"], r)) == want:
            return r
    raise DesignError(p.ref)


def _stick_out(p, rot, body):
    """How far the part may reach over its edge: what it wants, but its pads stay on the board. The tabs of many plugs reach the front of their body."""
    sx, sy = EDGE[p.edge]
    front = max(sx * x + sy * y for x in (body[0], body[2]) for y in (body[1], body[3]))
    copper = -1e9
    for q in p.fp.pads:
        x, y = turn(q.x, q.y, rot)
        w, h = (q.w, q.h) if rot % 180 == 0 else (q.h, q.w)
        copper = max(copper, sx * x + sy * y + (abs(sx) * w + abs(sy) * h) / 2)
    return min(p.overhang, front - copper - 0.35)


def solve(board, seconds=30, seeds=None, moves=None, log=print, weights=None, lap=0):
    """Place every part that is not fixed and decide every open pin choice. Returns good solutions, best first, with the best applied."""
    W, H = board.size
    w = dict(cross=5.0, face=0.6, over=9.0)
    w.update(weights or {})
    parts = list(board.parts.values())
    P = len(parts)
    index = {p.ref: i for i, p in enumerate(parts)}
    X, Y, R = np.zeros(P), np.zeros(P), np.zeros(P, np.int64)
    lockx, locky, edge = np.zeros(P, np.bool_), np.zeros(P, np.bool_), np.full(P, 9, np.int64)
    span = np.zeros((P, 2))
    from . import islands
    side, across = islands.homes(board), islands.across(board) if board.islands else {}
    home = np.array([board.homes.get(p.ref) or side.get(p.ref) or (0.0, 0.0, W, H) for p in parts], float)
    rmask, margin, gap, reach = np.zeros(P, np.int64), np.full(P, 0.6), np.zeros(P), np.zeros(P)
    rl = [_rects(p) for p in parts]
    rects = np.zeros((P, max(map(len, rl)), 4, 4))
    rng = np.random.default_rng(1)
    pad_id, ppart, pox, poy, nrm = {}, [], [], [], []
    for i, p in enumerate(parts):
        fp = p.fp
        for a, (x0, y0, x1, y1) in enumerate(rl[i]):
            for r in range(4):
                (ax, ay), (bx, by) = turn(x0, y0, r * 90), turn(x1, y1, r * 90)
                rects[i, a, r] = min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)
        reach[i] = max(abs(v) for q in rl[i] for v in q)
        gap[i] = max(p.gap, 0.15)
        normal = _normals(p, fp)
        best = {}
        for q in fp.pads:
            if q.number and (q.number not in best or q.w * q.h > best[q.number].w * best[q.number].h):
                best[q.number] = q
        for num, q in best.items():
            pad_id[p.ref, num] = len(ppart)
            ppart.append(i)
            t = [turn(q.x, q.y, r * 90) for r in range(4)]
            pox.append([v[0] for v in t]), poy.append([v[1] for v in t])
            n = normal.get(num, (0, 0))
            nrm.append([turn(*n, r * 90) for r in range(4)])
        rmask[i] = sum(1 << (r // 90) for r in p.rots)
        X[i], Y[i] = rng.uniform(.2 * W, .8 * W), rng.uniform(.2 * H, .8 * H)
        if p.fixed:
            X[i], Y[i], R[i] = p.fixed[0], p.fixed[1], int(p.fixed[2] // 90) % 4
            lockx[i] = locky[i] = True
            edge[i], rmask[i] = 4, 1 << R[i]
        elif p.edge:
            rot = edge_rotation(p)
            R[i], rmask[i] = rot // 90, 1 << (rot // 90)
            bx = [turn(fp.body[0], fp.body[1], rot), turn(fp.body[2], fp.body[3], rot)]
            x0, x1 = sorted((bx[0][0], bx[1][0]))
            y0, y1 = sorted((bx[0][1], bx[1][1]))
            edge[i] = "NESW".index(p.edge)
            over = _stick_out(p, rot, (x0, y0, x1, y1))
            if p.edge in "NS":
                locky[i] = True
                Y[i] = -over - y0 if p.edge == "N" else H + over - y1
                lo, hi = span[i] = p.slide or (0, W)
                X[i] = (lo + hi) / 2
                lockx[i] = hi - lo < 0.01
            else:
                lockx[i] = True
                X[i] = -over - x0 if p.edge == "W" else W + over - x1
                lo, hi = span[i] = p.slide or (0, H)
                Y[i] = (lo + hi) / 2
                locky[i] = hi - lo < 0.01
        elif p.ref in across:                                # stands over the gap, with each side on its own
            rot, axis, at = across[p.ref]
            R[i], rmask[i] = rot // 90, 1 << (rot // 90)
            if axis == "x":
                X[i], lockx[i] = at, True
            else:
                Y[i], locky[i] = at, True
        else:
            R[i] = p.rots[0] // 90

    # nets: ground and poured rails do not pull parts around; their "near" rules do
    nets = [n for n in board.nets.values() if n.kind != "ground"]
    slots, off, weight, quiet, names, lane = [], [0], [], [], [], []
    where = {}
    for n in nets:
        pins = [(p.ref, num) for p, num in board.on(n.name)]
        ch = [(c, k) for c, ch_ in enumerate(board.choices) for k, m in enumerate(ch_.nets) if m == n.name]
        if len(pins) + len(ch) < 2:
            continue
        for c, k in ch:
            where[c, k] = (len(names), len(slots) + len(pins) + ch.index((c, k)))
        slots += [pad_id[q] for q in pins] + [-1] * len(ch)
        off.append(len(slots))
        names.append(n.name)
        rail = n.kind == "power" and len(board.layers) > 2 and len(pins) > 6
        quiet.append(rail)
        weight.append((0.04 if rail else (0.35 if n.kind == "power" else 1.0) + min(n.amps, 6) * 0.6) * n.weight * (1.6 if n.zdiff or n.kind in ("clock", "switch") else 1))
        lane.append(0.0)
    # a pair's lane runs straight from chip to chip: even its own termination resistors stand beside it, not in it
    for n in nets:
        if n.zdiff:
            ends = {}
            for p, num in board.on(n.name):
                if p.ref[0] in "UJ":
                    ends.setdefault(p.ref, []).append(pad_id[p.ref, num])
            for a, b_ in zip(list(ends), list(ends)[1:]):
                slots += [ends[a][0], ends[b_][0]]
                off.append(len(slots))
                names.append(n.name + " lane")
                quiet.append(True)
                weight.append(0.3)
                lane.append(2.0)
    # supply trunks: source and real consumers only, weighted by current
    for n in nets:
        if n.kind != "power" or not n.amps:
            continue
        ends = [(p, num) for p, num in board.on(n.name)
                if (n.source and p.ref == n.source[0]) or p.draws.get(n.name, 0) >= 0.1 or (p.ref[0] in "QFJL" and n.amps >= 1)]
        pads = list(dict.fromkeys(pad_id[p.ref, num] for p, num in ends if num == next(m for m, x in p.pins.items() if x == n.name)))
        if len(pads) > 1:
            slots += pads
            off.append(len(slots))
            names.append(n.name + " trunk")
            quiet.append(True)
            weight.append(0.25 + 0.5 * min(n.amps, 6))
            lane.append(0.0)
    N = len(names)
    mate = np.array([names.index(board.nets[m].mate) if m in board.nets and board.nets[m].mate in names else -1 for m in names], np.int64)
    cs = board.choices
    rows = sum(len(c.options) for c in cs)
    kmax, rmax = max([len(c.nets) for c in cs] + [1]), max([len(o[1]) for c in cs for o in c.options] + [1])
    opt_pads, opt_res = np.zeros((max(rows, 1), kmax), np.int64), np.full((max(rows, 1), rmax), -1, np.int64)
    first, res_id, r = [], {}, 0
    ch_net, ch_slot = np.zeros((max(len(cs), 1), kmax), np.int64), np.zeros((max(len(cs), 1), kmax), np.int64)
    for c, ch_ in enumerate(cs):
        first.append(r)
        for k in range(len(ch_.nets)):
            if (c, k) not in where:
                raise DesignError(f"net {ch_.nets[k]} goes to {ch_.ref} and nowhere else")
            ch_net[c, k], ch_slot[c, k] = where[c, k]
        for pads, res, _ in ch_.options:
            opt_pads[r, :len(pads)] = [pad_id[ch_.ref, q] for q in pads]
            for k, name in enumerate(sorted(res)):
                opt_res[r, k] = res_id.setdefault((ch_.ref, name), len(res_id))
            r += 1

    def far_end(n):
        if n.other.startswith("@"):
            for c, ch_ in enumerate(cs):
                if ch_.ref == n.ref and n.other[1:] in ch_.nets:
                    return -where[c, ch_.nets.index(n.other[1:])][1] - 1
        return pad_id[n.ref, _pin_of(board, n)]

    near = np.array([[pad_id[p.ref, board.pin(p, n.pin)], far_end(n), n.mm, n.weight]
                     for p in parts for n in p.near] or np.zeros((0, 4)), float).reshape(-1, 4)
    apart = np.array([[index[a], index[b], mm, wt] for a, b, mm, wt in board.apart] or np.zeros((0, 4)), float).reshape(-1, 4)
    ppart = np.array(ppart, np.int64)
    net_pad0 = np.array(slots, np.int64)
    touch = np.zeros((P, N), np.bool_)
    for n in range(N):
        for s in range(off[n], off[n + 1]):
            if net_pad0[s] >= 0:
                touch[ppart[net_pad0[s]], n] = True
    for (c, k), (n, s) in where.items():
        touch[index[cs[c].ref], n] = True
    # who travels with whom: a part follows the part its strongest "near" rule names, and that one's leader in turn
    boss = {}
    for p in parts:
        if p.near and not p.fixed and not p.edge:
            boss[p.ref] = max(p.near, key=lambda n: n.weight).ref
    flock = {}
    for ref in boss:
        up, seen = boss[ref], {ref}
        while up not in seen:
            flock.setdefault(up, []).append(index[ref])
            seen.add(up)
            if up not in boss:
                break
            up = boss[up]
    slot_net = np.zeros(len(slots), np.int64)
    for n in range(N):
        slot_net[off[n]:off[n + 1]] = n
    ray = np.zeros(len(ppart))                            # only pins that must leave through a crowd: chips with 8 pins or more
    for (ref, num), k in pad_id.items():
        p = parts[index[ref]]
        if p.ref[0] == "U" and len(p.fp.pads) >= 8 and p.fp.smd:
            ray[k] = 3.2
    heads = np.array([index[r] for r in flock if not (lockx[index[r]] and locky[index[r]])], np.int64)
    kids = np.full((P, max(map(len, flock.values()), default=0) + 1), -1, np.int64)
    for r, f in flock.items():
        kids[index[r], :len(f)] = f
    D = Data(W, H, lockx, locky, rmask, margin, reach, rects, np.array([len(q) for q in rl], np.int64), gap, np.array(pox), np.array(poy),
             np.array(nrm, float), ppart, np.array(off, np.int64), np.array(weight), mate, np.array(quiet, np.bool_), near, apart,
             ch_net, ch_slot, np.array(first, np.int64), np.array([len(c.options) for c in cs], np.int64),
             np.array([len(c.nets) for c in cs], np.int64), opt_pads, opt_res, edge, span, home, touch, np.array(lane), heads, kids, slot_net, ray, float(w["cross"]), float(w["face"]), float(w["over"]), 0.1, np.array([p.sides for p in parts], np.int64))
    kmaxn = max(np.diff(D.net_off)) if N else 1

    def fresh():
        return State(X.copy(), Y.copy(), R.copy(), net_pad0.copy(), np.full(len(cs), -1, np.int64), np.zeros(len(ppart), np.int64),
                     np.zeros(len(res_id) + 1, np.int64), np.zeros((N, max(kmaxn, 2), 6)), np.zeros(N), np.zeros(N), np.zeros(kmaxn + 1), np.zeros(kmaxn + 1))

    import time
    cpu = os.cpu_count() or 1
    seeds = seeds or cpu * 2
    probe = fresh()
    if _anneal(D, probe, 1, 2000, 60.0, 0.3)[0] < 0:         # also compiles
        raise DesignError("no legal pin assignment exists: two functions need the same pins or timers")
    t = time.time()
    _anneal(D, fresh(), 1, 60000, 60.0, 0.3)
    rate = 60000 / (time.time() - t)
    moves = moves or int(min(max(0.45 * rate * seconds * cpu / seeds, 2e5), 2e7))      # threads share caches: about half the single speed each

    def explore(seed):
        S = fresh()
        return _anneal(D, S, seed, moves // 2, 60.0, 0.4), S

    def polish(job):
        seed, start = job
        S = State(*(a.copy() for a in start))
        return _anneal(D, S, seed, moves, 6.0, 0.1), S

    with ThreadPoolExecutor(cpu) as pool:              # many quick looks, then work on the best few
        first = sorted(pool.map(explore, range(1 + 1000 * lap, seeds + 1 + 1000 * lap)), key=lambda q: q[0][0])
        results = sorted(pool.map(polish, [(100 + i + 1000 * lap, first[i % max(1, min(len(first), cpu // 2))][1]) for i in range(cpu)]), key=lambda q: q[0][0])
    everyone = sorted(first + results, key=lambda q: q[0][0])
    info = dict(moves=moves * seeds, seconds=round(time.time() - t, 1), seeds=seeds, spread=[round(float(q[0][0])) for q in everyone])
    found = []
    for score, S in sorted(results, key=lambda q: q[0][0]) + first:
        sol = dict(parts={p.ref: [round(float(S.X[i]), 4), round(float(S.Y[i]), 4), int(S.R[i]) * 90] for i, p in enumerate(parts)},
                   picks=[[list(c.options[int(k)][0]), list(c.options[int(k)][2])] for c, k in zip(cs, S.pick)],
                   info={**info, **dict(zip(("cost", "length", "crossings", "facing", "overlap", "near"), (round(float(v), 2) for v in score)))})
        apply(board, sol)
        settle(board, sol)
        clash = overlaps(board)
        if clash:
            worst = clash
        else:
            found.append(sol)
    if not found:
        raise DesignError("parts do not fit on the board: " + "; ".join(worst[:6]))
    apply(board, found[0])
    i = found[0]["info"]
    log(f"placement: {info['moves'] / 1e6:.1f} M moves in {info['seconds']} s, {len(found)} usable; best has {i['length']:.0f} mm of connections and {i['crossings']:.0f} crossings")
    return found


def apply(board, sol):
    """Put a solution on the board: positions, and which pins carry which nets."""
    if not hasattr(board, "_before"):                     # pins as board.py left them
        board._before = {c.ref: (dict(board.parts[c.ref].pins), dict(board.parts[c.ref].nc)) for c in board.choices}
    for ref, (pins, nc) in board._before.items():
        board.parts[ref].pins, board.parts[ref].nc = dict(pins), dict(nc)
    for ref, (x, y, rot) in sol["parts"].items():
        p = board.parts[ref]
        p.x, p.y, p.rot = x, y, rot
    for c, (pads, labels) in zip(board.choices, sol["picks"]):
        c.picked = next(i for i, o in enumerate(c.options) if list(o[0]) == pads and list(o[2]) == labels)
        for net, pad in zip(c.nets, pads):
            board.parts[c.ref].pins[pad] = net
    for done in board.after_placement:
        done()


def kind_of(p):
    return f"{p.mpn or p.value}|{p.footprint}"


def mend(board, data, most=8):
    """The placement of the last build for a design that has changed a little: everything stays, and the few new parts get the best free spot. None if that is not possible."""
    was = data.get("kinds", {})
    old = {r: v for r, v in data["parts"].items() if r in board.parts and was.get(r, kind_of(board.parts[r])).split("|")[1] == board.parts[r].footprint}
    new = [p for p in board.parts.values() if p.ref not in old]
    fits = len(data["picks"]) == len(board.choices) and all(any(list(o[0]) == a and list(o[2]) == z for o in c.options) for c, (a, z) in zip(board.choices, data["picks"]))
    if not fits or len(new) > most or any(p.edge or p.fixed or len(p.pins) > 8 for p in new):
        return None
    apply(board, dict(data, parts=old))
    W, H = board.size
    taken = [r for ref in old for r in world_rects(board.parts[ref])]
    spots = {}
    for ref in old:
        for num, net in board.parts[ref].pins.items():
            spots.setdefault(net, []).extend(pad_xy(board.parts[ref], num))
    for p in sorted(new, key=lambda p: -abs((p.fp.court[2] - p.fp.court[0]) * (p.fp.court[3] - p.fp.court[1]))):
        best = None
        for p.rot in p.rots:
            for i in range(2, int(2 * W) - 1):
                for j in range(2, int(2 * H) - 1):
                    p.x, p.y = i / 2, j / 2
                    mine = world_rects(p)
                    if any(r[0] < .5 or r[1] < .5 or r[2] > W - .5 or r[3] > H - .5 for r in mine):
                        continue
                    pads = {num: pad_xy(p, num) for num in p.pins}
                    far = sum(n.weight * min(math.dist(a, b) for a in pads[board.pin(p, n.pin)] for b in pad_xy(board.parts[n.ref], _pin_of(board, n))) for n in p.near if n.ref in old)
                    far += sum((0.2 if board.nets[net].kind == "ground" else 1.0) * min((math.dist(a, b) for a in pads[num] for b in spots.get(net, [])), default=0.0) for num, net in p.pins.items())
                    if (best is None or far < best[0]) and not any(r[0] < s[2] + .15 and s[0] < r[2] + .15 and r[1] < s[3] + .15 and s[1] < r[3] + .15 for r in mine for s in taken):
                        best = (far, p.x, p.y, p.rot)
        if best is None:
            return None
        _, p.x, p.y, p.rot = best
        old[p.ref] = [p.x, p.y, p.rot]
        taken += world_rects(p)
        for num, net in p.pins.items():
            spots.setdefault(net, []).extend(pad_xy(p, num))
    if overlaps(board):
        return None
    return dict(parts=old, picks=data["picks"], info=dict(data.get("info", {}), mended=[p.ref for p in new]))


def _pin_of(board, n):
    q = board.parts[n.ref]
    if n.other.startswith("@"):
        hit = [num for num, net in q.pins.items() if net == n.other[1:]]
        if not hit:
            raise DesignError(f"{n.ref} has no pin on {n.other[1:]}")
        return hit[0]
    return board.pin(q, n.other)


def world_rects(p, names=True):
    out = []
    for x0, y0, x1, y1 in _rects(p, names):
        (ax, ay), (bx, by) = turn(x0, y0, p.rot), turn(x1, y1, p.rot)
        out.append((p.x + min(ax, bx), p.y + min(ay, by), p.x + max(ax, bx), p.y + max(ay, by)))
    return out


def settle(board, sol, most=0.03):
    """Parts that lie on each other by a hundredth of a millimetre: nothing to the optimiser, a fault to KiCad. They move apart by just that."""
    ps = list(board.parts.values())
    for _ in range(4):
        moved = False
        rects = {p.ref: world_rects(p, names=False) for p in ps}
        for i, p in enumerate(ps):
            for q in ps[i + 1:]:
                for r in rects[p.ref]:
                    for s in rects[q.ref] if p.sides & q.sides else ():
                        ox, oy = min(r[2], s[2]) - max(r[0], s[0]), min(r[3], s[3]) - max(r[1], s[1])
                        free = next((z for z in (q, p) if not z.edge and not z.fixed), None)
                        if ox > 0 and oy > 0 and min(ox, oy) <= most and free:
                            way = 1 if free is q else -1
                            if ox <= oy:
                                free.x = round(free.x + way * (ox + 0.002) * (1 if s[0] + s[2] >= r[0] + r[2] else -1), 4)
                            else:
                                free.y = round(free.y + way * (oy + 0.002) * (1 if s[1] + s[3] >= r[1] + r[3] else -1), 4)
                            sol["parts"][free.ref] = [free.x, free.y, free.rot]
                            rects[free.ref], moved = world_rects(free, names=False), True
                            break
                    else:
                        continue
                    break
        if not moved:
            return


def overlaps(board):
    """Courtyard conflicts of the finished placement, computed apart from the optimiser."""
    ps = [(p, world_rects(p, names=False)) for p in board.parts.values()]          # room for the name of a test point is a wish, not a part
    out = []
    W, H = board.size
    for i, (p, a) in enumerate(ps):
        for q, b in ps[i + 1:]:
            if not p.sides & q.sides:
                continue
            for r in a:
                for s in b:
                    ox, oy = min(r[2], s[2]) - max(r[0], s[0]), min(r[3], s[3]) - max(r[1], s[1])
                    if ox > 0.001 and oy > 0.001:
                        out.append(f"{p.ref} and {q.ref} overlap by {min(ox, oy):.2f} mm")
        at = p.x if p.edge in ("N", "S") else p.y
        if p.edge and p.slide and not p.slide[0] - 0.06 <= at <= p.slide[1] + 0.06:
            out.append(f"{p.ref} ({p.value}) sits at {at:.1f} mm on edge {p.edge}, outside slide={p.slide}")
        if not p.edge and not p.fixed and any(r[0] < 0.3 or r[1] < 0.3 or r[2] > W - 0.3 or r[3] > H - 0.3 for r in a):
            out.append(f"{p.ref} sticks out of the board")
    return list(dict.fromkeys(out))


def pad_xy(p, number):
    """Centres of all pads with this number, on the board."""
    return [(p.x + turn(q.x, q.y, p.rot)[0], p.y + turn(q.x, q.y, p.rot)[1]) for q in p.fp.pads if q.number == number]


def near_report(board):
    """Every 'near' rule with the distance it ended up with."""
    rows = []
    for p in board.parts.values():
        for n in p.near:
            q = board.parts[n.ref]
            d = min(math.dist(a, b) for a in pad_xy(p, board.pin(p, n.pin)) for b in pad_xy(q, _pin_of(board, n)))
            rows.append((p.ref, f"{n.ref}.{_pin_of(board, n)}", d, n.mm, n.why))
    return rows
