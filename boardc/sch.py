"""Schematics a person can read. Each functional block is a titled box: chips with short labelled stubs, then signal chains drawn
left to right with pull-ups above and shunts to ground below, then capacitor banks, then the arithmetic as notes.

KiCad exports the netlist of what was drawn, and verify() compares it with the board description pin by pin."""
import math
import uuid
from collections import OrderedDict

from . import library
from .model import DesignError
from .sexp import Q, dump

U = 1.27                      # everything sits on this grid, mm
NS = uuid.UUID("5a3d1f00-6b1e-4c3a-9d65-0b0a5dc0de00")
PAPER = {"A4": (297, 210), "A3": (420, 297), "A2": (594, 420), "A1": (841, 594), "A0": (1189, 841)}


def uid(*key):
    """The same thing gets the same id every time, so regenerated files differ only where the design does."""
    return str(uuid.uuid5(NS, "/".join(map(str, key))))


def snap(v):
    return round(v / U) * U


def rot_xy(x, y, r):
    """Symbol coordinates (y up) to sheet offsets (y down) for a symbol turned r degrees counter-clockwise."""
    c, s = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}[r % 360]
    return x * c - y * s, -(x * s + y * c)


def text_width(t, size=1.27):
    return len(t) * size * 0.92


class Block:
    """A drawing in local coordinates, later moved to its place on a sheet."""

    def __init__(self):
        self.items, self.x0, self.y0, self.x1, self.y1 = [], 1e9, 1e9, -1e9, -1e9

    def grow(self, x0, y0, x1, y1):
        self.x0, self.y0, self.x1, self.y1 = min(self.x0, x0), min(self.y0, y0), max(self.x1, x1), max(self.y1, y1)

    def add(self, kind, *args, box=None):
        self.items.append((kind, *args))
        if box:
            self.grow(*box)

    def wire(self, x0, y0, x1, y1):
        if (x0, y0) != (x1, y1):
            self.add("wire", x0, y0, x1, y1, box=(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)))

    def paste(self, other, dx, dy):
        for it in other.items:
            k = it[0]
            if k == "wire":
                self.items.append((k, it[1] + dx, it[2] + dy, it[3] + dx, it[4] + dy))
            else:
                self.items.append((k, it[1], it[2] + dx, it[3] + dy, *it[4:]))
        self.grow(other.x0 + dx, other.y0 + dy, other.x1 + dx, other.y1 + dy)


