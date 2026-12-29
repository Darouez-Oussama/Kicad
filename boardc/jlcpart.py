"""JLCPCB's own record of a part, used as an independent witness.

For an order code, JLCPCB places the EasyEDA footprint of that code. If its pads, laid over the KiCad footprint, land on the pads
with the same numbers, then the package, the pin order and the rotation are right. This module measures that, and keeps only
the result. The downloaded records are copyrighted by EasyEDA, so they stay in a cache on your machine and out of git."""
import json
import math
import os
import re
import time
import urllib.request
from collections import defaultdict
from pathlib import Path

from . import library

UNIT = 0.254                    # EasyEDA draws in units of 10 mil
URL = "https://easyeda.com/api/products/{}/components?version=6.4.19.5"
CACHE = Path(os.environ.get("BOARDC_CACHE", Path.home() / ".cache" / "boardc")) / "easyeda"
SHARED = Path(__file__).with_name("jlc.lock.json")
CATHODE, ANODE = {"K", "C", "CATHODE", "-", "NEG", "CATH", "KA"}, {"A", "ANODE", "+", "POS"}


def fetch(code, wait=0.4):
    """The raw record, from the cache or from EasyEDA. Raises OSError when neither works."""
    path = CACHE / f"{code}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    req = urllib.request.Request(URL.format(code), headers={"User-Agent": "boardc", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.loads(r.read().decode("utf-8"))
    time.sleep(wait)                                    # be a polite guest
    if not data.get("success", True) or not data.get("result"):
        raise OSError(f"EasyEDA has no record of {code}")
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data["result"]), encoding="utf-8")
    return data["result"]


def read(rec):
    """pads [(number, x, y)], pin names {number: name}, facts. Millimetres from JLCPCB's placement origin, y down."""
    d = rec["packageDetail"]["dataStr"]
    hx, hy = float(d["head"]["x"]), float(d["head"]["y"])
    pads = []
    for s in d["shape"]:
        if s.startswith("PAD~"):
            f = s.split("~")
            pads.append((f[8], (float(f[2]) - hx) * UNIT, (float(f[3]) - hy) * UNIT))
    names, spot, tri = {}, {}, None
    for s in rec.get("dataStr", {}).get("shape", []):
        if s.startswith("P~"):
            seg = s.split("^^")
            try:
                f = seg[0].split("~")
                names[f[3]] = seg[3].split("~")[4].strip()
                spot[f[3]] = (float(f[4]), float(f[5]))
            except (IndexError, ValueError):
                pass
        elif s.startswith("PT~") and tri is None:
            nums = re.findall(r"-?\d+\.?\d*", s.split("~")[1])
            if len(nums) == 6:
                v = list(map(float, nums))
                tri = [(v[0], v[1]), (v[2], v[3]), (v[4], v[5])]
    if tri and len(spot) == 2 and not any(n.upper() in CATHODE | ANODE for n in names.values()):
        # a diode drawn without names: the tip of the triangle points at the cathode
        for i in range(3):
            a, b = [tri[j] for j in range(3) if j != i]
            if abs(a[0] - b[0]) < 1e-6 or abs(a[1] - b[1]) < 1e-6:
                cat = min(spot, key=lambda n: math.dist(spot[n], tri[i]))
                names = {n: "K" if n == cat else "A" for n in spot}
    para = rec.get("dataStr", {}).get("head", {}).get("c_para", {})
    facts = dict(mpn=para.get("Manufacturer Part", rec.get("title", "")), maker=para.get("Manufacturer", ""), package=para.get("package", rec["packageDetail"].get("title", "")),
                 kind=para.get("JLCPCB Part Class", ""))
    return pads, names, facts


