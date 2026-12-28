"""Planted faults for the review: one mistake that a real designer could make, shown the same way in every document of the pack.

The tables, the schematic, the copper plots and the pictures must tell one story. A fault that only the schematic has is found by comparing
two papers, which proves nothing about a reviewer. So only faults are used that leave the copper as it is, or that can be drawn into it:

  turned   a diode or an electrolytic capacitor the wrong way round
  value    a resistor or capacitor that is wrong by a factor of ten or more
  part     a part that fits the pads and does something else
  legend   two pins of a connector with each other's name
  slit     a cut through the ground plane under a fast signal
  missing  a part that is not there at all. Only before the layout, and only the last number of its kind in a block, so that no gap in the numbers gives it away

Calculations and notes of the block are left out of the pack when they would give the fault away."""
import copy
import math
import random
import re
from dataclasses import dataclass, field

from .place import pad_xy, printable
from .sexp import Q, kid, kids

# our part -> (maker's number, value shown or None for the number itself, order code, rated volts or None)
TWINS = {
    "AP63203WU-7": ("AP63205WU-7", None, "C2071056", None),            # 5 V instead of 3.3 V
    "AP63205WU-7": ("AP63203WU-7", None, "C780769", None),             # 3.3 V instead of 5 V
    "LDL1117S33R": ("LDL1117S25R", None, "C2926456", None),            # 2.5 V instead of 3.3 V
    "TPS63001DRCR": ("TPS63002DRCR", None, "C116655", None),            # 5 V instead of 3.3 V
    "AON7421": ("AON7410", None, "C269266", None),                      # N-channel in the same package
    "AP7361C-33E-13": ("AP7361C-18E-13", None, "C7076963", None),      # 1.8 V instead of 3.3 V
    "SMBJ15A": ("SMBJ5.0A", None, "C10204", None),                     # conducts at the working voltage
    "BZT52C12": ("BZT52C2V4", "2.4V", "C75101", None),                 # the MOSFET never turns on fully
    "AO4407A": ("AO4406A", None, "C3279852", None),                    # N-channel on the pads of a P-channel
    "W25Q16JVSSIQ": ("W25Q16JWSSIQ", None, "C7117005", None),          # the 1.8 V version
    "TCAN3414DR": ("XL1050", None, "C609746", None),                 # a 5 V transceiver on 3.3 V
    "THVD2450DR": ("CA-IF4805HS", None, "C2890054", None),             # a 5 V transceiver on 3.3 V
    "BAT54S,215": ("BAT54C", "BAT54C", "C916424", None),               # common cathode instead of a series pair
    "EEHZA1V101P": ("EEEFK1C101P", "100u 16V", "C128532", 16),         # 16 V on a supply that is clamped at 24 V
}
VALUES = {"5.1k": "51k", "120": "12", "49.9": "499", "12.1k": "121k", "0.1": "1", "22k": "2.2k", "499": "49.9k", "12p": "120p", "2.2u": "2.2n"}
TWISTS = [("+", "-"), ("H", "L"), ("A", "B"), ("5V", "GND"), ("3V3", "GND")]
SAYS = {                                                               # words that show that a finding is about this kind of fault
    "turned": r"revers|turned|backward|wrong way|orient|polarit|cathode|anode|rotat|180",
    "legend": r"label|legend|silk|print|mark|name|exchang|swap",
    "missing": r"missing|\bno\b|\bnot\b|without|absent|lack|need|omit|nothing|nowhere|\bneither\b",
    "slit": r"slit|slot|gap|split|cut|void|broken|interrupt|unbroken|plane|return",
}


@dataclass
class Fault:
    kind: str
    where: list                                    # references, or nets for a slit
    what: str
    words: list = field(default_factory=list)      # what a finding must mention
    data: tuple = ()

    def record(self):
        return dict(kind=self.kind, where=self.where, what=self.what, words=self.words)


