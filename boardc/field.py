"""Impedance from a cross-section, by solving Laplace's equation instead of trusting a closed formula.

The stack is drawn on a fine non-uniform grid (dielectric, etched copper, solder mask), solved twice, with and without
dielectric, and Z0 = 1 / (c * sqrt(C * C_air)). Differential mode uses the odd-mode symmetry plane."""
import functools
import math

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve

C0 = 299_792_458.0
E0 = 8.8541878128e-12


def _graded(marks, far, n, grow=1.35):
    """Grid lines that hit every mark, finest beside the marks (where fields are strong), coarse in between and beyond."""
    out = [marks[0]]
    small = min(b - a for a, b in zip(marks, marks[1:])) if len(marks) > 1 else far / 50
    base = max(small / 2, (marks[-1] - marks[0]) / (40 * n))
    for a, b in zip(marks, marks[1:]):
        left, steps, step = b - a, [], base
        while sum(steps) + step < left / 2:       # grow away from both marks, meet in the middle
            steps.append(step)
            step *= grow
        k = left / (2 * sum(steps)) if steps else 1
        cuts = [s * k for s in steps] + [s * k for s in reversed(steps)] if steps else [left / 2, left / 2]
        for c in cuts:
            out.append(out[-1] + c)
        out[-1] = b
    step = base
    while out[-1] < far:
        step *= grow
        out.append(out[-1] + step)
    return np.array(out)


def _capacitance(w, h, t, er, mask, mask_er, gap, coplanar, top, n):
    """C per metre. gap > 0: half of a pair with an electric wall in the middle (odd mode).
    top > 0: a second plane at that height above the foot of the trace (stripline)."""
    etch = min(t / 2, w / 8)          # the top of a trace is narrower than its foot
    x0 = gap / 2 if gap else 0.0      # left edge of copper; a single trace is cut in half by symmetry
    x1 = x0 + (w if gap else w / 2)
    size = max(h, w, t, top)
    mx = {0.0, x0, x1 - etch, x1} | ({x0 + etch} if gap else set())
    if coplanar:
        mx |= {x1 + coplanar, x1 + coplanar + etch}
    my = {0.0, h, h + t} | ({h + top} if top else {h + t + mask, h + mask})
    grow = 1 + 0.35 / n
    xs = _graded(sorted(mx), x1 + 14 * size, n, grow)
    ys = _graded(sorted(my), 0 if top else h + 14 * size, n, grow)
    nx, ny = len(xs), len(ys)
    X, Y = np.meshgrid((xs[1:] + xs[:-1]) / 2, (ys[1:] + ys[:-1]) / 2)
    eps = np.ones_like(X)
    eps[Y < h] = er
    if top:
        eps[:] = er
    elif mask:
        near = (X > x0 - mask) & (X < x1 + mask)
        eps[(Y >= h) & (Y < h + mask) & ~near] = mask_er
        eps[(Y >= h) & (Y < h + t + mask) & near] = mask_er
    dx, dy = np.diff(xs), np.diff(ys)
    tiny = 1e-9
    v, fixed = np.zeros((ny, nx)), np.zeros((ny, nx), bool)
    fixed[0, :] = True
    if top:
        fixed[-1, :] = True
    if gap:
        fixed[:, 0] = True
    for i, y in enumerate(ys):
        if h - tiny <= y <= h + t + tiny:
            s = etch * (y - h) / t
            on = (xs >= x0 + (s if gap else 0) - tiny) & (xs <= x1 - s + tiny)
            v[i, on], fixed[i, on] = 1.0, True
            if coplanar:
                fixed[i, xs >= x1 + coplanar + s - tiny] = True

    def solve(e):
        pad = np.zeros((ny + 1, nx + 1))
        pad[1:-1, 1:-1] = e
        px, py = np.r_[0, dx, 0], np.r_[0, dy, 0]
        gx = (pad[:-1, 1:-1] * py[:-1, None] + pad[1:, 1:-1] * py[1:, None]) / 2 / dx          # between x neighbours
        gy = (pad[1:-1, :-1] * px[None, :-1] + pad[1:-1, 1:] * px[None, 1:]) / 2 / dy[:, None]  # between y neighbours
        idx = np.arange(nx * ny).reshape(ny, nx)
        i = np.r_[idx[:, :-1].ravel(), idx[:-1, :].ravel()]
        j = np.r_[idx[:, 1:].ravel(), idx[1:, :].ravel()]
        g = np.r_[gx.ravel(), gy.ravel()]
        A = coo_matrix((np.r_[-g, -g, g, g], (np.r_[i, j, i, j], np.r_[j, i, i, j])), shape=(nx * ny,) * 2).tocsr()
        f, u = fixed.ravel(), v.ravel().copy()
        u[~f] = spsolve(A[~f][:, ~f].tocsc(), -A[~f][:, f] @ u[f])
        return float(u @ (A @ u)) * E0 * (1 if gap else 2)

    return solve(eps), solve(np.ones_like(eps))


@functools.lru_cache(None)
def line(w, h, t=0.035, er=4.4, mask=0.015, mask_er=3.8, gap=0.0, coplanar=0.0, top=0.0):
    """(impedance in ohm, effective er). With gap, the differential impedance of the pair. Millimetres."""
    z = []
    for n in (1, 2):                  # two grids, extrapolated to zero cell size
        c, c0 = _capacitance(w, h, t, er, 0 if top else mask, mask_er, gap, coplanar, top, n)
        z.append((1 / (C0 * math.sqrt(c * c0)), c / c0))
    zf, ef = 2 * z[1][0] - z[0][0], 2 * z[1][1] - z[0][1]
    return (2 * zf if gap else zf), ef


def width_for(target, h, t=0.035, er=4.4, gap=0.0, lo=0.08, hi=3.0, **kw):
    """Trace width in mm for an impedance, or None when the stackup cannot reach it."""
    z = lambda w: line(round(w, 4), h, t, er, gap=gap, **kw)[0]
    if z(lo) < target or z(hi) > target:
        return None
    for _ in range(9):
        mid = math.sqrt(lo * hi)
        lo, hi = (mid, hi) if z(mid) > target else (lo, mid)
    return round(math.sqrt(lo * hi), 3)


def pair_for(target, h, t=0.035, er=4.4, track=0.1, space=0.1, **kw):
    """(width, gap) for a differential impedance: the tightest gap that still leaves an easy width."""
    for gap in (max(space, 0.127), 0.15, 0.18, 0.2, 0.25, 0.3):
        w = width_for(target, h, t, er, gap=gap, lo=max(track, 0.08), hi=1.2, **kw)
        if w and w >= max(track, 0.125):
            return w, gap
    return None