class Drawer:
    def __init__(self, board):
        self.b = board
        self.rails = {n.name for n in board.nets.values() if n.kind == "ground" or (n.kind == "power" and len(board.on(n.name)) >= 4)}
        self.sheet_of = {}
        for p in board.parts.values():
            for net in p.pins.values():
                self.sheet_of.setdefault(net, set()).add(board.groups[p.group]["sheet"])

    # --- small pieces ----------------------------------------------------------------------------
    def end(self, blk, net, x, y, side):
        """Finish a wire at (x, y): rail symbol or label, pointing outwards (side: L, R, U, D)."""
        if net in self.rails:
            ground = self.b.nets[net].kind == "ground"
            angle = {"U": 180, "D": 0, "L": 270, "R": 90}[side] if ground else {"U": 0, "D": 180, "L": 90, "R": 270}[side]
            w = text_width(net)
            box = {"U": (x - w / 2, y - 6, x + w / 2, y), "D": (x - w / 2, y, x + w / 2, y + 6), "L": (x - 4 - w, y - 1.3, x, y + 1.3), "R": (x, y - 1.3, x + 4 + w, y + 1.3)}[side]
            blk.add("power", net, x, y, angle, side, box=box)
        else:
            glob = len(self.sheet_of[net]) > 1
            w = text_width(net) + (5 if glob else 1)
            box = {"L": (x - w, y - 1.6, x, y + 1.6), "R": (x, y - 1.6, x + w, y + 1.6), "U": (x - 1.6, y - w, x + 1.6, y), "D": (x - 1.6, y, x + 1.6, y + w)}[side]
            blk.add("glabel" if glob else "label", net, x, y, {"R": 0, "U": 90, "L": 180, "D": 270}[side], box=box)

    def chip(self, p, unit=1):
        """A symbol with a stub on every pin."""
        sym, blk = p.sym, Block()
        x0, y0, x1, y1 = sym.box(unit)
        blk.add("symbol", p, 0, 0, 0, unit, (min(x0, -1), -y1, max(x1, 1), -y0), box=(x0, -y1, x1, -y0))
        spots = OrderedDict()
        for q in sym.pins:
            if q.unit in (0, unit):
                spots.setdefault((round(q.x, 3), round(q.y, 3)), []).append(q)
        stubs = {"U": [], "D": []}
        for (x, y), pins in spots.items():
            q = next((k for k in pins if not k.hidden), pins[0])
            nets = {p.pins.get(k.number) for k in pins} - {None}
            if len(nets) > 1:
                raise DesignError(f"{p.ref}: stacked pins {[k.number for k in pins]} are on different nets {nets}")
            sx, sy = x, -y
            side = {0: "L", 180: "R", 90: "D", 270: "U"}[int(q.angle) % 360]
            if not nets:
                blk.add("nc", "", sx, sy, box=(sx - 1, sy - 1, sx + 1, sy + 1))
                continue
            net = nets.pop()
            if side in "UD":
                stubs[side].append((sx, sy, net))
                continue
            dx = (2 if net in self.rails else 4) * U * (-1 if side == "L" else 1)
            blk.wire(sx, sy, sx + dx, sy)
            self.end(blk, net, sx + dx, sy, side)
        for side, row in stubs.items():                    # neighbours on one net share a bar, and runs are staggered so that names do not collide
            runs = []
            for sx, sy, net in sorted(row):
                if runs and runs[-1][0] == net and abs(runs[-1][1][-1][0] - sx) < 5.2 and net in self.rails:
                    runs[-1][1].append((sx, sy))
                else:
                    runs.append((net, [(sx, sy)]))
            for i, (net, at) in enumerate(runs):
                sign = -1 if side == "U" else 1
                level = at[0][1] + sign * (2 + 4 * (i % 3)) * U
                for j, (sx, sy) in enumerate(at):
                    blk.wire(sx, sy, sx, level)
                    if j:
                        blk.wire(at[j - 1][0], level, sx, level)
                    if 0 < j < len(at) - 1 or (j == 0 and len(at) > 1):
                        blk.add("dot", "", sx, level)
                self.end(blk, net, at[0][0], level, side)
        return blk

    def two(self, blk, p, x, y, a, vertical):
        """A two-terminal part whose terminal on net a is up (vertical) or left. Returns its far end."""
        pins = [q for q in p.sym.pins if q.number in p.pins and (len(p.pins) == 2 or p.pins[q.number] != "GND" or a == "GND")]
        near = next(q for q in pins if p.pins[q.number] == a)
        far = next(q for q in pins if q is not near and (p.pins[q.number] != a or len(pins) == 2))
        want = (0, -1) if vertical else (-1, 0)
        for r in (0, 90, 180, 270):
            u, v = rot_xy(near.x, near.y, r), rot_xy(far.x, far.y, r)
            d = (u[0] - v[0], u[1] - v[1])
            n = math.hypot(*d)
            if abs(d[0] / n - want[0]) < .01 and abs(d[1] / n - want[1]) < .01:
                break
        cx, cy = x - u[0], y - u[1]
        blk.add("symbol", p, cx, cy, r, 1, "V" if vertical else "H",
                box=(cx - 2.6, min(y, y + v[1] - u[1]), cx + 3 + max(text_width(p.ref), text_width(p.value[:18])), max(y, y + v[1] - u[1])) if vertical
                else (min(x, x + v[0] - u[0]), cy - 5, max(x, x + v[0] - u[0]), cy + 4.6))
        for q in p.sym.pins:                                    # extra pins, such as a crystal's case
            if q is near or q is far:
                continue
            if q.number in p.pins and (q.x, q.y) not in ((near.x, near.y), (far.x, far.y)):
                ex, ey = rot_xy(q.x, q.y, r)
                ang = (int(q.angle) + r) % 360
                side = {0: "L", 180: "R", 90: "D", 270: "U"}[ang]
                self.end(blk, p.pins[q.number], cx + ex, cy + ey, side)
        return x + v[0] - u[0], y + v[1] - u[1]

    # --- passives of a group -------------------------------------------------------------------------
    def passives(self, parts):
        """Banks of rail capacitors, then chains."""
        out, bank, rest = [], OrderedDict(), []
        for p in parts:
            a, z = self.ends(p)
            if a in self.rails and z == "GND" and p.ref[0] == "C":
                bank.setdefault(a, []).append(p)
            else:
                rest.append(p)
        # chains: nodes are nets that are not rails, series parts join two of them
        rail = lambda n: n in self.rails
        series = [p for p in rest if not rail(self.ends(p)[0]) and not rail(self.ends(p)[1])]
        hang = OrderedDict()
        lone = []
        for p in rest:
            a, z = self.ends(p)
            if rail(a) and rail(z):
                lone.append(p)
            elif rail(a) or rail(z):
                hang.setdefault(z if rail(a) else a, []).append(p)
        links = {}
        for p in series:
            a, z = self.ends(p)
            links.setdefault(a, []).append((z, p)), links.setdefault(z, []).append((a, p))
        used, seen = set(), set()
        starts = sorted(links, key=lambda n: (len(links[n]), self._rank(n)))
        for s in starts:
            if all(id(p) in used for _, p in links[s]):
                continue
            path, node = [s], s
            while True:
                nxt = next(((z, p) for z, p in links[node] if id(p) not in used), None)
                if not nxt:
                    break
                used.add(id(nxt[1]))
                path += [nxt[1], nxt[0]]
                node = nxt[0]
                if node in seen or node in path[:-1:2]:
                    break
            out.append(self.chain(path, hang, seen))
        for n in list(hang):
            if n not in seen:
                out.append(self.chain([n], hang, seen))
        for p in lone:
            a, z = self.ends(p)
            blk = Block()
            top, bottom = (a, z) if z == "GND" or self.b.nets[a].v[1] >= self.b.nets[z].v[1] else (z, a)
            blk.wire(0, -2 * U, 0, 0)
            self.end(blk, top, 0, -2 * U, "U")
            x, y = self.two(blk, p, 0, 0, top, True)
            blk.wire(x, y, x, y + 2 * U)
            self.end(blk, bottom, x, y + 2 * U, "D")
            out.append(blk)
        for net, caps in bank.items():
            blk, pitch = Block(), 10 * U
            bottom = 0
            for i, p in enumerate(caps):
                blk.wire(i * pitch, 0, i * pitch, 2 * U)
                x, y = self.two(blk, p, i * pitch, 2 * U, net, True)
                bottom = max(bottom, y + 2 * U)
                blk.wire(x, y, x, y + 2 * U)
                if i:
                    blk.wire((i - 1) * pitch, 0, i * pitch, 0)
                    blk.wire((i - 1) * pitch, y + 2 * U, i * pitch, y + 2 * U)
                if 0 < i < len(caps) - 1:
                    blk.add("dot", "", i * pitch, 0), blk.add("dot", "", i * pitch, y + 2 * U)
            blk.wire(0, -U, 0, 0)
            self.end(blk, net, 0, -U, "U")
            self.end(blk, "GND", 0, bottom, "D")
            if len(caps) > 1:
                blk.add("dot", "", 0, 0), blk.add("dot", "", 0, bottom)
            out.append(blk)
        return out

    def ends(self, p):
        nets = [p.pins[q.number] for q in p.sym.pins if q.number in p.pins]
        if len(set(nets)) > 2 or p.ref[0] == "Y":               # crystal: the case pins do not count
            nets = [n for n in nets if n != "GND"]
        u = list(dict.fromkeys(nets))
        a, z = (u[0], u[-1])
        return (z, a) if a == "GND" else (a, z)

    def _rank(self, net):
        """Inputs before outputs, so that chains read from the connector to the chip."""
        n = net.upper()
        return (0 if n.endswith("_IN") or n.startswith("USB_C") else 1 if n.endswith("_P") else 2, net)

    def chain(self, path, hang, seen):
        blk, x = Block(), 0.0
        step = 9 * U
        first = path[0]
        ups_n = lambda n: [p for p in hang.get(n, []) if self.other(p, n) != "GND"] if n not in seen else []
        dns_n = lambda n: [p for p in hang.get(n, []) if self.other(p, n) == "GND"] if n not in seen else []
        self.end(blk, first, x, 0, "L")
        for i, item in enumerate(path):
            if i % 2:                                         # series part
                x2, _ = self.two(blk, item, x, 0, path[i - 1], False)
                x = x2
                continue
            ups, dns = ups_n(item), dns_n(item)
            seen.add(item)
            n = max(len(ups), len(dns))
            if i or n:
                blk.wire(x, 0, x + 2 * U, 0)
                x += 2 * U
            for k in range(n):
                if k:
                    blk.wire(x, 0, x + step, 0)
                    x += step
                if k < len(ups):
                    net = self.other(ups[k], item)
                    # drawn hanging down from the rail to the node
                    h = self.length(ups[k])
                    blk.wire(x, 0, x, -2 * U)
                    tx, ty = self.two(blk, ups[k], x, -2 * U - h, net, True)
                    self.end(blk, net, x, -2 * U - h, "U")
                if k < len(dns):
                    blk.wire(x, 0, x, 2 * U)
                    tx, ty = self.two(blk, dns[k], x, 2 * U, item, True)
                    self.end(blk, "GND", tx, ty, "D")
                onward = k + 1 < n or i + 1 < len(path)
                if (k < len(ups)) + (k < len(dns)) + 1 + onward >= 3:
                    blk.add("dot", "", x, 0)
            if n and i + 1 < len(path):
                blk.wire(x, 0, x + (6 if dns or ups else 3) * U, 0)
                x += (6 if dns or ups else 3) * U
            if i + 1 < len(path) and i and self.needs_name(item):
                blk.add("label", item, x - 2 * U, 0, 0)
        if len(path) > 1 or not (ups_n(first) or dns_n(first)):
            if len(path) > 1:
                self.end(blk, path[-1], x, 0, "R")
        return blk

    def needs_name(self, net):
        """Does this node also meet a chip pin somewhere, so that the wire must carry its name?"""
        return True

    def length(self, p):
        a = [q for q in p.sym.pins if q.number in p.pins]
        return max(math.dist((u.x, u.y), (v.x, v.y)) for u in a for v in a)

    @staticmethod
    def other(p, net):
        return next((n for n in p.pins.values() if n != net), net)

    # --- groups and sheets ---------------------------------------------------------------------------------
    def group(self, title):
        g = self.b.groups[title]
        parts = [p for p in self.b.parts.values() if p.group == title]
        chips = [p for p in parts if not self.passive(p)]
        blocks = []
        for p in chips:
            for unit in range(1, p.sym.units + 1):
                blocks.append(self.chip(p, unit))
        blocks += self.passives([p for p in parts if self.passive(p)])
        # shelves inside the group
        limit = max(150.0, max((k.x1 - k.x0 for k in blocks), default=0) + 1)
        big = Block()
        x = y = shelf = 0.0
        for k in blocks:
            w, h = k.x1 - k.x0, k.y1 - k.y0
            if x and x + w > limit:
                x, y, shelf = 0.0, y + shelf + 5 * U, 0.0
            big.paste(k, snap(x - k.x0), snap(y - k.y0))
            x += w + 6 * U
            shelf = max(shelf, h)
        lines = [l for n in g["notes"] for l in wrap(n, max(60, int((big.x1 - big.x0) / 1.25)))]
        if lines:
            big.add("note", "\n".join(lines), big.x0, big.y1 + 3 * U)
            big.grow(big.x0, big.y1, big.x0 + max(map(len, lines)) * 1.2, big.y1 + 4 * U + 2.1 * len(lines))
        return big

    @staticmethod
    def passive(p):
        live = [q for q in p.sym.pins if q.number in p.pins]
        return p.ref[0] in "RCLDFY" or p.ref.startswith("SW") if len({(q.x, q.y) for q in live}) == 2 or p.ref[0] == "Y" else False