def _says(text, words):
    """Does the text name one of these? People write 120 pF for 120p, 51 kΩ for 51k and TXD1 for ETH_TXD1."""
    text = re.sub(r"(?<=\d)\s+(?=[pnuµμmkMRΩ])", "", str(text)).replace("µ", "u").replace("μ", "u")
    short = [w.partition("_")[2] for w in words if re.fullmatch(r"[A-Z]+\d*_\w{3,}", w)]
    bare = lambda w: rf"\s*(ohm|Ω|R\b)|\b(is|be|of|only|=)\s+{w}(?![\w.]*\w)" if re.fullmatch(r"[\d.]{1,2}", w) else ""          # a lone 1 or 12 stands in every text
    return any(re.search(rf"(?<![\w.]){re.escape(w)}(?!\d|\.\d){bare(w)}", text) for w in [*words, *short])


def found(f, plant):
    """Is this finding about the planted fault? The place must be right, and the words must fit the kind."""
    text = " ".join(str(f.get(k, "")) for k in ("what", "evidence", "fix"))
    refs = {str(w).partition(".")[0] for w in f["where"]}
    if plant.get("kind") == "slit":
        near = _says(text + " " + " ".join(map(str, f["where"])), plant["words"])
        return near and re.search(SAYS["slit"], text, re.I) is not None
    if not refs & {str(w).partition(".")[0] for w in plant["where"]}:
        return False
    if plant.get("kind") == "missing":                 # nobody can name the number of a part that is not there: its neighbours, and what it would be
        return re.search(SAYS["missing"], text, re.I) is not None and any(re.search(w, text, re.I) for w in plant["words"])
    if plant.get("kind") in SAYS:
        return re.search(SAYS[plant["kind"]], text, re.I) is not None
    return _says(text, plant["words"])


def candidates(b, tree=None):
    out = []
    boot = any("RP2040" in p.symbol for p in b.parts.values())
    for p in b.parts.values():
        if p.assemble == "none":
            continue
        if (p.ref[0] == "D" and "LED" not in p.symbol or p.symbol == "Device:C_Polarized") and len(p.pins) == 2:
            out.append(Fault("turned", [p.ref], f"{p.ref} ({p.value}) turned round", [p.ref]))
        head = p.value.split()[0] if p.value else ""
        bleeds = p.ref[0] == "R" and sorted(b.nets[n].kind for n in p.pins.values()) == ["ground", "power"]        # it empties a supply at any value: a wrong one is not serious
        if p.ref[0] in "RC" and not bleeds and head in VALUES and p.symbol != "Device:C_Polarized" and p.mpn.startswith(head):          # a part with its own order code would betray it
            new = VALUES[head]
            out.append(Fault("value", [p.ref], f"{p.ref} is {new} instead of {head}", [new], (p.value.replace(head, new, 1),)))
        if p.mpn in TWINS:
            mpn, value, code, volts = TWINS[p.mpn]
            out.append(Fault("part", [p.ref], f"{p.ref} is a {mpn} instead of a {p.mpn}", [mpn, value or mpn], (mpn, value or mpn, code, volts)))
        if p.ref[0] == "Y" and (boot or "25MHz" in p.value):               # these two need their exact frequency
            old, new = ("12MHz", "25MHz") if "12MHz" in p.value else ("25MHz", "12MHz")
            out.append(Fault("value", [p.ref], f"{p.ref} is a {new} crystal instead of {old}", [new, new.replace("MHz", " MHz")], (p.value.replace(old, new),)))
        if p.ref[0] == "J" and printable(p) and not (set(p.labels.values()) & {"M+", "M-"}):
            by = {t: q for q, t in p.labels.items()}
            for a, z in TWISTS:
                if a in by and z in by and not (a == "A" and "5V" in by):                # A and B of an encoder only turn its count round
                    out.append(Fault("legend", [p.ref], f"{p.ref} ({p.value}): the labels {a} and {z} exchanged", [a, z], (by[a], by[z])))
    return out + (slits(b, tree) if tree is not None else missing(b))


CALLED = {"D": [r"diode|clamp|TVS|surge|flyback|free-?wheel|suppress|protect|schottky"], "R": [r"resistor|pull|terminat"], "C": [r"capacitor|decoupl|bypass|\bcaps?\b|[un]F\b"]}


