"""A layout that the designer draws: positions, pins, tracks, each with a reason. No placer and no router decides anything.

`layout.py` beside `board.py` holds the drawing:

    from boardc import pen

    def draw(p):
        p.step("Place", "USB on the left, because the PC is there")
        p.place(J601=(3.25, 17, 270), U301=(30, 19, 90))
        p.pins("U301", CAN_TX="GPIO11", CAN_RX="GPIO10")
        p.step("USB", "one line from the plug to the chip, no via")
        p.track("CC1", "J601.A5", (8.5, 15.75), "R601.1")

Every build draws it again, so nothing that the designer decided can be lost. `boardc draw` answers in seconds what does not fit, with the place of each
fault, and KiCad stays the judge. What is dull may be left to helpers: `taps` (a via to the plane beside each pad), `stitch` (ground vias on a grid) and
`route` (ordinary wires, found by the router round everything that is drawn already)."""
import math
import runpy

import numpy as np

from . import calc, islands, place, route, rules
from .model import DesignError
from .place import pad_xy, turn
from .route import Track, Via

EPS = 1e-6
STEP = 0.05                      # mm between the points where a track is compared with its surroundings


def _corner(a, b, late):
    """The point where a straight and a diagonal piece meet between a and b. late: the diagonal comes last."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    m = min(abs(dx), abs(dy))
    if m < 1e-4 or abs(abs(dx) - abs(dy)) < 1e-4:
        return None
    sx, sy = math.copysign(m, dx), math.copysign(m, dy)
    return (b[0] - sx, b[1] - sy) if late else (a[0] + sx, a[1] + sy)


def _beside(points, off):
    """A line moved sideways by off, to the right of its direction as seen on the board."""
    P = np.array(points, float)
    d = np.diff(P, axis=0)
    d /= np.linalg.norm(d, axis=1)[:, None]
    n = np.stack([-d[:, 1], d[:, 0]], 1)
    out = [P[0] + n[0] * off]
    for i in range(1, len(d)):
        k = 1 + float(np.dot(n[i - 1], n[i]))
        if k < 0.2:
            raise DesignError(f"a bundle cannot turn that sharply at ({P[i][0]:.2f}, {P[i][1]:.2f})")
        out.append(P[i] + (n[i - 1] + n[i]) * off / k)
    return [tuple(q) for q in [*out, P[-1] + n[-1] * off]]


class Pen:
    def __init__(self, board):
        self.b, self.at, self.why, self.want = board, {}, {}, {}
        self.tracks, self.vias, self.flat = [], [], []                 # flat: supply areas on the inner layer
        self.classes, self._map = None, None
        self.steps = []
        self.lim = board.stack.limits

    # --- telling the story --------------------------------------------------------------------------
    def step(self, title, why=""):
        """What follows belongs together. The titles and reasons are printed in the report."""
        self._close()
        self.steps.append(dict(title=title, why=why, t0=len(self.tracks), v0=len(self.vias)))

    def _close(self):
        if self.steps and "tracks" not in self.steps[-1]:
            s = self.steps[-1]
            s["tracks"], s["vias"] = len(self.tracks) - s.pop("t0"), len(self.vias) - s.pop("v0")

    # --- parts and pins --------------------------------------------------------------------------------
    def place(self, **at):
        """U1=(x, y) or (x, y, rotation), in mm from the top left corner, y down."""
        if self.classes:
            raise DesignError("place every part before the first track: the widths depend on the distances")
        for ref, q in at.items():
            if ref not in self.b.parts:
                raise DesignError(f"layout.py places {ref}, which is not on the board")
            if ref in self.at:
                raise DesignError(f"layout.py places {ref} twice")
            self.at[ref] = (float(q[0]), float(q[1]), float(q[2]) if len(q) > 2 else 0.0)

    def on_edge(self, **at):
        """A connector on the edge that board.py gives it: J1=25 puts its origin 25 mm along that edge. Turned and pushed out as the part asks for."""
        W, H = self.b.size
        for ref, along in at.items():
            q = self.b.parts.get(ref)
            if q is None or not q.edge:
                raise DesignError(f"{ref} has no edge in board.py")
            rot, box = place.edge_rotation(q), q.fp.body
            (ax, ay), (bx, by) = turn(box[0], box[1], rot), turn(box[2], box[3], rot)
            x0, x1, y0, y1 = min(ax, bx), max(ax, bx), min(ay, by), max(ay, by)
            over = place._stick_out(q, rot, (x0, y0, x1, y1))
            x, y = {"N": (along, -over - y0), "S": (along, H + over - y1), "W": (-over - x0, along), "E": (W + over - x1, along)}[q.edge]
            self.place(**{ref: (round(x, 4), round(y, 4), rot)})

    def beside(self, ref, pin, other, dx, dy, rot=0):
        """Put a part so that its pin lies dx, dy from a point or from the pin of a part that is placed: beside("C301", 1, "U301.1", 0, 1.4, 270)."""
        p = self.b.parts[ref]
        num = self.b.pin(p, str(pin))
        q = next(q for q in p.fp.pads if q.number == num)
        x, y = other if not isinstance(other, str) else self._placed(other)
        u, v = turn(q.x, q.y, rot)
        self.place(**{ref: (round(x + dx - u, 4), round(y + dy - v, 4), rot)})

    def _placed(self, name):
        ref, _, pin = name.partition(".")
        if ref not in self.at:
            raise DesignError(f"{ref} has no place yet, so nothing can stand beside it")
        p, (x, y, rot) = self.b.parts[ref], self.at[ref]
        num = pin if any(q.number == pin for q in p.fp.pads) else self.b.pin(p, pin)
        q = next(q for q in p.fp.pads if q.number == num)
        u, v = turn(q.x, q.y, rot)
        return x + u, y + v

    def pins(self, ref, **want):
        """Which pin carries which net, where board.py left it open: pins("U1", LED="PB3", CAN_TX=14)."""
        p = self.b.parts[ref]
        for net, pin in want.items():
            self.want[ref, net] = str(pin) if any(q.number == str(pin) for q in p.sym.pins) else self.b.pin(p, str(pin))

    def _picks(self):
        """One option for every open choice that agrees with pins(), without using a pin or a timer twice."""
        ch = self.b.choices
        lists, open_ = [], []
        for c in ch:
            fit = [o for o in c.options if all(self.want.get((c.ref, n), str(q)) == str(q) for n, q in zip(c.nets, o[0]))]
            told = [n for n in c.nets if (c.ref, n) in self.want]
            if not fit:
                name = {q.number: q.name for q in self.b.parts[c.ref].sym.pins}
                some = "; ".join(" + ".join(name.get(str(q), str(q)) for q in o[0]) for o in c.options[:14])
                raise DesignError(f"{c.name}: no legal way has " + ", ".join(f"{n} on pin {self.want[c.ref, n]}" for n in told) + f". Possible for {', '.join(c.nets)}: {some}" + (" ..." if len(c.options) > 14 else ""))
            if len(told) < len(c.nets) and len(fit) > 1:
                open_.append(c)
            lists.append(fit)
        if open_:
            c = open_[0]
            name = {q.number: q.name for q in self.b.parts[c.ref].sym.pins}
            raise DesignError(f"{len(open_)} choices of pins are still open: " + "; ".join(f"{c.ref}: {', '.join(c.nets)}" for c in open_[:12]) + f". For {', '.join(c.nets)}: "
                              + "; ".join(" + ".join(name.get(str(q), str(q)) for q in o[0]) for o in c.options[:20]))
        order, used, pick = sorted(range(len(ch)), key=lambda i: len(lists[i])), {}, {}
        taken = {}
        before = getattr(self.b, "_before", {})                         # as board.py left them, if pins were given out already
        for p in self.b.parts.values():
            pins, nc = before.get(p.ref, (p.pins, p.nc))
            for num in [*pins, *nc]:
                taken[p.ref, num] = pins.get(num)

        def go(k):
            if k == len(order):
                return True
            i = order[k]
            for o in lists[i]:
                keys = [(ch[i].ref, str(q)) for q in o[0]] + [(ch[i].ref, "res", r) for r in o[1]]
                if any(x in used for x in keys) or any(taken.get((ch[i].ref, str(q))) is not None for q in o[0]):
                    continue
                for x in keys:
                    used[x] = i
                pick[i] = o
                if go(k + 1):
                    return True
                for x in keys:
                    del used[x]
            return False
        if not go(0):
            raise DesignError("these pins cannot be used together: two functions need the same pin or the same timer")
        return [[list(pick[i][0]), list(pick[i][2])] for i in range(len(ch))]

    def ready(self):
        """Everything is placed: from here on there are pads to draw between."""
        if self.classes:
            return
        b = self.b
        for p in b.parts.values():
            if p.fixed and p.ref not in self.at:
                self.at[p.ref] = (*map(float, p.fixed),)[:3]
        lost = [r for r in b.parts if r not in self.at]
        if lost:
            raise DesignError(f"{len(lost)} parts have no place yet: " + ", ".join(f"{r} ({b.parts[r].value})" for r in lost[:30]))
        b.keep = dict(parts={r: list(q) for r, q in self.at.items()}, picks=self._picks(), info={"drawn": True})
        place.apply(b, b.keep)
        self.classes = rules.compile_rules(b, {**{n: True for n in self.b.grounds}, **{n: True for n in self.rails()}})

    def lands(self, net, x, y, margin=0.35):
        """Does a via of this net meet its plane here? The supply area that was drawn last wins, and a pour on the other side counts too."""
        if net in self.b.grounds:
            return not self.b.islands or islands.room(self.b, islands.where(self.b).get(net, 0), x, y) > self.lim["via"] / 2
        top = next((n for n, q in reversed(self.flat) if _within(q, x, y)), None)
        if top == net and not any(n != net and _within(q, x, y, margin) for n, q in self.flat[max(i for i, (n, q) in enumerate(self.flat) if n == net and _within(q, x, y)) + 1:]):
            return any(n == net and _inner(q, x, y, margin) for n, q in self.flat)
        return any(q["net"] == net and q["layer"] != "F.Cu" and _inner(q["points"], x, y, margin) for q in self.b.pours)

    def rails(self):
        """Supplies that have an area on the inner layer."""
        return list(dict.fromkeys(n for n, _ in self.flat))

    # --- where things are ---------------------------------------------------------------------------------
    def pads(self, name, net=None):
        """[(x, y, the narrow side, goes through the board)] for "U1.3", "U1.PA0" or "U1.NET". Several when the name stands for several pads."""
        ref, _, pin = name.partition(".")
        p = self.b.parts.get(ref)
        if p is None:
            raise DesignError(f"no part {ref}")
        pin, _, nth = pin.partition("#")                                # "J1.2#1" is the second pad with this number
        nums = [pin] if any(q.number == pin for q in p.fp.pads) else [k for k, n in p.pins.items() if n == pin] or self.b.pin_numbers(p, pin)
        hit = [(p.x + turn(q.x, q.y, p.rot)[0], p.y + turn(q.x, q.y, p.rot)[1], min(q.w, q.h), q.kind == "thru_hole", q.number) for q in p.fp.pads if q.number in nums]
        if net is not None:
            wrong = [k for k in dict.fromkeys(h[4] for h in hit) if p.pins.get(k) != net]
            if wrong:
                raise DesignError(f"{ref}.{wrong[0]} is on {p.pins.get(wrong[0], 'no net')}, not on {net}")
        return [hit[int(nth)]] if nth else hit

    def xy(self, name, near=None):
        """The middle of a pad, the nearest one if there are several."""
        self.ready()
        hit = self.pads(name)
        return min(hit, key=lambda h: math.dist(h[:2], near) if near else 0)[:2]

    def _points(self, net, pts):
        """Turns what was written into [(x, y, layer change or None, narrow side of the pad or None, through)]."""
        out, last = [], None
        for i, q in enumerate(pts):
            if q in ("/", "-"):
                out.append(q)
                continue
            if isinstance(q, str) and q.endswith(".Cu"):
                out.append(q)
                continue
            if isinstance(q, str) or isinstance(q, tuple) and isinstance(q[0], str):
                name, dx, dy = (q, 0, 0) if isinstance(q, str) else (q[0], q[1], q[2])
                ref = last
                if ref is None:                                      # the first pad: the one nearest to where the wire goes
                    for w in pts[i + 1:]:
                        if isinstance(w, tuple) and not isinstance(w[0], str) and None not in w:
                            ref = w
                            break
                        if isinstance(w, str) and "." in w and not w.endswith(".Cu"):
                            ref = self.pads(w, net)[0][:2]
                            break
                h = min(self.pads(name, net), key=lambda h: math.dist(h[:2], ref) if ref else 0)
                p = (h[0] + dx, h[1] + dy, None if dx or dy else h[2], h[3] and not (dx or dy))
            else:
                if None in q and last is None:
                    raise DesignError(f"{net}: a wire cannot start at {q}")
                p = (last[0] if q[0] is None else float(q[0]), last[1] if q[1] is None else float(q[1]), None, False)
            out.append(p)
            last = p[:2]
        return out

    # --- copper ----------------------------------------------------------------------------------------------
    def width(self, net):
        self.ready()
        if net not in self.b.nets:
            raise DesignError(f"no net {net}")
        return self.classes[self.b.nets[net].cls].width

    def track(self, net, *pts, w=None, layer=None):
        """A wire through these points: "U1.3" (a pad), ("U1.3", dx, dy) (beside a pad), (x, y), (x, None) (same y as before).

        Between two points it runs straight and ends in a diagonal. "/" before a point: the diagonal comes first. "-": one direct line.
        "B.Cu" between points: a via, and on along the bottom. The width comes from the net's class, and a pad that is narrower gets a neck."""
        self.ready()
        full = self.width(net)
        P = self._points(net, pts)
        first = next((q for q in P if isinstance(q, tuple)), None)
        on = layer or self._side(pts[0]) or "F.Cu"
        if on not in self.b.stack.signal:
            raise DesignError(f"{net}: {on} is a plane on {self.b.stack.name}. Tracks go on {', '.join(self.b.stack.signal)}")
        a, how = first, None
        for q in P[1:]:
            if q in ("/", "-"):
                how = q
                continue
            if isinstance(q, str):
                if q not in self.b.stack.signal:
                    raise DesignError(f"{net}: {q} is a plane on {self.b.stack.name}. Tracks go on {', '.join(self.b.stack.signal)}")
                if q != on and not a[3]:                             # the pin of a plug is a via already
                    self._via(net, a[0], a[1], "layer change")
                on = q
                continue
            neck = min((s for s in (a[2], q[2]) if s), default=None)
            wide = w or (full if neck is None or neck >= full else max(self.lim["track"], self.classes[self.b.nets[net].cls].neck if neck < self.classes[self.b.nets[net].cls].neck else round(neck, 3)))
            k = None if how == "-" else _corner(a, q, how != "/")
            for u, v in zip([a[:2], *([k] if k else [])], [*([k] if k else []), q[:2]]):
                if math.dist(u, v) > EPS:
                    self.tracks.append(Track(net, on, round(u[0], 4), round(u[1], 4), round(v[0], 4), round(v[1], 4), wide))
            a, how = q, None
        self._map = None
        return a[:2]

    def _side(self, at):
        """The bottom, for a wire that begins at a pad of a part down there."""
        name = at[0] if isinstance(at, tuple) else at
        p = self.b.parts.get(name.partition(".")[0]) if isinstance(name, str) else None
        return "B.Cu" if p and p.side == "bottom" and p.sides == 2 else ""

    def _via(self, net, x, y, why=""):
        self.vias.append(Via(net, round(x, 4), round(y, 4), self.lim["via"], self.lim["drill"], why))
        self._map = None

    def via(self, net, *pts, why=""):
        self.ready()
        if net not in self.b.nets:
            raise DesignError(f"no net {net}")
        for q in self._points(net, pts):
            self._via(net, q[0], q[1], why)

    def erase(self, net, *what):
        """Take copper of a net away again: all of it, the vias at these points, or the wires between two points: ("F.Cu", (x, y), (x, y)). For what was changed by hand in KiCad."""
        self.ready()
        if net not in self.b.nets:
            raise DesignError(f"no net {net}")
        for q in what:
            if isinstance(q[0], str):                        # a straight line may consist of several pieces
                layer, a, z = q
                on = lambda x, y: math.dist(a, (x, y)) + math.dist((x, y), z) <= math.dist(a, z) + 1e-3
                gone = [t for t in self.tracks if t.net == net and t.layer == layer and on(t.x0, t.y0) and on(t.x1, t.y1)]
                self.tracks = [t for t in self.tracks if t not in gone]
            else:
                gone = [v for v in self.vias if v.net == net and math.dist((v.x, v.y), q) < 0.006]
                self.vias = [v for v in self.vias if v not in gone]
            if not gone:
                raise DesignError(f"{net}: nothing to erase at {q}. Has the drawing changed since?")
        if not what:
            self.tracks, self.vias = [t for t in self.tracks if t.net != net], [v for v in self.vias if v.net != net]
        self._map = None

    def tap(self, net, pad, dx, dy, *more, w=None):
        """From a pad to a via beside it, and so into the plane. More pairs of dx, dy: more vias, for more current."""
        for x, y in [(dx, dy), *more]:
            self.track(net, pad, "-", (pad, x, y), w=w)
            self.via(net, (pad, x, y), why="into the plane")

    def lines(self, wires, *mid, pitch=None, w=None, layer="F.Cu"):
        """Several wires side by side: lines([("SD3", "U1.51", "U4.7"), ("CLK", "U1.52", "U4.6")], (x, y), (x, y)).

        mid is the middle of the bundle. The first wire runs on its right side as seen in its direction, the last one on its left. Every end is joined to its pad."""
        self.ready()
        n = len(wires)
        wide = w or max(self.width(net) for net, *_ in wires)
        pitch = pitch or wide + 0.16
        spine = [mid[0]]
        for q in mid[1:]:
            q = tuple(spine[-1][i] if v is None else float(v) for i, v in enumerate(q))
            k = _corner(spine[-1], q, True)
            spine += [k, q] if k else [q]
        for i, (net, a, z) in enumerate(wires):
            lane = _beside(spine, ((n - 1) / 2 - i) * pitch)
            for u, v in zip(lane, lane[1:]):
                self.tracks.append(Track(net, layer, *(round(c, 4) for c in (*u, *v)), wide))
            if a:
                self.track(net, a, lane[0], w=min(wide, self.pads(a, net)[0][2]) if isinstance(a, str) else wide, layer=layer)
            if z:
                self.track(net, lane[-1], "/", z, w=min(wide, self.pads(z, net)[0][2]) if isinstance(z, str) else wide, layer=layer)
        self._map = None

    def pair(self, plus, minus, start, end, *mid, layer="F.Cu"):
        """A differential pair. start and end: (pad of plus, pad of minus). mid: the middle line. Width and gap come from the impedance."""
        self.ready()
        c = self.classes[self.b.nets[plus].cls]
        gap = c.gap or 0.2
        a = [np.array(self.xy(q, mid[0])) for q in start]
        d = np.subtract(mid[1], mid[0]).astype(float)
        side = float(np.dot(a[0] - a[1], [-d[1], d[0]]))                 # is plus on the right as seen in the direction of the line?
        wires = [(plus, start[0], end[0]), (minus, start[1], end[1])]
        self.lines(wires if side > 0 else wires[::-1], *mid, pitch=c.width + gap, w=c.width, layer=layer)

    def area(self, net, layer, *pts, name=None):
        """Copper that fills a polygon, or a rectangle given by two corners. On the inner supply layer it is the plane of this net."""
        if len(pts) == 2:
            (x0, y0), (x1, y1) = pts
            pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        if net not in self.b.nets:
            raise DesignError(f"no net {net}")
        if layer == "power":
            layer = self.b.stack.power
            if not layer:
                raise DesignError(f"{self.b.stack.name} has no inner layer for supplies")
        if layer == self.b.stack.power:
            if self.classes:
                raise DesignError(f"give {net} its inner area before the first track: its taps get narrower then")
            self.flat.append((net, list(pts)))
        else:
            self.b.pours.append(dict(net=net, layer=layer, points=list(pts), name=name or f"{net} {len(self.b.pours) + 1}"))
        self._map = None

    def plane(self, net, *pts):
        """The whole inner supply layer for this net, or the part of it inside a polygon or between two corners. The area drawn last wins."""
        W, H = self.b.size
        self.area(net, "power", *(pts or [(0, 0), (W, H)]))

    # --- helpers for dull work ------------------------------------------------------------------------------------
    def map(self):
        if self._map is None:
            self._map = Map(self)
        return self._map

    def cool(self, ref, nx=0, ny=0, pitch=0.0):
        """Vias through the cooling pad of a chip: three by three, or as many as a small pad has room for."""
        self.ready()
        p = self.b.parts[ref]
        q = max((q for q in p.fp.pads if route.cooling_pad(p, q) and q.number), key=lambda q: q.w * q.h, default=None)
        if q is None:
            raise DesignError(f"{ref} has no cooling pad")
        w, h = (q.w, q.h) if round(q.angle / 90) % 2 == 0 else (q.h, q.w)
        least = max(self.lim["drill"] + self.lim["hole_hole"], self.lim["via"]) + 0.05
        fit = lambda n, side: n or max(1, min(3, 1 + int((side - self.lim["via"]) / least + 1e-6)))
        nx, ny = fit(nx, w), fit(ny, h)
        gap = lambda n, side: pitch or min(1.05, (side - self.lim["via"]) / max(1, n - 1))
        for i in range(nx):
            for j in range(ny):
                u, v = turn(q.x + (i - (nx - 1) / 2) * gap(nx, w), q.y + (j - (ny - 1) / 2) * gap(ny, h), p.rot)
                self._via(p.pins[q.number], p.x + u, p.y + v, "cools the chip")

    def taps(self, *nets, reach=2.6):
        """A via into the plane beside every pad of these nets that has none yet. Returns the pads where no room was left."""
        self.ready()
        lost = []
        for net in nets:
            n = self.b.nets[net]
            for p, num, x, y, w, h, ang, rr, on in self._smd(net):
                have = self._vias_of(net, x, y, w, h, ang, on)
                amps = p.draws.get(net, 0.0) if n.kind != "ground" else 0.0
                if n.source and p.ref == n.source[0]:
                    amps = max(amps, n.amps)
                if n.kind == "ground" and (p.watts > 0.2 or p.ref[0] in "DJ" and min(w, h) > 1.4):
                    amps = 1.0
                need = min(6, calc.vias_for(max(amps, 0.05) * 1.3, self.lim["drill"], max(n.dT, 10)))
                for _ in range(max(0, need - have)):
                    spot = self._spot(net, x, y, w, h, ang, reach, on)
                    if spot is None:
                        if have == 0:
                            lost.append(f"{p.ref}.{num}")
                        break
                    neck = min(max(self.width(net), 0.3), min(w, h), 1.0)
                    self.tracks.append(Track(net, on, round(x, 4), round(y, 4), *spot, neck))
                    self._via(net, *spot, "into the plane")
                    have += 1
        return lost

    def _smd(self, net):
        for p, num in self.b.on(net):
            for q in p.fp.pads:
                if q.number == num and q.kind == "smd" and {"F.Cu", "B.Cu"} & set(q.layers) and not route.cooling_pad(p, q) and not any(o.number == num and o.kind == "thru_hole" for o in p.fp.pads):
                    u, v = turn(q.x, q.y, p.rot)
                    yield p, num, p.x + u, p.y + v, q.w, q.h, math.radians(q.angle + p.rot), q.rr, "F.Cu" if "F.Cu" in q.layers else "B.Cu"

    def _vias_of(self, net, x, y, w, h, ang, on="F.Cu"):
        """Vias that this pad reaches along its own wires, without passing another pad."""
        inside = lambda a, b: abs((a - x) * math.cos(ang) - (b - y) * math.sin(ang)) <= w / 2 + 0.02 and abs((a - x) * math.sin(ang) + (b - y) * math.cos(ang)) <= h / 2 + 0.02
        mine = [t for t in self.tracks if t.net == net and t.layer == on]
        seen, front = set(), []
        for i, t in enumerate(mine):
            if inside(t.x0, t.y0) or inside(t.x1, t.y1):
                seen.add(i)
                front.append(i)
        for q in self.b.pours:                                       # a pad in a pour has the vias of the pour
            if q["net"] == net and q["layer"] == on and _within(q["points"], x, y):
                near = sum(1 for v in self.vias if v.net == net and _within(q["points"], v.x, v.y))
                if near:
                    return near
        n = 0
        ends = [(x, y)]
        length = 0.0
        while front:
            t = mine[front.pop()]
            length += math.dist((t.x0, t.y0), (t.x1, t.y1))
            ends += [(t.x0, t.y0), (t.x1, t.y1)]
            if length > 5:
                break
            for i, s in enumerate(mine):
                if i not in seen and any(math.dist(a, b) < 0.03 for a in ((t.x0, t.y0), (t.x1, t.y1)) for b in ((s.x0, s.y0), (s.x1, s.y1))):
                    seen.add(i)
                    front.append(i)
        for v in self.vias:
            if v.net == net and (inside(v.x, v.y) or any(math.dist((v.x, v.y), e) < 0.2 for e in ends)):
                n += 1
        return n

    def _spot(self, net, x, y, w, h, ang, reach, on="F.Cu"):
        r = self.lim["via"] / 2
        best = None
        for k in range(24):
            a = k * math.pi / 12
            c, s = math.cos(a), math.sin(a)
            lx, ly = abs(c * math.cos(ang) - s * math.sin(ang)), abs(c * math.sin(ang) + s * math.cos(ang))
            edge = min(w / 2 / lx if lx > 1e-6 else 1e9, h / 2 / ly if ly > 1e-6 else 1e9)
            for far in np.arange(edge + r + 0.12, edge + reach, 0.1):
                u, v = round(x + far * c, 3), round(y + far * s, 3)
                if best and far >= best[0]:
                    break
                if self.lands(net, u, v) and self.map().via_fits(net, u, v) and self.map().line_fits(net, on, x, y, u, v, min(max(self.width(net), 0.3), min(w, h), 1.0)):
                    best = (far, u, v)
                    break
        return best[1:] if best else None

    def stitch(self, pitch=5.0, net="GND"):
        """Ground vias on a loose grid, and one beside every place where a fast signal changes its layer."""
        self.ready()
        W, H = self.b.size
        n = 0
        fast = [v for v in self.vias if self.b.nets[v.net].edge_ns and self.b.nets[v.net].kind not in ("ground", "power", "switch")]
        for v in fast:
            ring = sorted(((d, v.x + d * math.cos(a), v.y + d * math.sin(a)) for d in np.arange(0.8, 2.8, 0.2) for a in np.arange(0, 2 * math.pi, math.pi / 8)), key=lambda q: q[0])
            if any(o.net == net and math.dist((o.x, o.y), (v.x, v.y)) < 1.5 for o in self.vias):
                continue
            hit = next(((x, y) for _, x, y in ring if self.map().via_fits(net, x, y)), None)
            if hit:
                self._via(net, *hit, "return path beside a signal via")
                n += 1
        for j in range(int(H / pitch) + 1):
            for i in range(int(W / pitch) + 1):
                c = sorted((math.hypot(dx, dy), 1 + i * pitch + dx, 1 + j * pitch + dy) for dx in (-1.2, -.6, 0, .6, 1.2) for dy in (-1.2, -.6, 0, .6, 1.2))
                hit = next(((x, y) for _, x, y in c if self.map().via_fits(net, x, y, alone=0.95)), None)
                if hit:
                    self._via(net, *hit, "stitching")
                    n += 1
        return n

    def route(self, *nets, log=print, budget=60):
        """Ordinary wires that the designer leaves to the router. It goes round everything that is drawn already and moves none of it. Returns the nets that stay open."""
        self.ready()
        b = self.b
        for n in nets:
            if n not in b.nets:
                raise DesignError(f"no net {n}")
            if any(t.net == n for t in self.tracks):
                raise DesignError(f"{n} is partly drawn already. The router takes whole nets only")
        left = Helper(self, nets).go(log, budget)
        self._map = None
        return left

    # --- the finished drawing ---------------------------------------------------------------------------------------
    def finish(self):
        self.ready()
        self._close()
        b = self.b
        b.story = self.steps
        b.routing = dict(tracks=self.tracks, vias=self.vias, classes=self.classes, masks={}, flat=self.flat, plane_width={}, open=len(self.opens()))
        return b.keep

    def faults(self):
        """What does not fit, with its place: (kind, text, x, y). Exact for tracks, vias and pads. KiCad has the last word."""
        self.ready()
        out = [("overlap", t, None, None) for t in place.overlaps(self.b)] + [("gap", t, None, None) for t in islands.astray(self.b)]
        out += self.map().clashes()
        out += self.map().loose()
        out += self.opens()
        for a, z, d, m, why in place.near_report(self.b):
            if d > m * 1.35:
                x, y = pad_xy(self.b.parts[a], next(iter(self.b.parts[a].pins)))[0]
                out.append(("far", f"{a} is {d:.1f} mm from {z}, wanted {m:g}{': ' + why if why else ''}", x, y))
        for n in self.b.nets.values():
            if n.max_mm:
                L = sum(math.dist((t.x0, t.y0), (t.x1, t.y1)) for t in self.tracks if t.net == n.name)
                if L > n.max_mm:
                    out.append(("long", f"{n.name} is {L:.0f} mm long, at most {n.max_mm:g}", None, None))
        return out

    def opens(self):
        return self.map().opens()


