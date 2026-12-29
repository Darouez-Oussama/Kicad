"""Writing the KiCad board: footprints tied to their symbols, stackup, copper, pours, silkscreen, project settings and rules."""
import copy
import json
import math

from . import library
from .place import EDGE, label_side, printable, turn
from .sch import eff, fields, uid
from .sexp import Q, dump, kid, kids

OX, OY = 50.0, 50.0           # where the board's corner sits on the drawing sheet, mm
CU = {"F.Cu": 0, "In1.Cu": 4, "In2.Cu": 6, "In3.Cu": 8, "In4.Cu": 10, "B.Cu": 2}
USER = [(9, "F.Adhes"), (11, "B.Adhes"), (13, "F.Paste"), (15, "B.Paste"), (5, "F.SilkS"), (7, "B.SilkS"), (1, "F.Mask"), (3, "B.Mask"), (17, "Dwgs.User"), (19, "Cmts.User"),
        (21, "Eco1.User"), (23, "Eco2.User"), (25, "Edge.Cuts"), (27, "Margin"), (31, "F.CrtYd"), (29, "B.CrtYd"), (35, "F.Fab"), (33, "B.Fab")]
LONG = {"F.SilkS": "F.Silkscreen", "B.SilkS": "B.Silkscreen", "F.CrtYd": "F.Courtyard", "B.CrtYd": "B.Courtyard", "F.Adhes": "F.Adhesive", "B.Adhes": "B.Adhesive"}