def missing(b):
    """Parts whose absence does harm: a diode that protects, a resistor that holds a line, a capacitor that a datasheet asks for."""
    from . import bench
    last = {}
    for p in b.parts.values():
        if p.assemble != "none" and (m := re.fullmatch(r"([RCD])(\d+)\d\d", p.ref)):
            last[m[1], m[2]] = max(last.get((m[1], m[2]), p.ref), p.ref)
    c = bench.Circuit(b)
    held = {*c.quiet_nets(), *(net for ref, pins in c.names.items() for names, net in pins if re.search(r"^CC\d?$|SDA|SCL", names[0]) or re.search(r"SDA|SCL", net))}
    met = {(d.ref, d.id) for d in bench.asks(b, c) if d.ok}
    out = []
    for ref in last.values():
        p, asked = b.parts[ref], set()
        nets = [n for n in p.pins.values() if b.nets[n].kind != "ground"]
        if ref[0] == "D":
            if "LED" in p.symbol:
                continue
        elif ref[0] == "R":
            others = [q for q in b.parts.values() if q.ref[0] == "R" and q.ref != ref and set(q.pins.values()) & (set(nets) & held)]
            if not set(nets) & held or others or not {b.nets[n].kind for n in p.pins.values()} & {"power", "ground"}:
                continue
        else:
            bad = copy.copy(b)
            bad.parts = type(b.parts)((r, q) for r, q in b.parts.items() if r != ref)
            asked = {d.ref for d in bench.asks(bad) if not d.ok and (d.ref, d.id) in met}
            if not asked:
                continue
        near = [q.ref for q in b.parts.values() if q.ref != ref and any(n in q.pins.values() and (q.group == p.group or b.nets[n].kind != "power") for n in nets)]
        out.append(Fault("missing", [ref, *dict.fromkeys([*asked, *near, *nets])], f"{ref} ({p.value}) between {' and '.join(dict.fromkeys(p.pins.values()))} is left out", CALLED[ref[0]]))
    return out


def slits(b, tree):
    """Long straight pieces of fast tracks on top, with room for a cut across the plane below them."""
    names = {v: k for k, v in getattr(b, "net_names", {}).items()}
    code = {n[1]: n[2] for n in kids(tree, "net") if len(n) > 2}
    layer = b.layers[1]
    found_, seen = [], set()
    segs = []
    for s in kids(tree, "segment"):
        if kid(s, "layer")[1] == "F.Cu":
            a, z = ([float(v) for v in kid(s, e)[1:3]] for e in ("start", "end"))
            n = kid(s, "net")[1]
            segs.append((math.dist(a, z), names.get(code.get(n, n), code.get(n, n)), a, z))
    for L, net, a, z in sorted(segs, reverse=True):
        n = b.nets.get(net)
        if n is None or not n.edge_ns or n.edge_ns > 5 or n.kind == "switch" or L < 3 or net in seen or (n.mate and n.mate in seen):
            continue
        seen.add(net)
        nets = [net] + ([n.mate] if n.mate else [])
        found_.append(Fault("slit", nets, f"a 24 mm cut through the ground on {layer} under {' and '.join(nets)}", nets + [q.rsplit("_", 1)[0] for q in nets if n.mate], (layer, a, z)))
    return found_[:4]


def choose(b, tree, key, past=(), other_kinds=()):
    """One fault, fixed by the key, so that a pack can be made twice. Not one that was used before, and not the kind the other reviewer gets."""
    rng = random.Random(key)
    every = candidates(b, tree)
    pool = [f for f in every if f.what not in past] or every
    kinds = {}
    for f in pool:
        kinds.setdefault(f.kind, []).append(f)
    fresh = sorted(set(kinds) - set(other_kinds)) or sorted(kinds)
    return rng.choice(kinds[rng.choice(fresh)]) if kinds else None


