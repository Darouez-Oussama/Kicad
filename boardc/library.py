"""Reading KiCad's own symbol and footprint libraries, wherever KiCad is installed."""
import copy
import functools
import glob
import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from .sexp import Q, kid, kids, parse, val


class LibraryError(Exception):
    pass


@functools.lru_cache(None)
def share():
    """The folder that holds symbols/ and footprints/. KICAD_SHARE overrides the search."""
    tries = [os.environ.get("KICAD_SHARE", ""), "/usr/share/kicad", "/usr/local/share/kicad",
             "/Applications/KiCad/KiCad.app/Contents/SharedSupport",
             *sorted(glob.glob(r"C:\Program Files\KiCad\*\share\kicad"), reverse=True),
             *glob.glob("/var/lib/flatpak/runtime/org.kicad.KiCad.Library.Symbols/*/*/active/files"),
             *glob.glob("/var/lib/flatpak/app/org.kicad.KiCad/current/active/files/share/kicad")]
    cli = os.environ.get("KICAD_CLI", "").split(" ")[0]
    if cli:
        root = Path(cli).resolve().parent
        tries[1:1] = [str(root / "share/kicad"), str(root.parent / "share/kicad")]
    for t in tries:
        if t and (Path(t) / "symbols").is_dir() and (Path(t) / "footprints").is_dir():
            return Path(t)
    raise LibraryError("KiCad's symbols/ and footprints/ folders were not found. Install KiCad 10 with its libraries, "
                       "or set KICAD_SHARE to the folder that contains both")


# --- symbols ----------------------------------------------------------------

@dataclass
class Pin:
    number: str
    name: str
    etype: str
    x: float          # connection point, symbol coordinates (y up)
    y: float
    angle: float      # direction from the connection point into the body
    length: float
    unit: int
    hidden: bool
    alternates: tuple = ()


@dataclass
class Symbol:
    lib_id: str
    raw: list                      # flattened (no "extends"), ready for lib_symbols
    pins: list
    units: int
    props: dict = field(default_factory=dict)

    def by_name(self, name):
        return [p for p in self.pins if p.name == name]

    def box(self, unit):
        """Body rectangle of a unit in symbol coordinates: x0, y0, x1, y1."""
        xs, ys = [], []
        for u in kids(self.raw, "symbol"):
            n = int(u[1].rsplit("_", 2)[1])
            if n not in (0, unit):
                continue
            for shape in u:
                if not isinstance(shape, list):
                    continue
                if shape[0] == "rectangle":
                    for k in ("start", "end"):
                        xs.append(float(kid(shape, k)[1])), ys.append(float(kid(shape, k)[2]))
                elif shape[0] == "polyline":
                    for p in kids(kid(shape, "pts"), "xy"):
                        xs.append(float(p[1])), ys.append(float(p[2]))
                elif shape[0] == "circle":
                    c, r = kid(shape, "center"), float(val(shape, "radius"))
                    xs += [float(c[1]) - r, float(c[1]) + r]
                    ys += [float(c[2]) - r, float(c[2]) + r]
        for p in self.pins:
            if p.unit in (0, unit) and not p.hidden:
                a = math.radians(p.angle)
                xs.append(p.x + p.length * math.cos(a)), ys.append(p.y + p.length * math.sin(a))
        return (min(xs), min(ys), max(xs), max(ys)) if xs else (0, 0, 0, 0)


def feeds(q):
    """Does a chip take its current through this pin? Converted symbols do not say what a pin is for, so there the name decides."""
    if re.search(r"(?i)gnd|vss|^ep$|pad", q.name):
        return False
    return q.etype == "power_in" or q.etype == "unspecified" and bool(re.fullmatch(r"(?i)[adp]?v(cc|dd|m|in|s|bat|io|cc_?io|bus|bb|ref)?\d*[ab]?|v\+|3v3", q.name))


OWN = Path(__file__).with_name("symbols")                  # drawn for this tool from the pin tables of the datasheets


def _symbol_text(lib, name, extra):
    for root in [*extra, OWN, share() / "symbols"]:          # own ones, for chips that KiCad has not drawn
        packed, unpacked = Path(root) / f"{lib}.kicad_sym", Path(root) / f"{lib}.kicad_symdir" / f"{name}.kicad_sym"
        if unpacked.exists():
            return parse(unpacked.read_text(encoding="utf-8"))
        if packed.exists():
            return _packed(str(packed))
    raise LibraryError(f"no symbol library {lib!r} (looking for {lib}:{name})")


@functools.lru_cache(8)
def _packed(path):
    return parse(Path(path).read_text(encoding="utf-8"))


