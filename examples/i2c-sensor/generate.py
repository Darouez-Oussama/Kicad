#!/usr/bin/env python3
"""Builds the example board (schematic, then PCB) from the tables below.

Run with a Python that can import KiCad's pcbnew module:
    python3 generate.py            # writes i2c-sensor.kicad_{pro,sch,pcb} here

The generator knows nothing about contract.toml. That is deliberate: the
contract is the independent statement of intent that this output is judged by.
"""
import json
import os
import re
import shlex
import subprocess
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAME = "i2c-sensor"
SHARE = Path(os.environ.get("KICAD_SHARE", "/usr/share/kicad"))
KICAD_CLI = shlex.split(os.environ.get("KICAD_CLI", "kicad-cli"))
NS = uuid.UUID("6a1f3a52-6d0c-4a0e-9d5b-1c2b7a9d0001")

# ref: (library symbol, value, footprint, x, y, {pin: net})
PARTS = {
    "J1": ("Connector_Generic:Conn_01x05", "HOST", "Connector_PinHeader_2.54mm:PinHeader_1x05_P2.54mm_Vertical",
           50.8, 76.2, {"1": "+3V3", "2": "GND", "3": "SDA", "4": "SCL", "5": "ALERT"}),
    "U1": ("Sensor_Temperature:LM75B", "LM75B", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
           152.4, 76.2, {"1": "SDA", "2": "SCL", "3": "ALERT", "4": "GND",
                         "5": "GND", "6": "GND", "7": "GND", "8": "+3V3"}),
    "C1": ("Device:C", "100nF", "Capacitor_SMD:C_0603_1608Metric", 190.5, 76.2, {"1": "+3V3", "2": "GND"}),
    "R1": ("Device:R", "4.7k", "Resistor_SMD:R_0603_1608Metric", 88.9, 76.2, {"1": "+3V3", "2": "SDA"}),
    "R2": ("Device:R", "4.7k", "Resistor_SMD:R_0603_1608Metric", 101.6, 76.2, {"1": "+3V3", "2": "SCL"}),
    "R3": ("Device:R", "10k", "Resistor_SMD:R_0603_1608Metric", 114.3, 76.2, {"1": "+3V3", "2": "ALERT"}),
    "#FLG01": ("power:PWR_FLAG", "PWR_FLAG", "", 50.8, 50.8, {"1": "+3V3"}),
    "#FLG02": ("power:PWR_FLAG", "PWR_FLAG", "", 76.2, 50.8, {"1": "GND"}),
}


def uid(key):
    return str(uuid.uuid5(NS, key))


def block(text, start):
    """The balanced (...) expression beginning at text[start]."""
    depth, quoted, i = 0, False, start
    while True:
        c = text[i]
        if quoted:
            if c == "\\":
                i += 1
            elif c == '"':
                quoted = False
        elif c == '"':
            quoted = True
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if not depth:
                return text[start:i + 1]
        i += 1


def library_text(lib, name):
    """Some builds of KiCad ship one file per library, others one file per symbol."""
    packed = SHARE / "symbols" / f"{lib}.kicad_sym"
    return (packed if packed.exists() else SHARE / "symbols" / f"{lib}.kicad_symdir" / f"{name}.kicad_sym").read_text()


def library_symbol(lib_id):
    """A library symbol as embedded in a schematic, with 'extends' flattened."""
    lib, name = lib_id.split(":")
    text = library_text(lib, name)
    sym = block(text, text.index(f'\t(symbol "{name}"') + 1)
    base = re.search(r'\(extends "([^"]+)"\)', sym)
    if base:
        text = library_text(lib, base[1])
        parent = block(text, text.index(f'\t(symbol "{base[1]}"') + 1)
        for m in re.finditer(r'\(property "([^"]+)"', sym):
            at = parent.find(m[0])
            if at >= 0:
                parent = parent.replace(block(parent, at), block(sym, m.start()))
        sym = parent.replace(f'(symbol "{base[1]}', f'(symbol "{name}')
    return sym.replace(f'(symbol "{name}"', f'(symbol "{lib_id}"', 1)


def pins(sym):
    out = {}
    for m in re.finditer(r"\(pin \w+ \w+", sym):
        b = block(sym, m.start())
        x, y, a = map(float, re.search(r"\(at (\S+) (\S+) (\S+)\)", b).groups())
        out[re.search(r'\(number "([^"]+)"', b)[1]] = (x, y, int(a))
    return out