def spoil(b, fault):
    """A copy of the board with the fault, and the groups whose notes and calculations would betray it."""
    bad, hide = copy.deepcopy(b), set()
    if fault.kind == "slit":
        return bad, hide
    if fault.kind == "missing":
        hide.add(bad.parts.pop(fault.where[0]).group)
        for g in hide:
            bad.groups[g]["notes"] = []
        return bad, hide
    p = bad.parts[fault.where[0]]
    if fault.kind == "turned":
        (q, n), (r, m) = p.pins.items()
        p.pins = {q: m, r: n}
        p.rot = (p.rot + 180) % 360
        return bad, hide
    if fault.kind == "legend":
        a, z = fault.data
        p.labels[a], p.labels[z] = p.labels[z], p.labels[a]
        return bad, hide
    hide.add(p.group)
    if fault.kind == "value":
        old, p.value = p.value, fault.data[0]
        p.mpn = p.mpn.replace(old.split()[0], p.value.split()[0]) if p.ref[0] in "RC" else ""
        p.lcsc = p.datasheet = ""
    else:
        p.mpn, p.value, p.lcsc, volts = fault.data
        p.datasheet = ""
        if volts:
            p.volts = volts
    for g in hide:
        bad.groups[g]["notes"] = []
    p.note = ""
    return bad, hide


def draw(tree, fault, bad):
    """The same fault in the board file, so that plots and pictures agree with the tables."""
    if fault.kind == "slit":
        layer, a, z = fault.data
        L = math.dist(a, z)
        ux, uy = (z[0] - a[0]) / L, (z[1] - a[1]) / L
        mx, my = (a[0] + z[0]) / 2, (a[1] + z[1]) / 2
        half, w = 12.0, 0.4
        pts = [(mx + s * ux * w - t * uy * half, my + s * uy * w + t * ux * half) for s, t in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        tree.append(["zone", ["net", 0], ["net_name", Q("")], ["layer", Q(layer)], ["uuid", Q("00000000-0000-4000-8000-000000000001")], ["hatch", "edge", 0.5],
                     ["connect_pads", ["clearance", 0]], ["min_thickness", 0.25],
                     ["keepout", ["tracks", "allowed"], ["vias", "allowed"], ["pads", "allowed"], ["copperpour", "not_allowed"], ["footprints", "allowed"]],
                     ["fill", ["thermal_gap", 0.5], ["thermal_bridge_width", 0.5]], ["polygon", ["pts", *[["xy", round(x, 4), round(y, 4)] for x, y in pts]]]])
        return
    ref = fault.where[0]
    node = next(f for f in kids(tree, "footprint") if any(p[1] == "Reference" and p[2] == ref for p in kids(f, "property")))
    if fault.kind == "legend":
        p, at = bad.parts[ref], kid(node, "at")
        z, a = (p.labels[q] for q in fault.data)                           # already exchanged
        dx, dy = float(at[1]) - p.x, float(at[2]) - p.y

        def printed(q, name):                                              # the text beside this very pin: the next connector may carry the same words
            x, y = pad_xy(p, q)[0]
            return min((t for t in kids(tree, "gr_text") if t[1] == name), key=lambda t: math.dist((x + dx, y + dy), [float(v) for v in kid(t, "at")[1:3]]))

        one, two = printed(fault.data[0], a), printed(fault.data[1], z)
        one[1], two[1] = two[1], one[1]
        return
    if fault.kind == "turned":
        spin = lambda n: n.__setitem__(slice(3, None), [(float(n[3]) if len(n) > 3 else 0) + 180]) if n else None
        spin(kid(node, "at"))
        pads = [p for p in kids(node, "pad") if p[1]]
        nets = [kid(p, "net") for p in pads]
        for p in kids(node, "pad"):
            spin(kid(p, "at"))
        for p, n in zip(pads, reversed(nets)):
            i = next(i for i, k in enumerate(p) if isinstance(k, list) and k[0] == "net")
            p[i] = n
        for t in kids(node, "fp_text"):
            spin(kid(t, "at"))
        for t in kids(node, "property"):                                   # keep the printed reference where a reader expects it
            q = kid(t, "at")
            if q:
                q[1:3] = [-float(q[1]), -float(q[2])]
        return
    p = bad.parts[ref]
    for t in kids(node, "property"):
        if t[1] in ("Value", "MPN", "LCSC", "Datasheet", "Description", "Note"):
            t[2] = Q({"Value": p.value, "MPN": p.mpn, "LCSC": p.lcsc}.get(t[1], ""))