class Map:
    """All copper as arrays, for quick questions about distances."""

    def __init__(self, pen):
        self.pen, b = pen, pen.b
        self.clr = pen.lim["clearance"] + 0.005                      # what pcb.project() asks of KiCad
        self.close = {(n.name, n.mate): min(pen.classes[n.cls].gap, pen.lim["clearance"]) for n in b.nets.values() if n.mate and n.cls and pen.classes[n.cls].gap}
        self.sig = b.stack.signal
        rows, self.names = [], []
        for p in b.parts.values():
            for q in p.fp.pads:
                through = q.kind in ("thru_hole", "np_thru_hole")
                if not through and not any(l.endswith(".Cu") for l in q.layers):
                    continue
                u, v = turn(q.x, q.y, p.rot)
                a = math.radians(q.angle + p.rot)
                rr = min(q.w, q.h) / 2 if q.shape in ("circle", "oval") else q.rr * min(q.w, q.h) if q.shape == "roundrect" else 0.0
                on = (1 if through or "F.Cu" in q.layers or "*.Cu" in q.layers else 0) | (2 if through or "B.Cu" in q.layers or "*.Cu" in q.layers else 0) | (4 if through else 0)
                hole = max(q.drill, q.drill_h) / 2 if through else 0.0
                w, h = (2 * hole, 2 * hole) if q.kind == "np_thru_hole" else (q.w, q.h)
                rows.append((p.x + u, p.y + v, w / 2, h / 2, math.cos(a), math.sin(a), hole if q.kind == "np_thru_hole" else rr, hole, on, pen.lim["hole_copper"] if q.kind == "np_thru_hole" else 0.0))
                self.names.append((p.ref, q.number, p.pins.get(q.number, "")))
        self.pad = np.array(rows, float).reshape(-1, 10)
        self.pad_net = np.array([n[2] or f"~{i}" for i, n in enumerate(self.names)])
        self.shell = [(p, *p.metal) for p in b.parts.values() if p.metal]
        T, V = pen.tracks, pen.vias
        self.seg = np.array([(t.x0, t.y0, t.x1, t.y1, t.w / 2, self.bit(t.layer)) for t in T], float).reshape(-1, 6)
        self.seg_net = np.array([t.net for t in T]) if T else np.array([], str)
        self.hole = np.array([(v.x, v.y, v.d / 2, v.drill / 2) for v in V], float).reshape(-1, 4)
        self.hole_net = np.array([v.net for v in V]) if V else np.array([], str)

    def bit(self, layer):
        return 1 if layer == "F.Cu" else 2 if layer == "B.Cu" else 4

    # distances from points (N, 2) to all pads, all tracks, all vias: arrays (N, M)
    def to_pads(self, P, sel):
        q = self.pad[sel]
        dx, dy = P[:, None, 0] - q[None, :, 0], P[:, None, 1] - q[None, :, 1]
        lx, ly = np.abs(dx * q[:, 4] - dy * q[:, 5]), np.abs(dx * q[:, 5] + dy * q[:, 4])
        ax, ay = lx - (q[:, 2] - q[:, 6]), ly - (q[:, 3] - q[:, 6])
        return np.hypot(np.maximum(ax, 0), np.maximum(ay, 0)) + np.minimum(np.maximum(ax, ay), 0) - q[:, 6]

    def to_segs(self, P, sel):
        s = self.seg[sel]
        d = s[:, 2:4] - s[:, 0:2]
        L = np.maximum((d ** 2).sum(1), 1e-12)
        t = np.clip(((P[:, None, 0] - s[None, :, 0]) * d[:, 0] + (P[:, None, 1] - s[None, :, 1]) * d[:, 1]) / L, 0, 1)
        return np.hypot(P[:, None, 0] - s[None, :, 0] - t * d[:, 0], P[:, None, 1] - s[None, :, 1] - t * d[:, 1]) - s[:, 4]

    def _room(self, net, P, r, bits, via):
        """Is there clearance round these points for copper of radius r?"""
        c = self.clr
        on = (self.pad[:, 8].astype(int) & bits) > 0
        near = on & (self.pad_net != net) & (np.abs(self.pad[:, 0] - P[:, 0].mean()) < np.ptp(P[:, 0]) / 2 + r + self.pad[:, 2:4].max(1) * 1.5 + 0.5) & (np.abs(self.pad[:, 1] - P[:, 1].mean()) < np.ptp(P[:, 1]) / 2 + r + self.pad[:, 2:4].max(1) * 1.5 + 0.5)
        if near.any() and (self.to_pads(P, near) - r - np.maximum(c, self.pad[near][:, 9]) < 0).any():
            return False
        if len(self.seg):
            sel = ((self.seg[:, 5].astype(int) & bits) > 0) & (self.seg_net != net)
            if sel.any() and (self.to_segs(P, sel) < r + c).any():
                return False
        if len(self.hole):
            sel = self.hole_net != net
            if sel.any() and (np.hypot(P[:, None, 0] - self.hole[sel][:, 0], P[:, None, 1] - self.hole[sel][:, 1]) < r + self.hole[sel][:, 2] + c).any():
                return False
        return True

    def _edge(self, x, y, r):
        W, H = self.pen.b.size
        e, rc = self.pen.lim["edge"] + r, self.pen.b.corner
        if not (e <= x <= W - e and e <= y <= H - e):
            return False
        dx, dy = max(rc - x, x - (W - rc), 0), max(rc - y, y - (H - rc), 0)
        return math.hypot(dx, dy) <= rc - e or not (dx and dy)

    def _shell(self, net, P, r):
        """Solder mask is no insulation: only ground may pass under the metal of a plug."""
        if net == "GND":
            return True
        for p, x0, y0, x1, y1 in self.shell:
            a = math.radians(p.rot)
            dx, dy = P[:, 0] - p.x, P[:, 1] - p.y
            lx, ly = dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a)
            if ((lx > x0 - r) & (lx < x1 + r) & (ly > y0 - r) & (ly < y1 + r)).any():
                return False
        return True

    def via_fits(self, net, x, y, alone=0.0):
        lim, P = self.pen.lim, np.array([[x, y]])
        r = lim["via"] / 2
        if not self._edge(x, y, r) or not self._shell(net, P, r):
            return False
        d = np.hypot(self.pad[:, 0] - x, self.pad[:, 1] - y)
        close = d < self.pad[:, 2:4].max(1) * 1.5 + 1.5
        if close.any():
            gap = self.to_pads(P, close)[0]
            q = self.pad[close]
            if ((q[:, 7] > 0) & (d[close] < q[:, 7] + lim["drill"] / 2 + lim["hole_hole"] + 0.01)).any():
                return False
            if (gap < r + 0.05).any():                               # in or against a pad, also its own: the solder would run into the hole
                return False
        if len(self.hole) and (np.hypot(self.hole[:, 0] - x, self.hole[:, 1] - y) < max(alone, lim["drill"] / 2 + lim["hole_hole"] + 0.01 + lim["drill"] / 2)).any():
            return False
        for q in self.pen.b.pours:
            if q["net"] != net and _within(q["points"], x, y, r + 0.2):
                return False
        return self._room(net, P, r, 7, True) and self._keep(P, r, True)

    def line_fits(self, net, layer, x0, y0, x1, y1, w):
        n = max(2, int(math.dist((x0, y0), (x1, y1)) / STEP) + 1)
        P = np.stack([np.linspace(x0, x1, n), np.linspace(y0, y1, n)], 1)
        return self._room(net, P, w / 2, self.bit(layer), False) and (layer != "F.Cu" or self._shell(net, P, w / 2)) and self._keep(P, w / 2, False)

    def _keep(self, P, r, via):
        for p in self.pen.b.parts.values():
            for poly, sides, bans in p.fp.keepouts:
                if ("vias" if via else "tracks") in bans:
                    pts = [(p.x + turn(*c, p.rot)[0], p.y + turn(*c, p.rot)[1]) for c in poly]
                    if any(_within(pts, x, y, r) for x, y in P):
                        return False
        return True

    # --- what is wrong ------------------------------------------------------------------------------------------------
    def clashes(self):
        out, seen, c, lim = [], set(), self.clr, self.pen.lim

        def tell(a, b, gap, x, y, need=c):
            key = tuple(sorted((a, b)))
            if key not in seen:
                seen.add(key)
                out.append(("short" if gap <= 0 else "gap", f"{a} and {b}: " + (f"touch, {-gap:.2f} mm deep" if gap <= 0 else f"{gap:.3f} mm apart, {need:.3g} needed"), float(x), float(y)))
        pad = lambda i: f"{self.names[i][0]}.{self.names[i][1]}" + (f" ({self.names[i][2]})" if self.names[i][2] else "")
        for i, t in enumerate(self.pen.tracks):
            n = max(2, int(math.dist((t.x0, t.y0), (t.x1, t.y1)) / STEP) + 1)
            P = np.stack([np.linspace(t.x0, t.x1, n), np.linspace(t.y0, t.y1, n)], 1)
            bits, r = self.bit(t.layer), t.w / 2
            x0, x1, y0, y1 = min(t.x0, t.x1) - 1, max(t.x0, t.x1) + 1, min(t.y0, t.y1) - 1, max(t.y0, t.y1) + 1
            sel = np.nonzero(((self.pad[:, 8].astype(int) & bits) > 0) & (self.pad_net != t.net) & (self.pad[:, 0] + self.pad[:, 2:4].max(1) > x0) & (self.pad[:, 0] - self.pad[:, 2:4].max(1) < x1)
                             & (self.pad[:, 1] + self.pad[:, 2:4].max(1) > y0) & (self.pad[:, 1] - self.pad[:, 2:4].max(1) < y1))[0]
            if len(sel):
                D = self.to_pads(P, sel) - r
                need = np.maximum([self.close.get((t.net, o), c) for o in self.pad_net[sel]], self.pad[sel][:, 9])
                for k in np.nonzero((D < need - 1e-4).any(0))[0]:
                    m = int(D[:, k].argmin())
                    tell(f"{t.net} {t.layer[0]}", pad(sel[k]), D[m, k], *P[m], need[k])
            near = lambda S: (np.maximum(S[:, 0], S[:, 2]) > x0) & (np.minimum(S[:, 0], S[:, 2]) < x1) & (np.maximum(S[:, 1], S[:, 3]) > y0) & (np.minimum(S[:, 1], S[:, 3]) < y1)
            sel = np.nonzero(((self.seg[:, 5].astype(int) & bits) > 0) & (self.seg_net != t.net) & near(self.seg))[0]
            sel = sel[sel > i]
            if len(sel):
                D = self.to_segs(P, sel) - r
                need = np.array([self.close.get((t.net, o), c) for o in self.seg_net[sel]])
                for k in np.nonzero((D < need - 1e-3).any(0))[0]:
                    m = int(D[:, k].argmin())
                    tell(f"{t.net} {t.layer[0]}", f"{self.seg_net[sel[k]]} {t.layer[0]}", D[m, k], *P[m], need[k])
            if t.layer == "F.Cu" and not self._shell(t.net, P, r):
                tell(f"{t.net} F", "the metal shell of a plug", 0.0, *P[0])
            if not self._keep(P, r, False):
                tell(f"{t.net} {t.layer[0]}", "an area that a footprint keeps free", 0.0, *P[0])
            for x, y in (P[0], P[-1]):
                if not self._edge(x, y, r):
                    tell(f"{t.net} {t.layer[0]}", "the edge of the board", 0.0, x, y)
        for i, v in enumerate(self.pen.vias):
            P = np.array([[v.x, v.y]])
            sel = np.nonzero(self.pad_net != v.net)[0]
            D = self.to_pads(P, sel)[0] - v.d / 2
            for k in np.nonzero(D < np.maximum(c, self.pad[sel][:, 9]) - 1e-6)[0]:
                tell(f"via {v.net}", pad(sel[k]), D[k], v.x, v.y)
            d = np.hypot(self.pad[:, 0] - v.x, self.pad[:, 1] - v.y) - self.pad[:, 7] - v.drill / 2
            for k in np.nonzero((self.pad[:, 7] > 0) & (d < lim["hole_hole"]))[0]:
                tell(f"via {v.net}", f"hole of {pad(k)}", d[k], v.x, v.y)
            if len(self.seg):
                sel = np.nonzero(self.seg_net != v.net)[0]
                D = self.to_segs(P, sel)[0] - v.d / 2
                for k in np.nonzero(D < c - 1e-3)[0]:
                    tell(f"via {v.net}", f"{self.seg_net[sel[k]]} {'FB I'[int(self.seg[sel[k], 5]) - 1]}", D[k], v.x, v.y)
            for k in range(i + 1, len(self.pen.vias)):
                o = self.pen.vias[k]
                if abs(o.x - v.x) < 1 and abs(o.y - v.y) < 1:
                    far = math.dist((o.x, o.y), (v.x, v.y))
                    if far < (v.drill + o.drill) / 2 + lim["hole_hole"] - 1e-6:
                        tell(f"via {v.net}", f"hole of via {o.net}", far - (v.drill + o.drill) / 2, v.x, v.y)
                    elif o.net != v.net and far < (v.d + o.d) / 2 + c - 1e-6:
                        tell(f"via {v.net}", f"via {o.net}", far - (v.d + o.d) / 2, v.x, v.y)
            if not self.pen.b.stack.filled:
                D = self.to_pads(P, np.nonzero(self.pad_net == v.net)[0])[0]
                own = self.pad[self.pad_net == v.net]
                idx = np.nonzero(self.pad_net == v.net)[0]
                for k in np.nonzero((D < 0) & (own[:, 7] == 0) & (own[:, 2:4].min(1) < 1.0))[0]:
                    ref, num, _ = self.names[idx[k]]
                    p = self.pen.b.parts[ref]
                    if not any(route.cooling_pad(p, q) and q.number == num for q in p.fp.pads):
                        tell(f"via {v.net}", f"its own pad {ref}.{num}: the solder would run into the hole", 0.0, v.x, v.y)
        return out

    def loose(self):
        """Wires that end in nothing."""
        out = []
        for i, t in enumerate(self.pen.tracks):
            mine = np.nonzero((self.seg_net == t.net) & (self.seg[:, 5].astype(int) == self.bit(t.layer)))[0]
            mine = mine[mine != i]
            pads = np.nonzero((self.pad_net == t.net) & ((self.pad[:, 8].astype(int) & self.bit(t.layer)) > 0))[0]
            vias = np.nonzero(self.hole_net == t.net)[0] if len(self.hole) else []
            for x, y in ((t.x0, t.y0), (t.x1, t.y1)):
                P = np.array([[x, y]])
                if (len(mine) and (self.to_segs(P, mine) <= 0.002).any() or len(pads) and (self.to_pads(P, pads) <= 0.002).any()
                        or len(vias) and (np.hypot(self.hole[vias][:, 0] - x, self.hole[vias][:, 1] - y) <= self.hole[vias][:, 2]).any()
                        or any(q["net"] == t.net and q["layer"] == t.layer and _within(q["points"], x, y) for q in self.pen.b.pours)):
                    continue
                out.append(("loose", f"{t.net} {t.layer[0]} ends in nothing", x, y))
        return out

    def opens(self):
        """Pads of a net that no copper joins: ("open", text, x, y). A supply area joins what lies in it, the ground pour joins every ground pad on the outer layers."""
        out, pen = [], self.pen
        flat = {n for n, _ in pen.flat}
        for net in pen.b.nets.values():
            idx = np.nonzero(self.pad_net == net.name)[0]
            if len(idx) < 2 or net.kind == "ground" and len(pen.b.layers) > 2 and not len(idx):
                continue
            T = [t for t in pen.tracks if t.net == net.name]
            V = [v for v in pen.vias if v.net == net.name]
            items = [("pad", i) for i in idx] + [("seg", t) for t in T] + [("via", v) for v in V]
            root = list(range(len(items) + 1))                       # the last one is the plane

            def find(i):
                while root[i] != i:
                    root[i] = root[root[i]]
                    i = root[i]
                return i
            join = lambda i, j: root.__setitem__(find(i), find(j))
            P0 = len(idx)
            for k, t in enumerate(T):
                E = np.linspace((t.x0, t.y0), (t.x1, t.y1), max(2, int(math.dist((t.x0, t.y0), (t.x1, t.y1)) / 0.15) + 1))          # a wire may also run through a pad
                on = (self.pad[idx][:, 8].astype(int) & self.bit(t.layer)) > 0
                for m in np.nonzero(on & (self.to_pads(E, idx) < t.w / 2 - 0.01).any(0))[0]:
                    join(m, P0 + k)
                for j in range(k + 1, len(T)):
                    s = T[j]
                    if s.layer == t.layer and route._seg_gap(t.x0, t.y0, t.x1, t.y1, s.x0, s.y0, s.x1, s.y1) < (t.w + s.w) / 2 - 0.01:
                        join(P0 + k, P0 + j)
            for k, v in enumerate(V):
                me = P0 + len(T) + k
                for j, t in enumerate(T):
                    if route._seg_gap(t.x0, t.y0, t.x1, t.y1, v.x, v.y, v.x, v.y) < (t.w + v.d) / 2 - 0.01:
                        join(me, P0 + j)
                for m in np.nonzero(self.to_pads(np.array([[v.x, v.y]]), idx)[0] < v.d / 2 - 0.01)[0]:
                    join(me, m)
                if net.kind == "ground" or net.name in flat and next((n for n, q in reversed(pen.flat) if _within(q, v.x, v.y)), None) == net.name:
                    join(me, len(items))
            for k, i in enumerate(idx):
                x, y, hole = self.pad[i][0], self.pad[i][1], self.pad[i][7]
                if net.kind == "ground" or hole and next((n for n, q in reversed(pen.flat) if _within(q, x, y)), None) == net.name:
                    join(k, len(items))
            for q in pen.b.pours:
                if q["net"] == net.name:
                    inside = [k for k, i in enumerate(idx) if int(self.pad[i][8]) & self.bit(q["layer"]) and _within(q["points"], self.pad[i][0], self.pad[i][1])]
                    inside += [P0 + len(T) + k for k, v in enumerate(V) if _within(q["points"], v.x, v.y)]
                    inside += [P0 + k for k, t in enumerate(T) if t.layer == q["layer"] and (_within(q["points"], t.x0, t.y0) or _within(q["points"], t.x1, t.y1))]
                    for k in inside[1:]:
                        join(inside[0], k)
            groups = {}
            for k in range(len(idx)):
                groups.setdefault(find(k), []).append(idx[k])
            if len(groups) > 1:
                big = max(groups.values(), key=len)
                for g in groups.values():
                    if g is not big:
                        i = g[0]
                        out.append(("open", f"{net.name}: {', '.join(f'{self.names[k][0]}.{self.names[k][1]}' for k in g[:5])} not joined to {self.names[big[0]][0]}.{self.names[big[0]][1]}" + (f" and {len(big) - 1} more" if len(big) > 1 else ""), self.pad[i][0], self.pad[i][1]))
        return out