def wrap(text, width):
    out = []
    for para in text.split("\n"):
        line = ""
        for w in para.split():
            if len(line) + len(w) + 1 > width:
                out.append(line)
                line = w
            else:
                line = f"{line} {w}".strip()
        out.append(line)
    return out


def eff(size=1.27, *just, hide=False, bold=False):
    e = ["effects", ["font", ["size", size, size]] + ([["bold", "yes"]] if bold else [])]
    if just:
        e.append(["justify", *just])
    return e


class Sheet:
    """Writes one .kicad_sch."""

    def __init__(self, board, name, path, page, title):
        self.b, self.name, self.path, self.page, self.title = board, name, path, page, title
        self.body, self.libs, self.n = [], OrderedDict(), 0

    def id(self, *k):
        self.n += 1
        return Q(uid(self.b.name, self.name, *k, self.n))

    def lib(self, lib_id):
        if lib_id not in self.libs:
            self.libs[lib_id] = library.symbol(lib_id, tuple()).raw if lib_id.startswith("power:") else None
        return self.libs[lib_id]

    def put(self, blk, dx, dy, drawer):
        for it in blk.items:
            k = it[0]
            if k == "wire":
                self.body.append(["wire", ["pts", ["xy", it[1] + dx, it[2] + dy], ["xy", it[3] + dx, it[4] + dy]], ["stroke", ["width", 0], ["type", "default"]], ["uuid", self.id("w")]])
                continue
            _, what, x, y, *rest = it
            x, y = x + dx, y + dy
            if k == "dot":
                self.body.append(["junction", ["at", x, y], ["diameter", 0], ["color", 0, 0, 0, 0], ["uuid", self.id("j")]])
            elif k == "nc":
                self.body.append(["no_connect", ["at", x, y], ["uuid", self.id("n")]])
            elif k == "label":
                a = rest[0]
                self.body.append(["label", Q(what), ["at", x, y, a], eff(1.27, "right" if a in (180, 270) else "left", "bottom"), ["uuid", self.id("l")]])
            elif k == "glabel":
                a = rest[0]
                self.body.append(["global_label", Q(what), ["shape", "bidirectional"], ["at", x, y, a], ["fields_autoplaced", "yes"], eff(1.27, "right" if a in (180, 270) else "left"), ["uuid", self.id("g")],
                                  ["property", Q("Intersheetrefs"), Q("${INTERSHEET_REFS}"), ["at", x, y, 0], ["hide", "yes"], eff(1.27)]])
            elif k == "note":
                self.body.append(["text", Q(what), ["exclude_from_sim", "no"], ["at", x, y, 0], eff(1.27, "left", "top"), ["uuid", self.id("t")]])
            elif k == "power":
                self.power(what, x, y, rest[0], rest[1])
            elif k == "symbol":
                self.symbol(what, x, y, *rest)

    def power(self, net, x, y, angle, side="U", flag=False):
        lib = "power:PWR_FLAG" if flag else "power:GND" if self.b.nets[net].kind == "ground" else f"power:{net}" if net in ("+3V3", "+5V", "+12V", "+1V1", "+1V8", "VBUS") else "power:VCC"
        self.lib(lib)
        ref = f"#{'FLG' if flag else 'PWR'}{self.page}{self.n:03d}"
        off = {"U": (0, -3.6), "D": (0, 4.4), "L": (-3.4, 0), "R": (3.4, 0)}[side]
        turned = angle % 180 == 90
        just = {"L": ["right"], "R": ["left"]}.get(side, [])
        if angle in (90, 180) and just:                       # KiCad mirrors the justification of turned symbols
            just = ["left" if just[0] == "right" else "right"]
        u = self.id("p")
        self.body.append(["symbol", ["lib_id", Q(lib)], ["at", x, y, angle], ["unit", 1], ["exclude_from_sim", "no"], ["in_bom", "yes"], ["on_board", "yes"], ["dnp", "no"], ["uuid", u],
                          ["property", Q("Reference"), Q(ref), ["at", x, y, 0], ["hide", "yes"], eff()],
                          ["property", Q("Value"), Q("PWR_FLAG" if flag else net), ["at", x + off[0], y + off[1], 90 if turned else 0], eff(1.27, *just)],
                          ["property", Q("Footprint"), Q(""), ["at", x, y, 0], ["hide", "yes"], eff()], ["property", Q("Datasheet"), Q(""), ["at", x, y, 0], ["hide", "yes"], eff()],
                          ["pin", Q("1"), ["uuid", self.id("pp")]], self.instances(ref, 1)])

    def instances(self, ref, unit):
        return ["instances", ["project", Q(self.b.name), ["path", Q(self.path), ["reference", Q(ref)], ["unit", unit]]]]

    def symbol(self, p, x, y, r, unit, style):
        self.libs[p.symbol] = p.sym.raw
        key = uid(self.b.name, "part", p.ref) if unit == 1 else uid(self.b.name, "part", p.ref, unit)
        turned = r % 180 == 90
        flip = r in (90, 180)
        if style == "V":
            ref_at, val_at, just = (x + 2.2, y - 1.3), (x + 2.2, y + 1.3), ["right" if flip else "left"]
            if p.ref.startswith("SW") or p.ref[0] in "D":
                ref_at, val_at = (x + 3.0, y - 1.3), (x + 3.0, y + 1.3)
        elif style == "H":
            ref_at, val_at, just = (x, y - 3.3), (x, y + 3.2), []
            if p.ref[0] == "Y":                                    # the case pins occupy the space above and below
                ref_at, val_at, just = (x + 2.6, y - 5.4), (x + 2.6, y - 3.5), ["right" if flip else "left"]
        else:
            x0, y0, x1, y1 = style
            ref_at, val_at, just = (x + x0, y + y0 - 3.2), (x + x0, y + y0 - 1.2), ["left"]
            tops = [q for q in p.sym.pins if q.unit in (0, unit) and int(q.angle) % 360 == 270]
            if tops:
                ref_at, val_at, just = (x + x0 - 0.5, y + y0 - 3.2 - (2.5 if len(tops) < 3 else 0)), (x + x0 - 0.5, y + y0 - 1.2 - (2.5 if len(tops) < 3 else 0)), ["right"] if x0 < -3 else ["left"]
        ang = 90 if turned else 0
        props = [["property", Q("Reference"), Q(p.ref), ["at", *ref_at, ang], eff(1.27, *just)],
                 ["property", Q("Value"), Q(p.value), ["at", *val_at, ang], eff(1.27, *just)]]
        for k, v in fields(p).items():
            props.append(["property", Q(k), Q(v), ["at", x, y, 0], ["hide", "yes"], eff()])
        node = ["symbol", ["lib_id", Q(p.symbol)], ["at", x, y, r], ["unit", unit], ["exclude_from_sim", "no"], ["in_bom", "no" if p.assemble == "none" else "yes"], ["on_board", "yes"],
                ["dnp", "no"], ["uuid", Q(key)], *props]
        for q in p.sym.pins:
            node.append(["pin", Q(q.number), ["uuid", Q(uid(key, q.number, q.unit))]])
        node.append(self.instances(p.ref, unit))
        self.body.append(node)

    def text(self, t, x, y, size=1.27, bold=False):
        self.body.append(["text", Q(t), ["exclude_from_sim", "no"], ["at", x, y, 0], eff(size, "left", "bottom", bold=bold), ["uuid", self.id("t")]])

    def box(self, x0, y0, x1, y1):
        self.body.append(["rectangle", ["start", x0, y0], ["end", x1, y1], ["stroke", ["width", 0.15], ["type", "dash"], ["color", 100, 116, 139, 1]], ["fill", ["type", "none"]], ["uuid", self.id("r")]])

    def write(self, path, paper, root=None):
        tree = ["kicad_sch", ["version", 20250114], ["generator", Q("boardc")], ["generator_version", Q("10.0")], ["uuid", Q(root or uid(self.b.name, "sheet", self.name))], ["paper", Q(paper)],
                ["title_block", ["title", Q(self.title)], ["rev", Q(self.b.rev)], ["company", Q(self.b.company)], ["comment", 1, Q("Generated from board.py by boardc. Edit board.py, not this drawing.")]],
                ["lib_symbols", *[s for s in self.libs.values() if s]], *self.body]
        if root:
            tree.append(["sheet_instances", ["path", Q("/"), ["page", Q("1")]]])
        tree.append(["embedded_fonts", "no"])
        path.write_text(dump(tree) + "\n", encoding="utf-8")