def _raw_symbol(lib, name, extra):
    tree = _symbol_text(lib, name, extra)
    node = next((s for s in kids(tree, "symbol") if s[1] == name), None)
    if node is None:
        raise LibraryError(f"no symbol {lib}:{name}")
    node = copy.deepcopy(node)
    base = val(node, "extends")
    if base:
        parent = _raw_symbol(lib, base, extra)
        have = {p[1]: p for p in kids(node, "property")}
        flat = ["symbol", Q(name)]
        for n in parent[2:]:
            if isinstance(n, list) and n[0] == "property":
                flat.append(have.pop(n[1], n))
            elif isinstance(n, list) and n[0] == "symbol":
                n = copy.deepcopy(n)
                n[1] = Q(name + n[1][len(base):])
                flat += [*have.values(), n]
                have = {}
            else:
                flat.append(n)
        node = flat
    return node


@functools.lru_cache(None)
def symbol(lib_id, extra=()):
    lib, name = lib_id.split(":", 1)
    raw = _raw_symbol(lib, name, extra)
    pins, units = [], 1
    for u in kids(raw, "symbol"):
        _, unit, style = u[1].rsplit("_", 2)
        if int(style) > 1:          # De Morgan alternative drawing
            continue
        units = max(units, int(unit))
        for p in kids(u, "pin"):
            at = kid(p, "at")
            pins.append(Pin(kid(p, "number")[1], kid(p, "name")[1], p[1], float(at[1]), float(at[2]), float(at[3]),
                            float(val(p, "length", 0)), int(unit), "hide" in p or val(p, "hide") == "yes",
                            tuple(a[1] for a in kids(p, "alternate"))))
    props = {p[1]: p[2] for p in kids(raw, "property")}
    raw[1] = Q(lib_id)
    return Symbol(lib_id, raw, pins, units, props)


# --- footprints -------------------------------------------------------------

@dataclass
class Pad:
    number: str
    kind: str         # smd, thru_hole, np_thru_hole, connect
    shape: str
    x: float          # footprint coordinates, mm, y down
    y: float
    angle: float
    w: float
    h: float
    drill: float      # smallest dimension of the hole, 0 for SMD
    layers: tuple
    rr: float = 0.0   # corner radius ratio
    drill_h: float = 0.0


@dataclass
class Footprint:
    lib_id: str
    raw: list
    pads: list
    court: tuple      # x0, y0, x1, y1
    body: tuple
    smd: bool
    court_poly: list  # segments of the courtyard outline
    keepouts: list = field(default_factory=list)   # (polygon, outer sides it holds on, {"tracks", "vias"} it forbids)
    ink: list = field(default_factory=list)        # boxes of the printed outlines
    clearance: float = 0.0                         # what the footprint itself asks for round its pads, mm


def _points(node):
    k = node[0]
    if k in ("fp_line", "fp_rect", "gr_line"):
        return [tuple(map(float, kid(node, e)[1:3])) for e in ("start", "end")]
    if k == "fp_circle":
        c, e = (tuple(map(float, kid(node, n)[1:3])) for n in ("center", "end"))
        r = math.dist(c, e)
        return [(c[0] - r, c[1] - r), (c[0] + r, c[1] + r)]
    if k == "fp_poly":
        return [tuple(map(float, p[1:3])) for p in kids(kid(node, "pts"), "xy")]
    if k == "fp_arc":
        return [tuple(map(float, kid(node, e)[1:3])) for e in ("start", "mid", "end")]
    return []


def _extent(raw, *layers):
    pts = [p for n in raw if isinstance(n, list) and n[0].startswith("fp_") and n[0] != "fp_text"
           and val(n, "layer") in layers for p in _points(n)]
    if not pts:
        return None
    return min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)


def free_form(p, x, y, a, w, h):
    """The rectangle round a pad of free form: (x, y, w, h). Its outline need not lie evenly about its anchor."""
    pts = [tuple(map(float, q[1:3])) for g in (kid(p, "primitives") or []) if isinstance(g, list) for q in kids(kid(g, "pts") or [], "xy")]
    xs, ys = [-w / 2, w / 2, *(q[0] for q in pts)], [-h / 2, h / 2, *(q[1] for q in pts)]
    u, v = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    return x + u * math.cos(a) + v * math.sin(a), y - u * math.sin(a) + v * math.cos(a), max(xs) - min(xs), max(ys) - min(ys)