def _within(poly, x, y, grow=0.0):
    ins, near = False, 1e9
    for (ax, ay), (bx, by) in zip(poly, [*poly[1:], poly[0]]):
        if (ay > y) != (by > y) and x < (y - ay) * (bx - ax) / (by - ay) + ax:
            ins = not ins
        if grow:
            dx, dy = bx - ax, by - ay
            t = min(1, max(0, ((x - ax) * dx + (y - ay) * dy) / max(dx * dx + dy * dy, 1e-12)))
            near = min(near, math.hypot(x - ax - t * dx, y - ay - t * dy))
    return ins or near < grow


def _inner(poly, x, y, margin):
    """Inside, and not closer to the outline than margin."""
    return _within(poly, x, y) and min(
        math.hypot(x - ax - t * (bx - ax), y - ay - t * (by - ay)) for (ax, ay), (bx, by) in zip(poly, [*poly[1:], poly[0]])
        for t in [min(1, max(0, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / max((bx - ax) ** 2 + (by - ay) ** 2, 1e-12)))]) >= margin


class Helper(route.Router):
    """The router for a few nets, with the designer's copper as walls."""

    def __init__(self, pen, nets):
        self.pen, self.todo = pen, set(nets)
        super().__init__(pen.b, pen.classes, {})
        side = {"F.Cu": 0, "B.Cu": 1}
        G = route.G
        for t in pen.tracks:
            if t.layer in side:
                L = math.dist((t.x0, t.y0), (t.x1, t.y1))
                route._stamp_pad(self.blk, self.hs, side[t.layer], (t.x0 + t.x1) / 2, (t.y0 + t.y1) / 2, L + t.w, t.w, t.w / 2, math.atan2(-(t.y1 - t.y0), t.x1 - t.x0), self.clr, -1, self.ny, self.nx)
        for v in pen.vias:
            for l in (0, 1):
                route._stamp_pad(self.blk, self.hs, l, v.x, v.y, v.d, v.d, v.d / 2, 0.0, self.clr, -1, self.ny, self.nx)
            self._disc_rect(v.x, v.y, v.d, v.d, 0.0, max(0.0, v.drill + pen.lim["hole_hole"] + 0.02 - v.d / 2))
        for q in pen.b.pours:
            if q["layer"] in side:
                on = self._inside(q)
                part = self.blk[:, side[q["layer"]]]
                part[:, on] = np.where(part[:, on] == 0, self.code[q["net"]], part[:, on]) if q["net"] in self.todo else -1          # its own area is open to a net, and shut for all others

    def _inside(self, q):
        from PIL import Image, ImageDraw
        im = Image.new("1", (self.nx, self.ny))
        ImageDraw.Draw(im).polygon([(x / route.G, y / route.G) for x, y in q["points"]], fill=1, outline=1)
        return np.array(im)

    def _wires(self):
        super()._wires()
        self.wires = [w for w in self.wires if set(w["net"].split("/")) & self.todo]
        for w in self.wires:
            if w["kind"] == "net":
                self._joined(w)

    def _joined(self, w):
        """Pads that an area joins already are one pad for the router, and may be reached anywhere on them."""
        mine = [(q, self._inside(q)) for q in self.pen.b.pours if q["net"] == w["net"] and q["layer"] in ("F.Cu", "B.Cu")]
        if not mine:
            return
        sheet = list(range(len(mine)))                       # areas that touch, or that a via joins, are one

        def find(i):
            while sheet[i] != i:
                i = sheet[i]
            return i
        holes = [self.cell(v.x, v.y) for v in self.pen.vias if v.net == w["net"]] + [self.cell(d["x"], d["y"]) for d in w["pads"] if d["th"]]
        for i, (a, on) in enumerate(mine):
            for j in range(i):
                b, other = mine[j]
                both = on & other
                if both.any() if a["layer"] == b["layer"] else any(both[c] for c in holes):
                    sheet[find(i)] = find(j)
        groups, alone = {}, []
        for d in w["pads"]:
            c = self.cell(d["x"], d["y"])
            on = next((i for i, (q, m) in enumerate(mine) if m[c] and (d["th"] or (q["layer"] == "B.Cu") == bool(d["back"]))), None)
            groups.setdefault(find(on), []).append(d) if on is not None else alone.append(d)
        w["pads"] = [{**g[0], "cells": [c for d in g for c in d["cells"]]} for g in groups.values()] + alone

    def _pierce(self):
        self.pierced, self._pierced_at = [], {}

    def go(self, log, budget):
        self.run_all(rounds=40, log=lambda s: None, budget=budget, extra=20)
        tracks, vias = self.result()
        self.pen.tracks += tracks
        self.pen.vias += vias
        left = [w["net"] for w in self.wires if w["open"]]
        log(f"router: {len(self.todo)} nets, {len(tracks)} tracks, {len(vias)} vias" + (f"; still open: {', '.join(left)}" if left else ""))
        return left


def exists(board):
    return bool(board.folder) and (board.folder / "layout.py").exists()


def draw(board, log=print):
    """Run layout.py. Returns the pen with everything that was drawn."""
    ns = runpy.run_path(str(board.folder / "layout.py"))
    if not callable(ns.get("draw")):
        raise DesignError("layout.py has no function draw(p)")
    p = Pen(board)
    ns["draw"](p)
    p.finish()
    return p
