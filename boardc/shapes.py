"""3D bodies for the pictures. A part that is not drawn cannot be seen to sit the wrong way round.

Where a body comes from, first match wins:
  1. <board>/3d/<footprint name>.step or .wrl: your own
  2. with --easyeda-models: JLCPCB's model, fetched by easyeda2kicad. EasyEDA owns it, so it stays in a folder that git ignores
  3. DRAWN below: simple boxes, for footprints whose model KiCad's library names but does not contain
  4. KiCad's library: the installed one, else the single file from KiCad's own server
  5. a plain box from the footprint's outline, where KiCad's library names a body that does not exist"""
import math
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import library
from .sexp import kid, kids, parse

CACHE = Path(os.environ.get("BOARDC_CACHE", Path.home() / ".cache" / "boardc")) / "3dmodels"
SERVER = "https://gitlab.com/kicad/libraries/kicad-packages3D/-/raw/{}/{}"
TIN, STEEL, BLACK, WHITE, DARK = (.78, .78, .76), (.7, .7, .72), (.13, .13, .14), (.93, .92, .88), (.05, .05, .05)


# --- drawn here ---------------------------------------------------------------------------------------------------
# Boxes in millimetres, in the footprint's own coordinates (y down), with the height above the board:
# x0, y0, z0, x1, y1, z1, colour. Outlines from the footprint, heights from the maker's drawing.

def _rj45():
    return [(-3.58, -4.04, 0, 12.46, 17.2, 13.4, STEEL), (-1.4, 17.2, 2.2, 10.3, 17.26, 9.5, DARK), (1.6, 17.2, 9.5, 7.3, 17.26, 11.2, DARK),
            (-2.9, 17.2, 11.0, -0.3, 17.27, 12.7, (.2, .75, .3)), (9.2, 17.2, 11.0, 11.8, 17.27, 12.7, (.95, .75, .15))]


def _usb_c():
    return [(-4.47, -3.65, 0, 4.47, 3.6, 3.2, TIN), (-4.1, 3.6, .4, 4.1, 3.65, 2.8, DARK), (-3.3, 3.6, 1.35, 3.3, 3.66, 1.95, (.35, .35, .36))]


def _fuse():
    return [(-2.3, -1.345, 0, 2.3, 1.345, 2.69, WHITE), (-3.05, -1.345, 0, -2.3, 1.345, 2.69, TIN), (2.3, -1.345, 0, 3.05, 1.345, 2.69, TIN)]


def _qfn(half, pitch, n, high=0.9):
    out = [(-half, -half, .05, half, half, high, BLACK), (-half + .3, -half + .3, high, -half + .65, -half + .65, high + .01, (.6, .6, .6))]
    for i in range(n):
        a = (i - (n - 1) / 2) * pitch
        for x0, y0, x1, y1 in ((-half - .01, a - .12, -half + .3, a + .12), (half - .3, a - .12, half + .01, a + .12), (a - .12, -half - .01, a + .12, -half + .3), (a - .12, half - .3, a + .12, half + .01)):
            out.append((x0, y0, 0, x1, y1, .2, TIN))
    return out


def _multiwatt15():
    out = [(-1.21, -7.98, 3.6, 18.99, -4.58, 14.3, BLACK), (-1.21, -9.58, 3.6, 18.99, -7.98, 20.8, STEEL), (7.04, -7.98, 16.2, 10.74, -7.95, 19.0, DARK)]
    for i in range(15):
        x, y = 1.27 * i, 0 if i % 2 == 0 else -5.08
        out.append((x - .35, y - .25, -3, x + .35, y + .25, 3.2, TIN))
        out.append((x - .35, min(y, -5.6) - .25, 3.0, x + .35, y + .25, 3.6, TIN))
    return out