def write_schematic(upgrade=True):
    root = uid("root")
    libs, body = {}, []
    for ref, (lib_id, value, fp, x, y, nets) in PARTS.items():
        sym = libs.setdefault(lib_id, library_symbol(lib_id))
        hide = " (hide yes)" if ref.startswith("#") else ""
        body.append(
            f'(symbol (lib_id "{lib_id}") (at {x} {y} 0) (unit 1) (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no)'
            f' (uuid "{uid(ref)}")'
            f' (property "Reference" "{ref}" (at {x + 2.54} {y - 15.24 if ref == "U1" else y - 1.27} 0){hide} (effects (font (size 1.27 1.27)) (justify left)))'
            f' (property "Value" "{value}" (at {x + 2.54} {y + 15.24 if ref == "U1" else y + 1.27} 0) (effects (font (size 1.27 1.27)) (justify left)))'
            f' (property "Footprint" "{fp}" (at {x} {y} 0) (hide yes) (effects (font (size 1.27 1.27))))'
            + "".join(f' (pin "{p}" (uuid "{uid(ref + p)}"))' for p in nets)
            + f' (instances (project "{NAME}" (path "/{root}" (reference "{ref}") (unit 1)))))')
        for pin, (px, py, angle) in pins(sym).items():
            x0, y0 = round(x + px, 4), round(y - py, 4)
            dx, dy = {0: (-1, 0), 180: (1, 0), 90: (0, 1), 270: (0, -1)}[angle]
            x1, y1 = round(x0 + dx * 2.54, 4), round(y0 + dy * 2.54, 4)
            turn, just = {(-1, 0): (180, "right"), (1, 0): (0, "left"), (0, 1): (270, "right"), (0, -1): (90, "left")}[dx, dy]
            body.append(f'(wire (pts (xy {x0} {y0}) (xy {x1} {y1})) (stroke (width 0) (type default)) (uuid "{uid("w" + ref + pin)}"))')
            body.append(f'(label "{nets[pin]}" (at {x1} {y1} {turn}) (effects (font (size 1.27 1.27)) (justify {just} bottom)) (uuid "{uid("l" + ref + pin)}"))')
    (HERE / f"{NAME}.kicad_sch").write_text(
        f'(kicad_sch (version 20250114) (generator "eeschema") (generator_version "9.0") (uuid "{root}") (paper "A4")\n'
        f'(title_block (title "I2C temperature sensor (example board)") (rev "A"))\n'
        f'(lib_symbols {" ".join(libs.values())})\n' + "\n".join(body)
        + '\n(sheet_instances (path "/" (page "1"))) (embedded_fonts no))\n')
    if upgrade:  # rewrite in KiCad's own current format, for readable git diffs
        subprocess.run([*KICAD_CLI, "sch", "upgrade", str(HERE / f"{NAME}.kicad_sch")], check=True)


def write_project():
    (HERE / f"{NAME}.kicad_pro").write_text(json.dumps({
        "board": {"design_settings": {"rules": {
            "min_clearance": 0.15, "min_track_width": 0.15, "min_via_diameter": 0.5,
            "min_through_hole_diameter": 0.3, "min_copper_edge_clearance": 0.3, "min_hole_to_hole": 0.25}}},
        "meta": {"filename": f"{NAME}.kicad_pro", "version": 3},
        "net_settings": {"classes": [{
            "name": "Default", "clearance": 0.2, "track_width": 0.25, "via_diameter": 0.6, "via_drill": 0.3}]},
    }, indent=2) + "\n")


# ref: (x, y, rotation)
PLACE = {"J1": (105, 95, 0), "U1": (125, 102.5, 0), "C1": (128.25, 98.3, 0),
         "R1": (110, 95.825, 270), "R2": (113, 95.825, 270), "R3": (116, 95.825, 270)}