@functools.lru_cache(None)
def footprint(lib_id, extra=()):
    lib, name = lib_id.split(":", 1)
    for root in [*extra, share() / "footprints"]:
        path = Path(root) / f"{lib}.pretty" / f"{name}.kicad_mod"
        if path.exists():
            break
    else:
        raise LibraryError(f"no footprint {lib_id}")
    raw = parse(path.read_text(encoding="utf-8"))
    pads = []
    for p in kids(raw, "pad"):
        at, size, drill = kid(p, "at"), kid(p, "size"), kid(p, "drill")
        holes = [float(d) for d in (drill or [])[1:] if isinstance(d, str) and re.fullmatch(r"[\d.]+", d)]
        off = kid(drill, "offset") if drill else None
        a = float(at[3]) if len(at) > 3 else 0.0
        x, y = float(at[1]), float(at[2])
        if off:                     # copper centre differs from hole centre
            c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
            ox, oy = float(off[1]), float(off[2])
            x, y = x + ox * c + oy * s, y - ox * s + oy * c
        w, h = float(size[1]), float(size[2])
        if p[3] == "custom":
            x, y, w, h = free_form(p, x, y, math.radians(a), w, h)
        pads.append(Pad(p[1], p[2], p[3], x, y, a, w, h, min(holes) if holes else 0.0, tuple(kid(p, "layers")[1:]),
                        float(val(p, "roundrect_rratio", 0)), max(holes) if holes else 0.0))
    court = _extent(raw, "F.CrtYd", "B.CrtYd")
    fab = _extent(raw, "F.Fab") or court
    if court is None:
        xs = [q for p in pads for q in (p.x - p.w / 2, p.x + p.w / 2)]
        ys = [q for p in pads for q in (p.y - p.h / 2, p.y + p.h / 2)]
        court = (min(xs) - .25, min(ys) - .25, max(xs) + .25, max(ys) + .25)
    outline = [_points(n) for n in raw if isinstance(n, list) and n[0] in ("fp_line", "fp_rect", "fp_poly", "fp_circle", "fp_arc")
               and val(n, "layer") == "F.CrtYd"]
    keepouts = []
    for z in kids(raw, "zone"):
        on = (kid(z, "layers") or kid(z, "layer") or [""])[1:]
        sides = tuple(i for i, l in enumerate(("F.Cu", "B.Cu")) if l in on or "*.Cu" in on)
        bans = {q[0] for q in (kid(z, "keepout") or [])[1:] if q[1] == "not_allowed"} & {"tracks", "vias"}
        if sides and bans:
            keepouts.append(([tuple(map(float, q[1:3])) for q in kids(kid(kid(z, "polygon"), "pts"), "xy")], sides, bans))
    ink = []
    for n in raw:
        if isinstance(n, list) and n[0] in ("fp_line", "fp_rect", "fp_poly", "fp_circle", "fp_arc") and val(n, "layer") == "F.SilkS":
            pts, half = _points(n), float(val(kid(n, "stroke") or [], "width", 0.12)) / 2
            xs, ys = [q[0] for q in pts], [q[1] for q in pts]
            ink.append((min(xs) - half, min(ys) - half, max(xs) + half, max(ys) + half))
    own = max([float(val(n, "clearance", 0)) for n in (raw, *kids(raw, "pad"))])
    return Footprint(lib_id, raw, pads, court, fab or court, all(p.kind == "smd" for p in pads if p.number), outline, keepouts, ink, own)


# --- the other side ---------------------------------------------------------

def _other(layer):
    return {"F.": "B.", "B.": "F."}.get(layer[:2], layer[:2]) + layer[2:]


def _mirror(n):
    """A node of a footprint as KiCad writes it for a part on the bottom: y changes its sign, a turn its direction, and front is back."""
    k = n[0]
    if k in ("at", "start", "end", "mid", "center", "xy", "offset") and len(n) > 2 and not isinstance(n[1], list):
        n[2] = -float(n[2]) + 0.0
        if k == "at" and len(n) > 3 and not isinstance(n[3], list):
            n[3] = (-float(n[3])) % 360
    elif k in ("layer", "layers"):
        n[1:] = [Q(_other(x)) for x in n[1:]]
    elif k == "chamfer":
        n[1:] = [{"top": "bottom", "bottom": "top"}.get(x.split("_")[0], x) + "_" + x.split("_")[1] if "_" in x else x for x in n[1:]]
    elif k == "effects":
        just = next((q for q in n if isinstance(q, list) and q[0] == "justify"), None)
        if just is None:
            n.append(["justify", "mirror"])
        elif "mirror" in just:
            just.remove("mirror")
        else:
            just.append("mirror")
    for q in n:
        if isinstance(q, list) and k != "model":
            _mirror(q)


@functools.lru_cache(None)
def flipped(lib_id, extra=()):
    """The same footprint for a part on the bottom, still seen from above. Everything that computes with pads needs to know no more than that."""
    f = footprint(lib_id, extra)
    raw = copy.deepcopy(f.raw)
    for n in raw[2:]:
        if isinstance(n, list) and n[0] != "model":
            _mirror(n)
    box = lambda q: q and (q[0], -q[3], q[2], -q[1])
    pads = [Pad(p.number, p.kind, p.shape, p.x, -p.y, (-p.angle) % 360, p.w, p.h, p.drill, tuple(_other(l) for l in p.layers), p.rr, p.drill_h) for p in f.pads]
    return Footprint(f.lib_id, raw, pads, box(f.court), box(f.body), f.smd, [[(x, -y) for x, y in s] for s in f.court_poly],
                     [([(x, -y) for x, y in poly], tuple(1 - i for i in sides), bans) for poly, sides, bans in f.keepouts], [box(q) for q in f.ink], f.clearance)