DRAWN = {
    "Connector_RJ:RJ45_Hanrun_HR911105A_Horizontal": _rj45,
    "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12": _usb_c,
    "Fuse:Fuse_Littelfuse-NANO2-451_453": _fuse,
    "Package_DFN_QFN:VQFN-24-1EP_4x4mm_P0.5mm_EP2.5x2.5mm": lambda: _qfn(2.0, .5, 6),
    "Package_TO_SOT_THT:TO-220-15_P2.54x5.08mm_StaggerOdd_Lead4.58mm_Vertical": _multiwatt15,
}


# Height above the board in mm, roughly: these boxes show where a part is and which way it looks, not what it is.
HIGH = (("JST_PH", 5.5), ("JST_ZH", 3.7), ("JST_", 3.0), ("TerminalBlock", 10), ("QFN|DFN|SON|LGA|BGA", 0.9), ("TSSOP|SSOP|MSOP", 1.1), ("SOIC|SO-", 1.6), ("SOT|SC-", 1.1), ("_0402", 0.5), ("_0603", 0.8), ("_0805", 1.2), ("_12", 1.6))


def plain(name):
    """A box with the outline of the footprint, its pads as leads, pin 1 marked, and the mouth of a plug dark."""
    fp = library.footprint(name, _extra())
    x0, y0, x1, y1 = fp.body
    h = next((v for k, v in HIGH if re.search(k, name)), 1.5)
    plug = "Horizontal" in name and name.startswith("Connector")
    out = [(x0, y0, .05, x1, y1, h, WHITE if plug else BLACK)]
    pads = [q for q in fp.pads if q.number and q.kind != "np_thru_hole" and not (abs(q.x) < .3 and abs(q.y) < .3 and len(fp.pads) > 4)]
    out += [(q.x - q.w * .4, q.y - q.h * .4, 0, q.x + q.w * .4, q.y + q.h * .4, .15, TIN) for q in pads]
    if plug:
        out.append((x0 + 1, y1, h * .25, x1 - 1, y1 + .02, h * .85, DARK))
    elif pads:
        one = next((q for q in pads if q.number == "1"), pads[0])
        cx, cy = x0 + .5 if one.x < (x0 + x1) / 2 else x1 - .5, y0 + .5 if one.y < (y0 + y1) / 2 else y1 - .5
        out.append((cx - .2, cy - .2, h, cx + .2, cy + .2, h + .02, (.75, .75, .75)))
    return out


def vrml(boxes):
    """KiCad reads VRML in tenths of an inch, with y pointing up."""
    out = ["#VRML V2.0 utf8", "# Simplified body drawn by boardc"]
    for x0, y0, z0, x1, y1, z1, c in boxes:
        mid = ((x0 + x1) / 5.08, -(y0 + y1) / 5.08, (z0 + z1) / 5.08)
        size = (abs(x1 - x0) / 2.54, abs(y1 - y0) / 2.54, abs(z1 - z0) / 2.54)
        rgb = " ".join(f"{v:g}" for v in c)
        out.append("Transform { translation %s children Shape { appearance Appearance { material Material { diffuseColor %s specularColor .2 .2 .2 shininess .3 } } geometry Box { size %s } } }"
                   % (" ".join(f"{v:.5f}" for v in mid), rgb, " ".join(f"{v:.5f}" for v in size)))
    return "\n".join(out) + "\n"


# --- which body a footprint gets ------------------------------------------------------------------------------------

def missing(name, offline=False):
    """Does KiCad's library name a body for this footprint that nobody has? False while we cannot know."""
    m = kid(library.footprint(name, _extra()).raw, "model")
    rel = re.sub(r"^\$\{\w+\}/", "", str(m[1])) if m else ""
    if not rel or (CACHE / rel).exists() or (library.share() / "3dmodels" / rel).exists() or any(os.environ.get(v) and (Path(os.environ[v]) / rel).exists() for v in ("KICAD10_3DMODEL_DIR", "KICAD9_3DMODEL_DIR")):
        return False
    no = CACHE / (rel + ".nobody")
    if no.exists():
        return True
    dead = []
    (CACHE / rel).parent.mkdir(parents=True, exist_ok=True)
    if offline or _download(rel, CACHE / rel, "master", dead) or dead:
        return False
    no.touch()
    return True