# (net, layer, width, points...)
TRACKS = [
    ("+3V3", "F.Cu", .5, (105, 95), (127.475, 95), (127.475, 100.595)),
    ("SDA", "F.Cu", .25, (105, 100.08), (121, 100.08), (121.515, 100.595), (122.525, 100.595)),
    ("SCL", "F.Cu", .25, (105, 102.62), (120.5, 102.62), (121.255, 101.865), (122.525, 101.865)),
    ("ALERT", "F.Cu", .25, (105, 105.16), (119, 105.16), (121.025, 103.135), (122.525, 103.135)),
    ("SDA", "F.Cu", .25, (110, 96.65), (110, 100.08)),
    ("SCL", "F.Cu", .25, (113, 96.65), (113, 98)), ("SCL", "B.Cu", .25, (113, 98), (113, 102.62)),
    ("ALERT", "F.Cu", .25, (116, 96.65), (116, 98)), ("ALERT", "B.Cu", .25, (116, 98), (116, 105.16)),
    ("GND", "F.Cu", .3, (129.025, 98.3), (130.4, 98.3)),
    ("GND", "F.Cu", .3, (127.475, 101.865), (127.475, 104.405)), ("GND", "F.Cu", .3, (127.475, 103.135), (129.4, 103.135)),
    ("GND", "F.Cu", .3, (122.525, 104.405), (122.525, 106)),
]
VIAS = [("SCL", 113, 98), ("SCL", 113, 102.62), ("ALERT", 116, 98), ("ALERT", 116, 105.16),
        ("GND", 130.4, 98.3), ("GND", 129.4, 103.135), ("GND", 122.525, 106)]
OUTLINE = (101, 91, 134, 109)


def write_board():
    import pcbnew as p
    at = lambda x, y: p.VECTOR2I(p.FromMM(x), p.FromMM(y))
    path = str(HERE / f"{NAME}.kicad_pcb")
    Path(path).unlink(missing_ok=True)
    b = p.NewBoard(path)
    nets = {}
    for name in sorted({n for part in PARTS.values() for n in part[5].values()}):
        # Local labels on the root sheet are named "/SDA" in KiCad's netlist.
        nets[name] = p.NETINFO_ITEM(b, "/" + name)
        b.Add(nets[name])
    for ref, (x, y, rot) in PLACE.items():
        lib_id, value, fp_id, *_, pinmap = PARTS[ref]
        lib, name = fp_id.split(":")
        fp = p.FootprintLoad(str(SHARE / "footprints" / f"{lib}.pretty"), name)
        fp.SetFPID(p.LIB_ID(lib, name))
        fp.SetReference(ref)
        fp.SetValue(value)
        fp.SetPath(p.KIID_PATH("/" + uid(ref)))
        b.Add(fp)
        fp.SetPosition(at(x, y))
        fp.SetOrientationDegrees(rot)
        for pad in fp.Pads():
            if pad.GetNumber() in pinmap:
                pad.SetNet(nets[pinmap[pad.GetNumber()]])
    for net, layer, width, *pts in TRACKS:
        for a, z in zip(pts, pts[1:]):
            t = p.PCB_TRACK(b)
            t.SetStart(at(*a)); t.SetEnd(at(*z)); t.SetWidth(p.FromMM(width))
            t.SetLayer(b.GetLayerID(layer)); t.SetNet(nets[net]); b.Add(t)
    for net, x, y in VIAS:
        v = p.PCB_VIA(b)
        v.SetPosition(at(x, y)); v.SetWidth(p.FromMM(.6)); v.SetDrill(p.FromMM(.3)); v.SetNet(nets[net]); b.Add(v)
    x0, y0, x1, y1 = OUTLINE
    r = p.PCB_SHAPE(b, p.SHAPE_T_RECT)
    r.SetStart(at(x0, y0)); r.SetEnd(at(x1, y1)); r.SetLayer(p.Edge_Cuts); r.SetWidth(p.FromMM(.1)); b.Add(r)
    for layer in (p.F_Cu, p.B_Cu):
        z = p.ZONE(b)
        z.SetLayer(layer); z.SetNet(nets["GND"])
        z.AddPolygon(p.VECTOR_VECTOR2I([at(x0 + .5, y0 + .5), at(x1 - .5, y0 + .5), at(x1 - .5, y1 - .5), at(x0 + .5, y1 - .5)]))
        b.Add(z)
    for i, text in enumerate(("3V3", "GND", "SDA", "SCL", "ALT")):
        t = p.PCB_TEXT(b)
        t.SetText(text); t.SetPosition(at(102.4, 95 + 2.54 * i)); t.SetLayer(p.F_SilkS)
        t.SetTextSize(at(.8, .8)); t.SetTextThickness(p.FromMM(.13)); b.Add(t)
    p.ZONE_FILLER(b).Fill(b.Zones())
    p.SaveBoard(path, b)


if __name__ == "__main__":
    write_project()
    write_schematic()
    write_board()
    write_project()  # pcbnew rewrites the project file with its defaults on save