def fields(p):
    out = OrderedDict([("Footprint", p.footprint), ("Datasheet", p.datasheet), ("Description", p.sym.props.get("Description", "")), ("MPN", p.mpn), ("Manufacturer", p.maker), ("LCSC", p.lcsc)])
    if p.note:
        out["Note"] = p.note
    return out


def write(board, folder):
    """All sheets. Returns {part ref: (sheet name, sheet path, file)} for the board file."""
    d = Drawer(board)
    root_id = uid(board.name, "root")
    sheets = OrderedDict()
    for t, g in board.groups.items():
        sheets.setdefault(g["sheet"], []).append(t)
    where, index = {}, []
    driven, flags = set(), []
    for n in board.nets:                                   # nets with a power input but nothing that KiCad regards as a source
        types = {q.etype for p, num in board.on(n) for q in p.sym.pins if q.number == num}
        if ("power_in" in types or n in d.rails) and "power_out" not in types:
            flags.append(n)
    for page, (name, groups) in enumerate(sheets.items(), 2):
        sid = uid(board.name, "sheet", name)
        file = f"{board.name}-{name.lower().replace(' ', '-').replace('/', '-')}.kicad_sch"
        s = Sheet(board, name, f"/{root_id}/{sid}", page, f"{board.title}: {name}")
        drawn = [(t, d.group(t)) for t in groups if any(p.group == t for p in board.parts.values())]
        mine = [n for n in flags if n not in driven and any(board.groups[p.group]["sheet"] == name for p, _ in board.on(n)) and n in d.rails]
        extra = [n for n in flags if n not in driven and n not in d.rails and any(board.groups[p.group]["sheet"] == name for p, _ in board.on(n))]
        for paper in ("A4", "A3", "A2", "A1", "A0"):
            place = shelve(drawn, *PAPER[paper])
            if place:
                break
        else:
            raise DesignError(f"sheet {name} does not fit on A0: split it with group(..., sheet=...)")
        for (t, blk), (x, y) in zip(drawn, place):
            pad = 4 * U
            ox, oy = snap(x + pad - blk.x0), snap(y + pad + 4 * U - blk.y0)
            s.text(t, snap(x + 2 * U), snap(y + 3.4 * U), 2.0, bold=True)
            s.box(snap(x), snap(y), snap(x + blk.x1 - blk.x0 + 2 * pad), snap(y + blk.y1 - blk.y0 + 2 * pad + 4 * U))
            s.put(blk, ox, oy, d)
        fx, fy = 15 * U, PAPER[paper][1] - 22 * U
        for n in mine:                                         # power flags in a tidy row at the bottom
            s.body.append(["wire", ["pts", ["xy", snap(fx), snap(fy)], ["xy", snap(fx) + 9 * U, snap(fy)]], ["stroke", ["width", 0], ["type", "default"]], ["uuid", s.id("w")]])
            s.power(n, snap(fx), snap(fy), 0, "D" if board.nets[n].kind == "ground" else "U")
            s.power(n, snap(fx) + 9 * U, snap(fy), 0, "U", flag=True)
            fx += 22 * U
            driven.add(n)
        for n in extra:
            s.body.append(["wire", ["pts", ["xy", snap(fx), snap(fy)], ["xy", snap(fx) + 9 * U, snap(fy)]], ["stroke", ["width", 0], ["type", "default"]], ["uuid", s.id("w")]])
            kind = "global_label" if len(d.sheet_of[n]) > 1 else "label"
            node = [kind, Q(n)] + ([["shape", "bidirectional"]] if kind == "global_label" else []) + [["at", snap(fx), snap(fy), 180], eff(1.27, "right"), ["uuid", s.id("l")]]
            s.body.append(node)
            s.power(n, snap(fx) + 9 * U, snap(fy), 0, "U", flag=True)
            fx += 26 * U
            driven.add(n)
        s.write(folder / file, paper)
        for t in groups:
            for p in board.parts.values():
                if p.group == t:
                    where[p.ref] = (name, f"/{sid}", file)
        index.append((name, sid, file, page, groups))
    root = Sheet(board, "root", f"/{root_id}", 1, board.title)
    root.text(board.title, 20 * U, 20 * U, 4, bold=True)
    x, y = 20 * U, 30 * U
    for name, sid, file, page, groups in index:
        h = snap(max(14, 6 + 3 * len(groups)))
        root.body.append(["sheet", ["at", x, y], ["size", 60 * U, h], ["exclude_from_sim", "no"], ["in_bom", "yes"], ["on_board", "yes"], ["dnp", "no"], ["fields_autoplaced", "yes"],
                          ["stroke", ["width", 0.1524], ["type", "solid"]], ["fill", ["color", 241, 245, 249, 1.0]], ["uuid", Q(sid)],
                          ["property", Q("Sheetname"), Q(name), ["at", x, y - 0.7, 0], eff(1.8, "left", "bottom", bold=True)],
                          ["property", Q("Sheetfile"), Q(file), ["at", x, y + h + 0.6, 0], eff(1.0, "left", "top")],
                          ["instances", ["project", Q(board.name), ["path", Q(f"/{root_id}"), ["page", Q(str(page))]]]]])
        for i, g in enumerate(groups):
            root.text(g, x + 2 * U, y + 5 + 3 * i)
        y += h + 10 * U
        if y > 150:
            x, y = x + 80 * U, 30 * U
    root.write(folder / f"{board.name}.kicad_sch", "A4", root=root_id)
    return where