def choose(board, folder, easyeda=False, log=print, offline=False):
    """Put the bodies that KiCad's library lacks into <folder>/3d. Returns {footprint: model node for the board file}."""
    out, note, board.plain = {}, [], []
    here = folder / "3d"
    shutil.rmtree(here / "easyeda", ignore_errors=True)
    for name in DRAWN:                                                  # only what this module wrote: other files in there are the user's
        (here / f"{name.split(':')[1]}.wrl").unlink(missing_ok=True)
    for name in dict.fromkeys(p.footprint for p in board.parts.values()):
        short = name.split(":")[1]
        own = next((board.folder / "3d" / f"{short}{e}" for e in (".step", ".stp", ".wrl") if (board.folder / "3d" / f"{short}{e}").exists()), None) if board.folder else None
        if own:
            here.mkdir(parents=True, exist_ok=True)
            shutil.copy(own, here / own.name)
            out[name] = _node(f"3d/{own.name}")
            continue
        code = next((p.lcsc for p in board.parts.values() if p.footprint == name and p.lcsc), "")
        lacking = name in DRAWN or not kid(library.footprint(name, _extra()).raw, "model") and name.split(":")[0] not in ("MountingHole", "TestPoint", "Fiducial")
        if easyeda and code and lacking:
            try:
                file, offset, turn = _easyeda(code, name)
                (here / "easyeda").mkdir(parents=True, exist_ok=True)
                (here / "easyeda" / ".gitignore").write_text("# EasyEDA owns these models: do not publish them\n*\n")
                shutil.copy(file, here / "easyeda" / file.name)
                out[name] = _node(f"3d/easyeda/{file.name}", offset, turn)
                continue
            except (OSError, ValueError) as e:
                note.append(f"{code}: {e}")
        if name in DRAWN:
            here.mkdir(parents=True, exist_ok=True)
            (here / f"{short}.wrl").write_text(vrml(DRAWN[name]()))
            out[name] = _node(f"3d/{short}.wrl")
        elif missing(name, offline):
            here.mkdir(parents=True, exist_ok=True)
            (here / f"{short}.wrl").write_text(vrml(plain(name)))
            out[name] = _node(f"3d/{short}.wrl")
            board.plain.append(name)
    for t in note:
        log(f"  no EasyEDA model for {t}")
    return out


def _extra():
    from .model import library_paths
    return library_paths()


def _node(path, offset=(0, 0, 0), turn=(0, 0, 0)):
    from .sexp import Q
    return ["model", Q("${KIPRJMOD}/" + path), ["offset", ["xyz", *offset]], ["scale", ["xyz", 1, 1, 1]], ["rotate", ["xyz", *turn]]]