class Writer:
    def __init__(self, board, net_names, pin_net, where, bodies=None):
        """net_names: ours -> KiCad's. pin_net: 'U1.3' -> KiCad net. where: part -> (sheet, sheet path, file). bodies: footprint -> 3D model."""
        self.bodies = bodies or {}
        self.b, self.names, self.pin_net, self.where, self.n = board, net_names, pin_net, where, 0
        self.body = []
        self.taken = []          # silkscreen boxes already used
        self.missing = []        # legends that found no room

    def id(self, *k):
        self.n += 1
        return ["uuid", Q(uid(self.b.name, "pcb", *k, self.n))]

    def net(self, name):
        return ["net", Q(self.names.get(name, name))]

    # --- frame -------------------------------------------------------------------------------------
    def stackup(self):
        out = ["stackup", ["layer", Q("F.SilkS"), ["type", Q("Top Silk Screen")]], ["layer", Q("F.Paste"), ["type", Q("Top Solder Paste")]],
               ["layer", Q("F.Mask"), ["type", Q("Top Solder Mask")], ["thickness", self.b.stack.mask_mm], ["epsilon_r", self.b.stack.mask_er]]]
        for i, c in enumerate(self.b.stack.copper):
            out.append(["layer", Q(c.name), ["type", Q("copper")], ["thickness", c.um / 1000]])
            if c.below_mm:
                out.append(["layer", Q(f"dielectric {i + 1}"), ["type", Q("core" if "core" in c.material else "prepreg")], ["thickness", c.below_mm], ["material", Q(c.material)],
                            ["epsilon_r", c.er], ["loss_tangent", 0.02]])
        return out + [["layer", Q("B.Mask"), ["type", Q("Bottom Solder Mask")], ["thickness", self.b.stack.mask_mm], ["epsilon_r", self.b.stack.mask_er]],
                      ["layer", Q("B.Paste"), ["type", Q("Bottom Solder Paste")]], ["layer", Q("B.SilkS"), ["type", Q("Bottom Silk Screen")]],
                      ["copper_finish", Q("ENIG" if len(self.b.layers) > 2 else "HAL lead-free")], ["dielectric_constraints", "no"]]

    def outline(self):
        w, h = self.b.size
        r = self.b.corner
        s = lambda x, y: [x + OX, y + OY]
        st = ["stroke", ["width", 0.1], ["type", "default"]]
        for a, z in (((r, 0), (w - r, 0)), ((w, r), (w, h - r)), ((w - r, h), (r, h)), ((0, h - r), (0, r))):
            self.body.append(["gr_line", ["start", *s(*a)], ["end", *s(*z)], st, ["layer", Q("Edge.Cuts")], self.id("edge")])
        k = r * (1 - math.sqrt(.5))
        for a, m, z in (((0, r), (k, k), (r, 0)), ((w - r, 0), (w - k, k), (w, r)), ((w, h - r), (w - k, h - k), (w - r, h)), ((r, h), (k, h - k), (0, h - r))):
            self.body.append(["gr_arc", ["start", *s(*a)], ["mid", *s(*m)], ["end", *s(*z)], st, ["layer", Q("Edge.Cuts")], self.id("arc")])

    # --- parts --------------------------------------------------------------------------------------------
    def footprint(self, p, ref_at):
        raw = copy.deepcopy(p.fp.raw)
        rot, f = p.rot, "B" if p.side == "bottom" else "F"
        seen = [["justify", "mirror"]] if f == "B" else []            # writing that is read from below
        out = ["footprint", Q(p.footprint), ["layer", Q(f"{f}.Cu")], ["uuid", Q(uid(self.b.name, "fp", p.ref))], ["at", p.x + OX, p.y + OY, rot]]
        have = {}
        for k in kids(raw, "property"):
            have[k[1]] = k
        for name, text in [("Reference", p.ref), ("Value", p.value), *[(k, v) for k, v in fields(p).items() if k != "Footprint"]]:
            node = have.pop(name, None)
            if node is None:
                node = ["property", Q(name), Q(text), ["at", 0, 0, rot], ["layer", Q(f"{f}.Fab")], ["hide", "yes"], ["uuid", Q(uid(p.ref, name))], [*eff(1.27), *seen]]
            else:
                node[2] = Q(text)
                at = kid(node, "at")
                at[3:] = [(float(at[3]) if len(at) > 3 else 0) + rot]
                u = kid(node, "uuid")
                if u:
                    u[1] = Q(uid(self.b.name, p.ref, name))
            if name == "Reference":
                node[:] = [n for n in node if not (isinstance(n, list) and n[0] in ("at", "layer", "effects", "hide"))]
                if ref_at:
                    x, y, a, size = ref_at
                    lx, ly = turn(x - p.x, y - p.y, (360 - rot) % 360)
                    node += [["at", lx, ly, a], ["layer", Q(f"{f}.SilkS")], ["effects", ["font", ["size", size, size], ["thickness", round(size * .15, 3)]], *seen]]
                else:
                    node += [["at", 0, 0, rot], ["layer", Q(f"{f}.Fab")], ["effects", ["font", ["size", 0.6, 0.6], ["thickness", 0.09]], *seen]]
            out.append(node)
        sheet, sid, file = self.where[p.ref]
        out += [["path", Q(f"{sid}/{uid(self.b.name, 'part', p.ref)}")], ["sheetname", Q(f"/{sheet}/")], ["sheetfile", Q(file)]]
        skip = {"version", "generator", "generator_version", "layer", "property", "embedded_fonts"}
        for i, n in enumerate(raw[2:]):
            if not isinstance(n, list) or n[0] in skip or n[0] == "model" and p.footprint in self.bodies:
                continue
            u = kid(n, "uuid")
            if u:
                u[1] = Q(uid(self.b.name, p.ref, n[0], i))
            if n[0] == "attr" and p.assemble == "none" and "exclude_from_bom" not in n:
                n += ["exclude_from_bom"]
            if n[0] in ("fp_text",) or n[0] == "pad":
                at = kid(n, "at")
                a = (float(at[3]) if len(at) > 3 else 0) + rot
                at[3:] = [a % 360] if a % 360 else []
            if n[0] == "zone":
                pts = kid(kid(n, "polygon"), "pts")
                for q in kids(pts, "xy"):
                    x, y = turn(float(q[1]), float(q[2]), rot)
                    q[1:] = [x + p.x + OX, y + p.y + OY]
                on = kid(n, "layers") or kid(n, "layer")
                here = [l for l in self.b.layers if l in on or "*.Cu" in on] + [l for l in on[1:] if not l.endswith(".Cu")]
                if not here:                                             # it speaks of inner layers that this board does not have
                    continue
                if on[0] == "layers":
                    on[1:] = [Q(l) for l in here]
            if n[0] == "pad" and n[1]:
                net = self.pin_net.get(f"{p.ref}.{n[1]}")
                if net and net.startswith("unconnected-("):              # the netlist export shows the slash that the board file must escape
                    net = net.replace("/", "{slash}")
                if net and any(l.endswith(".Cu") for l in kid(n, "layers")[1:]):
                    q = next((s for s in p.sym.pins if s.number == n[1]), None)
                    extra = [["net", Q(net)]] + ([["pinfunction", Q(f"{q.name}_{q.number}" if q.name else q.number)], ["pintype", Q(q.etype + ("+no_connect" if q.number in p.nc else ""))]] if q else [])
                    at = next(i for i, k in enumerate(n) if isinstance(k, list) and k[0] == "layers")
                    n[at + 1:at + 1] = extra
            out.append(n)
        if p.footprint in self.bodies:
            out.append(self.bodies[p.footprint])
        self.body.append(out)

    # --- silkscreen --------------------------------------------------------------------------------------------
    def plan_silk(self, vias):
        """Find a free place for every reference and connector legend. What cannot be read on the board is moved to the fab layer."""
        refs, legends, plate = self._plan("F", vias)
        if any(p.side == "bottom" for p in self.b.parts.values()):
            self.taken = []
            more, others, _ = self._plan("B", vias)
            refs.update(more)
            legends += others
        return refs, legends, plate

    def _plan(self, face, vias):
        """One side of the board. What stands on the other one is there, too, if it goes through."""
        W, H = self.b.size
        solid, bit = [], 2 if face == "B" else 1
        around = [p for p in self.b.parts.values() if p.sides & bit]
        here = [p for p in around if (p.side == "bottom") == (face == "B")]
        for p in around:
            for q in p.fp.pads:
                x, y = turn(q.x, q.y, p.rot)
                w, h = (q.w, q.h) if round((p.rot + q.angle) / 90) % 2 == 0 else (q.h, q.w)
                solid.append((x + p.x - w / 2 - .12, y + p.y - h / 2 - .12, x + p.x + w / 2 + .12, y + p.y + h / 2 + .12))
            for n in p.fp.raw:                                   # printed outlines
                if isinstance(n, list) and n[0].startswith("fp_") and n[0] != "fp_text" and kid(n, "layer") and kid(n, "layer")[1] == f"{face}.SilkS":
                    pts = [turn(*c, p.rot) for c in library._points(n)]
                    if pts:
                        xs, ys = [c[0] + p.x for c in pts], [c[1] + p.y for c in pts]
                        if n[0] in ("fp_line", "fp_poly", "fp_arc"):
                            solid.append((min(xs) - .1, min(ys) - .1, max(xs) + .1, max(ys) + .1))
                        else:
                            solid += [(min(xs) - .1, min(ys) - .1, max(xs) + .1, min(ys) + .1), (min(xs) - .1, max(ys) - .1, max(xs) + .1, max(ys) + .1),
                                      (min(xs) - .1, min(ys) - .1, min(xs) + .1, max(ys) + .1), (max(xs) - .1, min(ys) - .1, max(xs) + .1, max(ys) + .1)]
        holes = [(v.x - .2, v.y - .2, v.x + .2, v.y + .2) for v in vias]
        body = {p.ref: self._body(p) for p in around}
        hit = lambda a, L: any(a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3] for b in L)

        def fits(box, own=None, over_vias=False):
            if box[0] < .4 or box[1] < .4 or box[2] > W - .4 or box[3] > H - .4:
                return False
            if hit(box, solid) or hit(box, self.taken) or not over_vias and hit(box, holes):
                return False
            return not hit(box, [b for r, b in body.items() if r != own])
        apart = lambda a, b: math.hypot(max(b[0] - a[2], a[0] - b[2], 0), max(b[1] - a[3], a[1] - b[3], 0))
        refs, legends, single = {}, [], []
        for p in here:                                         # legends beside connector pins first: they are the ones people need
            row = self._legend_row(p, body[p.ref], fits) if printable(p) else []
            if row:
                legends += row
                self.taken += [q[5] for q in row]
            elif printable(p) and len(p.labels) == 1:          # a test point: any free spot beside it will do
                single.append(p)
            elif printable(p):
                self.missing.append(f"pins of {p.ref} ({p.value})")
        legends = [q[:5] for q in legends]
        def beside(text, p, size=1.0, over_vias=False, away=(.25, .5, .9, 1.4, 2.0, 2.8), slide=(0, -1, 1, -2, 2, -4, 4), air=0.0, own=False, clear=0.0):
            """The nearest free spot round a part, upright or turned. own: a reader must not take the text for a neighbour's."""
            b = body[p.ref]
            cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
            w, h = len(text) * size, size * 1.45
            for d in away:
                for s in slide:
                    for x, y, a in ((cx + s * .6, b[1] - d - h / 2, 0), (cx + s * .6, b[3] + d + h / 2, 0), (b[0] - d - w / 2, cy + s * .5, 0), (b[2] + d + w / 2, cy + s * .5, 0),
                                    (b[0] - d - h / 2, cy + s * .6, 90), (b[2] + d + h / 2, cy + s * .6, 90)):
                        ww, hh = (w, h) if a == 0 else (h, w)
                        box = (x - ww / 2, y - hh / 2, x + ww / 2, y + hh / 2)
                        if fits(box, p.ref, over_vias) and not (own and any(apart(box, q) < apart(box, b) + .15 for r, q in body.items() if r != p.ref)) \
                                and not (clear and any(apart(box, q) < apart(box, b) + clear for r, q in body.items() if r[0] == "J" and r != p.ref)):
                            self.taken.append((box[0] - air, box[1] - air, box[2] + air, box[3] + air))
                            return x, y, a, size
            return None
        wide = dict(away=(.25, .5, .9, 1.4, 2.0, 2.8, 3.6, 4.5), slide=(0, -2, 2, -4, 4, -6, 6, -8, 8, -11, 11))
        for p in single:
            text = next(iter(p.labels.values()))
            got = beside(text, p, own=True) or beside(text, p, own=True, over_vias=True, **wide) or beside(text, p, 0.8, own=True, over_vias=True, **wide)
            got = got or beside(text, p, 0.8, over_vias=True, **wide)
            if got and any(math.dist(got[:2], (o.x, o.y)) < math.dist(got[:2], (p.x, p.y)) + 1.0 for o in single if o is not p):
                got = None                                         # a supply clamped to "VBAT" that is the ground point is a short. No name is better than a wrong one
            if got:
                legends.append((text, *got))
            else:
                self.missing.append(f"name of {p.ref} ({text})")
        for p in here:                                         # what each connector, button and light is for
            if p.says or p.ref[0] == "J" or p.ref.startswith("SW") or "LED" in p.symbol:
                name = p.says or p.value
                got = beside(name, p, own=True) if p.ref[0] != "J" else beside(name, p, air=0.7, clear=2.5, **wide)          # not halfway to the next connector
                got = got or beside(name, p, air=0.7) or beside(name, p, over_vias=True, air=0.7, **wide) or beside(name, p, 0.8, over_vias=True, air=0.7, **wide)      # two names must not read as one
                if got:
                    legends.append((name, *got))
                else:
                    self.missing.append(f"name of {p.ref} ({name})")
        for p in sorted(here, key=lambda p: (p.ref[0] in "RC", -len(p.pins))):
            refs[p.ref] = None if p.assemble == "none" else beside(p.ref, p, own=True) or (beside(p.ref, p, over_vias=True, own=True, **wide) if p.ref[0] not in "RC" else None)
        # name plate
        text = f"{self.b.title}  rev {self.b.rev}"
        plate = None
        for size in (1.6, 1.3, 1.0):
            w, h = len(text) * size, size * 1.45
            spots = [(x * .5, y * .5) for y in range(int(2 * h), int(2 * (H - h))) for x in range(int(w) + 2, int(2 * W - w) - 1, 3)]
            spots.sort(key=lambda s: abs(s[1] - H + 3) + .3 * abs(s[0] - W / 2))
            plate = next(((x, y, size) for x, y in spots if fits((x - w / 2, y - h / 2, x + w / 2, y + h / 2))), None)
            if plate:
                break
        return refs, [(*q[:5], f"{face}.SilkS") for q in legends], plate and (text, *plate)

    def _legend_row(self, p, b, fits):
        """All legends of a connector in one line, on the side that faces the board. Either every pin gets its name there or none does."""
        if not p.labels:
            return []
        pins = []
        for num, text in p.labels.items():
            q = next(k for k in p.fp.pads if k.number == num)
            x, y = turn(q.x, q.y, p.rot)
            pins.append((text, x + p.x, y + p.y))
        along_x = max(q[1] for q in pins) - min(q[1] for q in pins) >= max(q[2] for q in pins) - min(q[2] for q in pins)
        sides = [(0, 1), (0, -1)] if along_x else [(1, 0), (-1, 0)]
        first = turn(*EDGE[label_side(p)], p.rot)                       # where the placer kept room
        sides = sorted(sides, key=lambda s: -(s[0] * first[0] + s[1] * first[1]))
        for size, over_vias in ((1.0, False), (1.0, True), (0.8, True)):       # ink over a tented via is still readable
            for turned in (False, True):
                for sx, sy in sides:
                    for d in (0.3, 0.6, 1.0, 1.5, 2.1, 2.8, 3.6):
                        row = []
                        for text, x, y in pins:
                            w, h = len(text) * size * 0.95, size * 1.4
                            if turned:
                                w, h = h, w
                            X = x if along_x else (b[2] + d + w / 2 if sx > 0 else b[0] - d - w / 2)
                            Y = y if not along_x else (b[3] + d + h / 2 if sy > 0 else b[1] - d - h / 2)
                            box = (X - w / 2, Y - h / 2, X + w / 2, Y + h / 2)
                            if not fits(box, p.ref, over_vias) or any(box[0] < o[5][2] and o[5][0] < box[2] and box[1] < o[5][3] and o[5][1] < box[3] for o in row):
                                break
                            row.append((text, X, Y, 90 if turned else 0, size, box))
                        else:
                            return row
        return []

    @staticmethod
    def _body(p):
        b = p.fp.body
        (ax, ay), (bx, by) = turn(b[0], b[1], p.rot), turn(b[2], b[3], p.rot)
        x0, x1, y0, y1 = min(ax, bx), max(ax, bx), min(ay, by), max(ay, by)
        for q in p.fp.pads:
            x, y = turn(q.x, q.y, p.rot)
            w, h = (q.w, q.h) if round((p.rot + q.angle) / 90) % 2 == 0 else (q.h, q.w)
            x0, y0, x1, y1 = min(x0, x - w / 2), min(y0, y - h / 2), max(x1, x + w / 2), max(y1, y + h / 2)
        return p.x + x0, p.y + y0, p.x + x1, p.y + y1

    def text(self, t, x, y, a=0, size=1.0, layer="F.SilkS"):
        just = [["justify", "mirror"]] if layer.startswith("B.") else []
        self.body.append(["gr_text", Q(t), ["at", x + OX, y + OY, a], ["layer", Q(layer)], self.id("text", t), ["effects", ["font", ["size", size, size], ["thickness", round(size * .15, 3)]], *just]])

    # --- copper --------------------------------------------------------------------------------------------------
    def track(self, t):
        self.body.append(["segment", ["start", t.x0 + OX, t.y0 + OY], ["end", t.x1 + OX, t.y1 + OY], ["width", t.w], ["layer", Q(t.layer)], self.net(t.net), self.id("t")])

    def via(self, v):
        self.body.append(["via", ["at", v.x + OX, v.y + OY], ["size", v.d], ["drill", v.drill], ["layers", Q("F.Cu"), Q("B.Cu")], self.net(v.net), self.id("v")])

    def zone(self, net, layer, pts, name, priority=0, clearance=0.2, solid=False, gap=0.25, bridge=0.3):
        self.body.append(["zone", self.net(net), ["layer", Q(layer)], self.id("z", name), ["name", Q(name)], ["hatch", "edge", 0.5], *([["priority", priority]] if priority else []),
                          ["connect_pads", *(["yes"] if solid else []), ["clearance", clearance]], ["min_thickness", 0.2],
                          ["fill", "yes", ["thermal_gap", gap], ["thermal_bridge_width", bridge], ["island_removal_mode", 0]],
                          ["polygon", ["pts", *[["xy", x + OX, y + OY] for x, y in pts]]]])

    def write(self, path):
        lay = [[CU[l], Q(l), "power" if l in self.b.stack.plane else "signal"] for l in self.b.layers]
        lay += [[i, Q(n), "user", *([Q(LONG[n])] if n in LONG else [])] for i, n in USER]
        w, h = self.b.size
        paper = "A4" if w < 190 and h < 110 else "A3"
        tree = ["kicad_pcb", ["version", 20250513], ["generator", Q("boardc")], ["generator_version", Q("10.0")], ["general", ["thickness", 1.6], ["legacy_teardrops", "no"]], ["paper", Q(paper)],
                ["title_block", ["title", Q(self.b.title)], ["rev", Q(self.b.rev)], ["company", Q(self.b.company)]], ["layers", *lay],
                ["setup", self.stackup(), ["pad_to_mask_clearance", 0], ["allow_soldermask_bridges_in_footprints", "no"], ["tenting", ["front", "yes"], ["back", "yes"]],
                 ["aux_axis_origin", OX, h + OY], ["grid_origin", OX, OY]], *self.body, ["embedded_fonts", "no"]]
        path.write_text(dump(tree) + "\n", encoding="utf-8")