def shelve(drawn, W, H):
    """Pack group boxes on a page: each goes to the highest free spot, then the leftmost. None if they do not fit."""
    m, gap = 12.0, 5.0
    pos, boxes = [], []
    for _, k in drawn:
        w, h = k.x1 - k.x0 + 8 * U + 2, k.y1 - k.y0 + 12 * U + 2
        xs, ys = {m} | {b[2] + gap for b in boxes}, {m} | {b[3] + gap for b in boxes}
        spot = next(((x, y) for y in sorted(ys) for x in sorted(xs) if x + w <= W - m and y + h <= H - 38
                     and not any(x < b[2] + gap and b[0] < x + w + gap and y < b[3] + gap and b[1] < y + h + gap for b in boxes)), None)
        if spot is None:
            return None
        boxes.append((spot[0], spot[1], spot[0] + w, spot[1] + h))
        pos.append((snap(spot[0]), snap(spot[1])))
    return pos


def verify(board, netlist):
    """KiCad's own netlist of the drawing against the description. Any difference is a bug in the drawing."""
    want = {}
    for p in board.parts.values():
        for num, net in p.pins.items():
            want.setdefault(net, set()).add(f"{p.ref}.{num}")
    pin_net = netlist.pin_net
    names, wrong = {}, []
    for net, pins in want.items():
        got = {pin_net.get(q) for q in pins}
        if len(got) != 1 or None in got:
            wrong.append(f"{net}: drawn as {len(got)} pieces {sorted(map(str, got))[:4]}")
            continue
        name = got.pop()
        extra = netlist.nets[name] - pins
        if extra:
            wrong.append(f"{net}: also touches {sorted(extra)[:4]}")
        names[net] = name
    if wrong:
        raise DesignError("the drawn schematic differs from board.py: " + "; ".join(wrong[:8]))
    return names, pin_net