def _easyeda(code, name):
    """(file, offset, rotation) of JLCPCB's model, moved from their footprint onto ours."""
    tool = shutil.which("easyeda2kicad") or shutil.which("easyeda2kicad", path=str(Path(sys.executable).parent))
    if not tool:
        raise OSError("easyeda2kicad is not installed. `pip install easyeda2kicad` (a separate program, AGPL)")
    at = CACHE.parent / "easyeda3d" / code
    if not list(at.glob("*.pretty/*.kicad_mod")) or not list(at.glob("*.3dshapes/*.wrl")):
        at.mkdir(parents=True, exist_ok=True)
        r = subprocess.run([tool, "--lcsc_id", code, "--footprint", "--3d", "--overwrite", "--output", str(at / "part.kicad_sym")], capture_output=True, text=True, timeout=120)
        if r.returncode:
            raise OSError((r.stdout + r.stderr).strip()[-200:])
    mod, body = next(iter(at.glob("*.pretty/*.kicad_mod")), None), next(iter(at.glob("*.3dshapes/*.wrl")), None)
    if not mod or not body:
        raise OSError("EasyEDA has no 3D model for it")
    theirs = parse(mod.read_text(encoding="utf-8"))
    m = kid(theirs, "model")
    off, rot = ([float(v) for v in kid(kid(m, k), "xyz")[1:]] for k in ("offset", "rotate"))
    a = [(p[1], float(kid(p, "at")[1]), float(kid(p, "at")[2])) for p in kids(theirs, "pad") if p[1]]
    b = [(p.number, p.x, p.y) for p in library.footprint(name, _extra()).pads if p.number]
    q, dx, dy, worst = align(a, b)
    if worst > 0.6:
        raise ValueError(f"its pads do not match {name} ({worst:.1f} mm apart)")
    c, s = ((1, 0), (0, 1), (-1, 0), (0, -1))[q]
    x, y = off[0], -off[1]                                                     # the offset counts y upwards, pads count it downwards
    x, y = x * c + y * s + dx, -x * s + y * c + dy
    return body, (round(x, 4), round(-y, 4), off[2]), (rot[0], rot[1], (rot[2] - 90 * q) % 360)


def align(theirs, ours):
    """Quarter turns (counter-clockwise) and shift that lay one set of pads on another, and the worst distance left."""
    best = None
    mid = lambda L: (sum(p[0] for p in L) / len(L), sum(p[1] for p in L) / len(L))
    names = {n for n, _, _ in theirs} & {n for n, _, _ in ours}
    for q in range(4):
        c, s = ((1, 0), (0, 1), (-1, 0), (0, -1))[q]
        A = {n: mid([(x * c + y * s, -x * s + y * c) for m, x, y in theirs if m == n]) for n in names}
        B = {n: mid([(x, y) for m, x, y in ours if m == n]) for n in names}
        if not names:
            return 0, 0.0, 0.0, 99.0
        ma, mb = mid(list(A.values())), mid(list(B.values()))
        dx, dy = mb[0] - ma[0], mb[1] - ma[1]
        w = max(math.dist((A[n][0] + dx, A[n][1] + dy), B[n]) for n in names)
        if best is None or w < best[3] - 1e-6:
            best = (q, dx, dy, w)
    return best


# --- KiCad's own models -----------------------------------------------------------------------------------------------

def gather(pcb, version="master", offline=False):
    """Every KiCad model the board file names, in one folder. Returns ({variable: folder}, [names nobody has])."""
    want = {}
    for var, rel in re.findall(r'\(model\s+"\$\{(KICAD\d*_3DMODEL_DIR)\}/([^"]+)"', pcb.read_text(encoding="utf-8")):
        want.setdefault(rel, var)
    installed = [Path(os.environ[v]) for v in set(want.values()) if os.environ.get(v)] + [library.share() / "3dmodels"]
    lost, dead = [], []

    def one(rel):
        to = CACHE / rel
        if to.exists():
            return
        to.parent.mkdir(parents=True, exist_ok=True)
        have = next((d / rel for d in installed if (d / rel).exists()), None)
        if have:
            shutil.copy(have, to)
        elif offline or len(dead) > 2 or not _download(rel, to, version, dead):       # three failures in a row of the network, not of a file: stop asking
            lost.append(rel)
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(one, sorted(want)))
    return {v: CACHE for v in set(want.values())}, sorted(lost)


def _download(rel, to, version, dead):
    for tag in dict.fromkeys((version, "master")):
        try:
            with urllib.request.urlopen(SERVER.format(tag, urllib.parse.quote(rel)), timeout=20) as r:
                data = r.read()
        except urllib.error.HTTPError:                           # the server answers, it just has no such file
            continue
        except OSError:
            dead.append(rel)
            return False
        if data[:12] == b"ISO-10303-21":                     # a STEP file, not an error page
            part = to.with_suffix(".part")
            part.write_bytes(data)
            part.replace(to)
            return True
    return False