def project(board, classes, names):
    """The .kicad_pro: limits, net classes and severities. Nothing is set to 'ignore'."""
    lim = board.stack.limits
    base = json.loads((library.share() / "template" / "kicad.kicad_pro").read_text(encoding="utf-8")) if (library.share() / "template" / "kicad.kicad_pro").exists() else {}
    ds = base.setdefault("board", {}).setdefault("design_settings", {})
    ds["rules"] = {**ds.get("rules", {}), "min_clearance": lim["clearance"], "min_track_width": lim["track"], "min_via_diameter": lim["via"] - 0.001, "min_through_hole_diameter": lim["fab_drill"],
                   "min_via_annular_width": lim["ring"] - 0.001, "min_hole_to_hole": lim["hole_hole"], "min_hole_clearance": lim["hole_copper"], "min_copper_edge_clearance": lim["edge"],
                   "min_text_height": 0.59, "min_text_thickness": 0.08, "min_silk_clearance": 0.0, "min_resolved_spokes": 1, "min_connection": 0.0, "solder_mask_to_copper_clearance": 0.0}
    ds["rule_severities"] = {k: v for k, v in ds.get("rule_severities", {}).items() if v != "ignore"}
    # Library copies are compared with the installed libraries, which differ between KiCad releases; parity and our own pad check cover the content.
    ds.setdefault("meta", {"version": 2})
    row = lambda name, c, prio: {"name": name, "priority": prio, "clearance": lim["clearance"] + 0.005, "track_width": c.width if c else 0.15, "via_diameter": c.via if c else lim["via"],
                                 "via_drill": c.drill if c else lim["drill"], "diff_pair_width": c.width if c and c.gap else 0.2, "diff_pair_gap": c.gap if c and c.gap else 0.2,
                                 "diff_pair_via_gap": 0.25, "microvia_diameter": 0.3, "microvia_drill": 0.1, "bus_width": 12, "wire_width": 6, "line_style": 0,
                                 "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)"}
    base["net_settings"] = {"classes": [row("Default", None, 2147483647)] + [{**row(c.name, c, i), **({"clearance": min(c.gap, lim["clearance"])} if c.gap else {})} for i, c in enumerate(classes.values())],
                            "meta": {"version": 5}, "net_colors": None, "netclass_assignments": None,
                            "netclass_patterns": [{"netclass": c.name, "pattern": names.get(n, n)} for c in classes.values() for n in c.nets]}
    base["meta"] = {"filename": f"{board.name}.kicad_pro", "version": 3}
    base.setdefault("erc", {})["rule_severities"] = {k: v for k, v in base.get("erc", {}).get("rule_severities", {}).items() if v != "ignore"}
    base["text_variables"] = {}
    return base