def spin(x, y, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return x * c + y * s, -x * s + y * c


def measure(rec, footprint, pins, polar, spare=()):
    """Lay JLCPCB's pads over the KiCad footprint.

    pins: {number: name} of the KiCad symbol. polar: the part has a polarity. spare: pads of theirs that ours leaves out on purpose. Returns a dictionary of facts."""
    fp = library.footprint(footprint, _extra())
    theirs, names, facts = read(rec)
    theirs = [q for q in theirs if q[0] not in spare]
    ours = defaultdict(list)
    for p in fp.pads:
        if p.number and p.kind != "np_thru_hole":
            ours[p.number].append((p.x, p.y))
    mid = lambda L: (sum(q[0] for q in L) / len(L), sum(q[1] for q in L) / len(L))
    K = {n: mid(v) for n, v in ours.items()}
    E = defaultdict(list)
    for n, x, y in theirs:
        E[n].append((x, y))
    E = {n: mid(v) for n, v in E.items() if n}
    note = ""
    merged = _merged(set(K), set(E), pins, names) or _covered(fp, theirs, K, E, pins, names)
    if merged:                                           # power packages: one drain pad here, four and a cooling pad there
        return dict(**facts, footprint=footprint, **_onto(fp, theirs, K, E, merged), pads=len(E), names_differ=[])
    if polar and len(K) == 2 and len(E) == 2:           # pad 1 of KiCad is the cathode of a diode and the plus of a capacitor
        want = {n: pins.get(n, "").upper() for n in K}
        k_cat = next((n for n, v in want.items() if v in CATHODE), None)
        e_cat = next((n for n, v in names.items() if v.upper() in CATHODE and n in E), None) or next((next(m for m in E if m != n) for n, v in names.items() if v.upper() in ANODE and n in E), None)
        if k_cat and e_cat:
            k_other, e_other = next(n for n in K if n != k_cat), next(n for n in E if n != e_cat)
            E = {k_cat: E[e_cat], k_other: E[e_other]}
        elif k_cat:
            note = "polarity not stated in JLCPCB's record: look at the preview"
    common = [n for n in K if n in E]
    byshape = set(K) != set(E)
    loose = [(p.x, p.y) for p in fp.pads if not p.number and p.kind != "np_thru_hole" and is_copper(p)]          # shells and tabs that KiCad leaves without a number
    if byshape and set(K) < set(E) and len(common) >= 3 and loose:
        byshape = False
    best = None
    if not byshape:
        for th in (0, 90, 180, 270):
            R = {n: spin(*E[n], th) for n in common}
            t = tuple(sum(K[n][i] - R[n][i] for n in common) / len(common) for i in (0, 1))
            err = max(math.dist((R[n][0] + t[0], R[n][1] + t[1]), K[n]) for n in common)
            if best is None or err < best[0] - 1e-6:
                best = (err, th, t)
    else:                                                # numbering differs: fit the pattern itself
        A, B = [q for v in ours.values() for q in v], [(x, y) for _, x, y in theirs]
        ca = mid(A)
        for th in (0, 90, 180, 270):
            R = [spin(*q, th) for q in B]
            cb = mid(R)
            t = (ca[0] - cb[0], ca[1] - cb[1])
            err = max(min(math.dist((x + t[0], y + t[1]), a) for a in A) for x, y in R)
            if best is None or err < best[0] - 1e-6:
                best = (err, th, t)
        more = sorted(set(E) - set(K))
        note = (note + (f" their footprint also has pad {', '.join(more)}, and ours has no copper there. Choose a KiCad footprint with that pad, or, if the maker allows to leave it out, write spare = {json.dumps(more)} into parts.toml"
                        if more and set(K) < set(E) and len(common) >= 3 else " pads are numbered differently, matched by position")).strip()
    if not byshape and len(common) < len(E):             # what they number and we do not must still meet a pad
        R = [(x, y) for n, x, y in theirs if n and n not in K for x, y in [spin(x, y, best[1])]]
        best = (max([best[0]] + [min(math.dist((x + best[2][0], y + best[2][1]), a) for a in loose) for x, y in R]), *best[1:])
        note = (note + " the shell has no number in KiCad, matched by position").strip()
    # do the pin names agree?
    odd = []
    if len(K) > 2 and not byshape:
        for n in common:
            a, b = clean(pins.get(n, "")), clean(names.get(n, ""))
            if a and b and a != n and b != n and not (a in b or b in a or _alike(a, b)):
                odd.append(f"{n}: {pins.get(n)} / {names.get(n)}")
    pitch = min((math.dist(p, q) for i, p in enumerate(K.values()) for q in list(K.values())[i + 1:]), default=1)
    ok = best[0] < max(0.35, pitch * 0.45) and not ("polarity" in note)
    return dict(**facts, footprint=footprint, rot=best[1], dx=round(best[2][0], 3), dy=round(best[2][1], 3), worst=round(best[0], 3), pads=len(E), ok=ok, note=note, names_differ=odd[:12])


def clean(s):
    return re.sub(r"[^A-Z0-9+\-]", "", re.sub(r"~\{|\}|_\{", "", s.upper()))


def is_copper(q):
    """Some footprints draw openings of the paste stencil as pads of their own."""
    return any(l.endswith(".Cu") for l in q.layers)


def _merged(ours, theirs, pins, names):
    """{their number: ours} where several of their pads are one of ours, told by the function of the pins. Empty when that is not certain."""
    extra = theirs - ours
    if not extra or not ours < theirs or len(ours) < 3:
        return {}
    to = {}
    for n in extra:
        same = {k for k in ours if clean(names.get(n, "")) and clean(names.get(n, "")) == clean(pins.get(k, ""))}
        if len(same) != 1:
            return {}
        to[n] = same.pop()
    return {**to, **{k: k for k in set(to.values())}} if len(ours - set(to.values())) >= 3 else {}


def _covered(fp, theirs, K, E, pins, names):
    """The same, told by where they lie: every pad that only they number stands on one large pad of ours. Power packages have one drain here, and five there."""
    extra, one = set(E) - set(K), [n for n in K if n in E]
    if not extra or not set(K) < set(E) or len(one) < 3:
        return {}
    big = max((q for q in fp.pads if q.number and q.kind != "np_thru_hole"), key=lambda q: q.w * q.h).number
    single = [n for n in one if n != big]
    if len(single) < 3:
        return {}
    says = {clean(names.get(n, "")) for n in extra} - {"", *extra, clean(pins.get(big, "")), "EP", "PAD", "NC"}
    if says & {clean(v) for v in pins.values()}:             # they call one of these pads by the name of another pin: another part in the same case
        return {}
    to = {**{n: big for n in extra}, big: big}
    return to if _onto(fp, theirs, K, E, to)["ok"] else {}


def _onto(fp, theirs, K, E, merged):
    """Fit the pads that are single on both sides, then every merged one has to land on its big pad."""
    one = [n for n in K if n not in merged]
    best = None
    for th in (0, 90, 180, 270):
        R = {n: spin(*E[n], th) for n in one}
        t = tuple(sum(K[n][i] - R[n][i] for n in one) / len(one) for i in (0, 1))
        err = max(math.dist((R[n][0] + t[0], R[n][1] + t[1]), K[n]) for n in one)
        for n, x, y in theirs:
            if n in merged:
                u, v = spin(x, y, th)
                err = max(err, min(math.hypot(max(0, abs(u + t[0] - q.x) - w / 2), max(0, abs(v + t[1] - q.y) - h / 2)) for q in fp.pads if q.number == merged[n]
                                   for w, h in [(q.w, q.h) if round(q.angle / 90) % 2 == 0 else (q.h, q.w)]))
        if best is None or err < best[0] - 1e-6:
            best = (err, th, t)
    return dict(rot=best[1], dx=round(best[2][0], 3), dy=round(best[2][1], 3), worst=round(best[0], 3), ok=best[0] < 0.35, note=f"their pads {', '.join(sorted(n for n in merged if merged[n] != n))} are part of one pad here")


def _alike(a, b):
    same = [{"GND", "VSS", "VSSA", "EP", "AGND", "DGND", "PAD", "EXP", "GNDA"}, {"VCC", "VDD", "VDDA", "V+", "VS", "VIN", "IN", "VI", "VDD33"}, {"VOUT", "OUT", "VO"}, {"D", "DRAIN"}, {"S", "SOURCE"},
            {"G", "GATE"}, {"BST", "BOOT", "CB"}, {"ADJ", "GND"}]
    return any(a in g and b in g for g in same)


def _extra():
    from .model import library_paths
    return library_paths()


def same_part(p, mpn, says=None):
    """Is the part behind the order code the part we mean? Returns a complaint, or ''.

    Chips: the maker's name must agree. Resistors and capacitors: the value is read out of the maker's code, or where that tells nothing it is `says`, from the listing."""
    squash = lambda t: re.sub(r"[^A-Z0-9]", "", t.upper())
    if p.symbol in ("Device:R", "Device:C") and "/" not in p.mpn and " " in p.mpn:
        want = _number(p.value)
        got = _coded(mpn, p.symbol[-1])
        got = says if got is None else got
        if got is None:
            return f"cannot read a value from {mpn!r}"
        return "" if abs(got - want) <= 0.011 * max(want, 1e-15) else f"{mpn} is {got:.3g}, not {p.value}"
    a, b = squash(p.mpn), squash(mpn)
    n = min(len(a), len(b))
    return "" if n >= 4 and a[:n] == b[:n] else f"the code belongs to {mpn}, not to {p.mpn}"


def _listed(code):
    """What JLCPCB's catalogue says about the value of a resistor or capacitor. None when it cannot be asked."""
    from . import learn
    try:
        row = next((r for r in learn.search(code, 5)[1] if r["componentCode"] == code), {})
    except (OSError, ValueError, KeyError):
        return None
    text = next((str(a["attribute_value_name"]) for a in row.get("attributes") or [] if a["attribute_name_en"] in ("Resistance", "Capacitance")), "")
    m = re.match(r"([\d.]+)\s*([pnuµμmkM]?)(?:Ω|F|ohm)", text)
    return _number(m[1] + m[2].replace("µ", "u").replace("μ", "u")) if m else None


def _number(text):
    m = re.match(r"([\d.]+)([pnumkM]?)", text)
    return float(m[1]) * {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "": 1, "k": 1e3, "M": 1e6}[m[2]]


def _coded(mpn, kind):
    """Value hidden in a passive's order name: 0603WAF1002T5E -> 10000, CL21A106KAYNNNE -> 10e-6."""
    if kind == "R":
        m = re.search(r"W[A-Z\d]?F(\d{3})([\dJKL])T[45C]E", mpn)          # 0402WGF, 0603WAF, 0805W8F, 1206W4F, 25121WF
        if m:
            return int(m[1]) * {"J": 0.1, "K": 0.01, "L": 0.001}.get(m[2]) if m[2] in "JKL" else int(m[1]) * 10.0 ** int(m[2])
        m = re.search(r"(?<!\d)(\d{0,3})R(\d{2,3})(?=\D|$)", mpn)          # shunts: R010, 0R01
        return float(f"0.{m[2]}") if m and not int(m[1] or 0) else None          # 2R010 may be 2 W and 10 mohm: the catalogue knows
    m = re.search(r"(?:^CL\d{2}[A-Z]|X7R|X5R|X7R\d?B{1,2}|NPO|COG)\D{0,3}?(\d{3})(?=[A-Z]|$)", mpn) or re.search(r"^\d{4}[A-Z]{1,2}(\d{3})[A-Z]\d{3}", mpn) or re.search(r"[A-Z](\d{3})$", mpn) or re.search(r"[A-Z\d](\d{3})[JKM][A-Z\d]*$", mpn)
    return int(m[1][:2]) * 10.0 ** int(m[1][2]) * 1e-12 if m else None


def lock(folder=None):
    """Measured facts: ours, then the project's own on top. Key: order code | footprint."""
    out = json.loads(SHARED.read_text()) if SHARED.exists() else {}
    if folder and (Path(folder) / "jlc.lock.json").exists():
        out.update(json.loads((Path(folder) / "jlc.lock.json").read_text()))
    return out


def key(p):
    return f"{p.lcsc}|{p.footprint.split(':')[1]}" + (f"|without {','.join(p.spare)}" if p.spare else "")


def is_polar(p):
    return p.ref[0] == "D" or p.symbol in ("Device:C_Polarized", "Device:D_Zener") or "LED" in p.ref


def survey(board, log=print, shared=False):
    """Measure every part of a board that has an order code. Returns the lock, and writes it to the project."""
    path = SHARED if shared else board.folder / "jlc.lock.json"
    known, mine = lock(board.folder), json.loads(path.read_text()) if path.exists() else {}
    seen = set()
    for p in board.parts.values():
        if not p.lcsc or p.assemble == "none" or key(p) in seen:
            continue
        seen.add(key(p))
        if key(p) in known:
            continue
        try:
            rec = fetch(p.lcsc)
        except OSError as e:
            log(f"  {p.lcsc} ({p.value}): not measured, {e}")
            continue
        try:
            m = measure(rec, p.footprint, {q.number: q.name for q in p.sym.pins}, is_polar(p), p.spare)
        except (KeyError, ValueError, IndexError, TypeError) as e:
            log(f"  {p.lcsc} ({p.value}): record not understood, {type(e).__name__} {e}")
            continue
        m["on"] = time.strftime("%Y-%m-%d")
        if p.symbol in ("Device:R", "Device:C") and _coded(m["mpn"], p.symbol[-1]) is None:
            m["says"] = _listed(p.lcsc)
        mine[key(p)] = known[key(p)] = m
        log(f"  {p.lcsc} {m['mpn']}: {'ok' if m['ok'] else 'CHECK'}, turn {m['rot']}, worst pad {m['worst']} mm {m['note']}" + (f", names differ {m['names_differ'][:4]}" if m["names_differ"] else ""))
    if mine:
        path.write_text(json.dumps(mine, indent=1, sort_keys=True) + "\n")
    return known