def design_rules(board, classes, routed):
    """Custom rules for what KiCad's classes cannot say. pcbgate later proves that each one can fire."""
    out = ["(version 1)", "# Written by boardc from the numbers in board.py. pcbgate proves each rule can fire."]
    for c in classes.values():
        if c.gap and c.zdiff:
            out += [f"\n# {c.zdiff:g} ohm pair: {c.width:g} mm tracks. Skew budget 2.5 mm is 17 ps.",
                    f'(rule "{c.name} width"\n\t(condition "A.NetClass == \'{c.name}\'")\n\t(constraint track_width (min {c.neck - 0.001:.3f}mm) (max {c.width + 0.002:.3f}mm)))']
        elif c.name.startswith("Power"):
            out += [f'\n(rule "{c.name} neck"\n\t(condition "A.NetClass == \'{c.name}\'")\n\t(constraint track_width (min {c.neck - 0.001:.3f}mm)))']
    names = {n.name: n for n in board.nets.values()}
    if any(names[n].kind == "clock" for c in classes.values() for n in c.nets):
        clocks = [n for c in classes.values() for n in c.nets if names[n].kind == "clock" and names[n].max_mm]
        cond = " || ".join(f"A.NetName == '{routed.get(n, n)}'" for n in clocks[:12])
        longest = max(names[n].max_mm for n in clocks)
        out += [f'\n# Clocks: every millimetre is an antenna.\n(rule "Clock length"\n\t(condition "{cond}")\n\t(constraint length (max {longest:g}mm)))']
    return "\n".join(out) + "\n"
