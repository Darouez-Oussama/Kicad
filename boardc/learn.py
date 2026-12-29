"""A part that this tool has never seen, in a minute: what the market has, and a first card out of the datasheet.

The library is small, and a designer in a hurry takes what is in it. So the way to any other part has to be as short:

    boardc find "Brushed DC Motor Drivers"          what JLCPCB can solder today: stock, price, figures. The library is only marked, never put first
    boardc learn DRV8871DDAR boards/mine            symbol, footprint, order code, datasheet, and a draft of the card with the page of every figure

The draft is typed by a machine that reads tables and understands nothing. It carries draft = true, and the bench refuses it until somebody has compared it with the pages. What the
machine could not place stands beside it as a comment, with its page, so that the PDF needs to be opened only where it matters."""
import functools
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

from pcbgate import kicad

from . import bench, catalogue, datasheets, jlcpart, library
from .model import DesignError, add_library, library_paths

DASH = str.maketrans({"–": "-", "−": "-", "‑": "-", "—": "-", "µ": "u", "μ": "u", "Ω": "ohm", "\u2126": "ohm", "Θ": "θ"})
MODELS = [(r"^MCU_|^RF_Module", "mcu"), (r"^Regulator_Linear", "ldo"), (r"^Regulator_Switching", "buck"), (r"^Transistor_FET", "nmos"), (r"^Transistor_BJT", "npn"), (r"^Transistor_Array", "sink"), (r"^Relay$", "relay"), (r"^Isolator", "opto"),
          (r"^Driver_Motor", "bridge")]
SHELVES = [(r"Opto|Photocoupler|Phototransistor|Reflective", "opto"), (r"Relay", "relay"), (r"Darlington|Transistor Array", "sink"), (r"MOSFET", "nmos"), (r"Microcontroller|WiFi Modules", "mcu"),
           (r"LDO|Linear Voltage", "ldo"), (r"DC-DC Converters|Switching Regul|Buck", "buck"), (r"Bipolar", "npn")]          # for a symbol that was converted, the name of the shop's shelf
MORE = {"opto": ["channels = [[1, 2, 4, 3]]          # one for each channel: anode, cathode, collector, emitter", "vf = [1.0, 1e-3, 1.4, 0.02]          # volts, amps, volts, amps: the highest that is guaranteed",
                 "ctr = 0.5          # the lowest current transfer ratio, less what it loses with age", "amps = 0.05          # most through the lamp", "vce = 80.0", "vr = 6.0          # what the lamp stands backwards"],
        "relay": ["coil = { pins = [1, 2], volts = 12.0, ohm = 400.0, least = 9.0, most = 15.6 }          # least: where it surely pulls in",
                  "contacts = [[3, 4, 5]]          # one for each contact: common, normally open, normally closed or 0", "amps = 10.0          # through a contact"],
        "sink": ["channels = [[1, 16], [2, 15]]          # input and output of each", 'com = "COM"          # the pin of the diodes, if there are any', "on = 2.4          # volts at an input that surely switch it on",
                 "ohm = 4.0          # what a switched-on output is like, at your current", 'input = "10k"          # the resistance of an input'],
        "bridge": ['outputs = { pins = "OUT*", drop = 0.05, ohm = 0.5, survives = 3.0, seconds = 1e-6, protected = true, diodes = 1.0 }']}


# --- the market --------------------------------------------------------------------------------------------------------------------

def search(words, most=100):
    """JLCPCB's catalogue, the fullest shelf first."""
    ask = json.dumps(dict(keyword=words, currentPage=1, pageSize=most, searchSource="search", sortMode="STOCK_SORT", sortASC="DESC")).encode()
    page = (json.loads(datasheets._get(datasheets.CATALOGUE, ask)).get("data") or {}).get("componentPageInfo") or {}
    return page.get("total") or 0, page.get("list") or []


def price(row, n=10):
    steps = row.get("componentPrices") or []
    return next((s["productPrice"] for s in reversed(steps) if s["startNumber"] <= n), steps[0]["productPrice"] if steps else None)


def facts(row):
    """The figures that JLCPCB prints beside a part, without those that say nothing."""
    dull = ("Operating Temperature", "Technology", "Quiescent", "Ground Pin", "Number of Pins")
    return ", ".join(f"{a['attribute_name_en']} {a['attribute_value_name']}" for a in row.get("attributes") or [] if a["attribute_value_name"] not in ("-", "", None) and not a["attribute_name_en"].startswith(dull))


def find(words, most=15):
    """(how many there are, [lines]). Parts that are on the shelf."""
    total, rows = search(words)
    there = [r for r in rows if r.get("stockCount")]
    known, own = {k.upper() for k in catalogue.table()}, bench.cards()
    out = []
    for r in there[:most]:
        name = r["componentModelEn"]
        sign = "card" if name in own else "listed" if name.upper() in known else "symbol" if symbols(name) else ""
        cost = price(r)
        out.append((name, r["componentCode"], r["stockCount"], cost, "basic" if r.get("componentLibraryType") == "base" else "ext", r.get("componentSpecificationEn") or "", sign, facts(r)))
    kinds = list(dict.fromkeys(r.get("componentTypeEn") for r in rows if r.get("componentTypeEn")))
    if not there and " " in words:                           # the catalogue wants every word, so ask with one and offer the names of its shelves
        for w in sorted(words.split(), key=len, reverse=True)[:2]:
            kinds += [r.get("componentTypeEn") for r in search(w.rstrip("s"), 50)[1] if r.get("componentTypeEn")]
    return total, out, list(dict.fromkeys(kinds))[:8]


def _digits(ohm):
    """The four characters that Uniroyal puts into the name of a 1 % resistor: 43.2k is 4322, 49.9 is 499J."""
    for power, sign in ((-2, "K"), (-1, "J"), *((n, str(n)) for n in range(7))):
        x = ohm / 10 ** power
        if 99.95 <= x < 999.5 and abs(x - round(x)) < 1e-6 * x + 1e-9:
            return f"{round(x)}{sign}"
    return ""


def chip(kind, size, value, volts=0.0):
    """(order code, rated volts, name) of an ordinary resistor or ceramic capacitor, the one with the fullest shelf. "" where there is none."""
    x = bench.number(value)
    if kind == "R" and 0 < x < 0.5:                          # a shunt: every maker has his own names, so by its attributes
        rows, watts = [], {"0805": 0.125, "1206": 0.25, "2010": 0.5, "2512": 1.0}.get(size, 0)
        for r in search(f"{size} {x * 1000:g}mΩ {'2W' if size == '2512' else ''}".strip(), 40)[1]:
            said = {a["attribute_name_en"]: str(a["attribute_value_name"]) for a in r.get("attributes") or []}
            if said.get("Resistance") == f"{x * 1000:g}mΩ" and r.get("componentSpecificationEn") == size and "Sense" in said.get("Type", "") and "±1%" in said.get("Tolerance", ""):
                rows.append(r)
    elif kind == "R":
        name = {"0402": "0402WGF{}TCE", "0603": "0603WAF{}T5E", "0805": "0805W8F{}T5E", "1206": "1206W4F{}T5E", "1210": "1210W2F{}T5E", "2010": "2010W2F{}T4E", "2512": "25121WF{}T4E"}[size].format(_digits(x) if x else "0000")
        rows = [r for r in search(name, 5)[1] if r["componentModelEn"].upper() == name.upper()]
    else:
        text = next(f"{x / m:.4g}{u}F" for u, m in (("u", 1e-6), ("n", 1e-9), ("p", 1e-12)) if x >= m * 0.999)
        rows = []
        for r in search(f"{text} {size}", 100)[1]:
            said = {a["attribute_name_en"]: str(a["attribute_value_name"]) for a in r.get("attributes") or []}
            if said.get("Capacitance") != text or r.get("componentSpecificationEn") != size or not re.search(r"C0G|NP0" if x < 1e-9 else r"X[57R][RST]", said.get("Temperature Coefficient", "")):
                continue
            m = re.match(r"([\d.]+)(k?)V", next((v for k, v in said.items() if "Voltage" in k), ""))
            r["volts"] = float(m[1]) * (1000 if m[2] else 1) if m else 0.0
            if r["volts"] >= volts:
                rows.append(r)
    best = max((r for r in rows if r["stockCount"] > 1000), key=lambda r: (r.get("componentLibraryType") == "base", r["stockCount"]), default=None)
    return (best["componentCode"], best.get("volts", 0.0), best["componentModelEn"]) if best else ("", 0.0, "")


def stock(b):
    """Order codes for the values that the library does not have, into stock.toml beside board.py. [lines]"""
    import tomllib
    path, out = b.folder / "stock.toml", []
    have = tomllib.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    for p in b.parts.values():
        size = re.search(r"_(0402|0603|0805|1206|1210|1812|2010|2512)_", p.footprint)
        if not re.match(r"[RC]\d", p.ref) or p.lcsc or p.assemble != "jlc":
            continue
        if not size:
            out.append(f"{p.ref} ({p.value}): not a chip of a usual size. Look for it with `boardc find`, and learn it")
            continue
        if p.value in have.get(p.ref[0] + size[1], {}):
            continue
        need = 1.25 * max((max(map(abs, b.nets[n].v)) for n in p.pins.values()), default=0) if p.ref[0] == "C" else 0.0
        if " " in p.value and p.ref[0] == "C":
            need = max(need, float(re.sub(r"[^\d.]", "", p.value.split()[1]) or 0))
        code, volts, name = chip(p.ref[0], size[1], p.value.split()[0], need)
        if not code:
            out.append(f"{p.value} in {size[1]}: nothing suitable in stock" + (f" for {need:.0f} V" if need else "") + ". Another size, or a value of the E24 or E96 series")
            continue
        shelf = have.setdefault(p.ref[0] + size[1], {})
        shelf[p.value] = code
        shelf.setdefault("seen", {}).setdefault("jlc", []).append(p.value)
        if volts:
            shelf.setdefault("volts", {})[p.value] = volts
        out.append(f"{p.value} in {size[1]}: {code} {name}" + (f", {volts:g} V" if volts else ""))
    show = lambda v: json.dumps(v) if not isinstance(v, float) else f"{v:g}"
    text = "# Order codes that `boardc stock` found in JLCPCB's catalogue. It writes this file: put parts of your own into parts.toml\n"
    for shelf, rows in sorted(have.items()):
        text += f"\n[{shelf}]\n" + "".join(f"{json.dumps(k)} = {show(v)}\n" for k, v in rows.items() if not isinstance(v, dict))
        text += "".join(f"[{shelf}.{t}]\n" + "".join(f"{json.dumps(k)} = {show(v)}\n" for k, v in rows[t].items()) for t in ("volts", "seen") if t in rows)
    if have:
        path.write_text(text, encoding="utf-8")
        catalogue.add_file(path)
    return out


def untested(b):
    """Chips that came out of the library of this tool, and that nobody compared with others. Not wrong, but not chosen either."""
    ours = catalogue.shipped()
    had = {part for _, part, _ in b.compared}
    return list(dict.fromkeys(p.mpn for p in b.parts.values() if re.match(r"U\d", p.ref) and p.mpn in ours and p.mpn not in had and p.value not in had and (bench.card(b, p) or {}).get("model") != "array"))


# --- KiCad's shelf -------------------------------------------------------------------------------------------------------------------

@functools.lru_cache(None)
def _names():
    """[(library, symbol)] of every symbol that KiCad and the project have."""
    out = []
    for root in [*library_paths(), library.OWN, library.share() / "symbols"]:
        for d in sorted(Path(root).glob("*.kicad_symdir")):
            out += [(d.name.removesuffix(".kicad_symdir"), f.stem) for f in d.glob("*.kicad_sym")]
        for f in sorted(Path(root).glob("*.kicad_sym")):
            out += [(f.stem, n) for n in re.findall(r'^(?:\t| {2})\(symbol "([^"]+)"', f.read_text(encoding="utf-8"), re.M)]
    return out


def base(name):
    """The part of an order name that the datasheet must speak of: STM32G431 of STM32G431CBT6, DRV8871 of DRV8871DDAR."""
    m = re.match(r"(?:ESP32-[A-Z]\d+|[A-Z]+\d+(?:[A-Z]{1,2}\d+)?)", name.upper())
    return m[0] if m and len(m[0]) >= 4 else re.sub(r"[^A-Z0-9]", "", name.upper())[:6]


def symbols(name):
    """KiCad's symbols for this order name, the best first. A small x in a symbol's name stands for any letter."""
    want, out = re.sub(r"[^A-Z0-9]", "", name.upper()), []
    least = len(re.sub(r"[^A-Z0-9]", "", base(name)))
    for lib, sym in _names():
        s = re.sub(r"[^A-Za-z0-9]", "", sym)
        if len(s) >= 4 and re.match(re.escape(sym) + r"[^A-Za-z0-9]", name, re.I):          # "G5NB" for a G5NB-1A-E, but never LM35 for an LM358
            out.append((len(s), 0, f"{lib}:{sym}"))
            continue
        if s[:3].upper() != want[:3] and "x" not in s[:3]:
            continue
        n = 0
        for a, z in zip(s, want):
            if a != "x" and a.upper() != z:
                break
            n += 1
        if n >= least and (n == len(s) or n == len(want)):
            out.append((n, -abs(len(s) - len(want)), f"{lib}:{sym}"))
    return [s for *_, s in sorted(out, reverse=True)]


# --- reading the PDF -------------------------------------------------------------------------------------------------------------------

def paged(path, layout=True):
    text = subprocess.run(["pdftotext", *(["-layout"] if layout else []), str(path), "-"], capture_output=True, text=True).stdout
    return [t.translate(DASH) for t in text.split("\f")]


def speaks_of(pages, name):
    """Is this the sheet of the part? A shop has linked that of a relative before."""
    return re.sub(r"[^A-Z0-9]", "", base(name)) in re.sub(r"[^A-Z0-9\n]", "", "\n".join(pages[:4]).upper())


HEADS = [("abs", r"(?i)absolute\s+max"), ("run", r"(?i)recommended\s+operating|^\W*[\d.]*\s*(general\s+)?operating\s+(conditions|ratings|range)"), ("heat", r"(?i)thermal\s+(information|resistance|characteristics|data|metric)"),
         ("electric", r"(?i)^\W*[\d.]*\s*(electrical|dc|static)\s+(electrical\s+)?(characteristics|specifications)"),
         ("", r"(?i)^\W*[\d.]*\s*(ac|dynamic|switching|typical)\s+(electrical\s+)?characteristics|esd\s+ratings|timing\s+(requirements|characteristics)|detailed\s+description|^\s*\d+(\.\d+)*\s+overview|pin\s+(configuration|functions)|ordering")]
NUMBER = r"[+-]?\d+(?:\.\d+)?"
LEVEL = rf"(?:[A-Z][A-Z0-9_]*(?:\([A-Z0-9]+\))? ?[+-] ?\d+(?:\.\d+)?|{NUMBER})"


@functools.lru_cache(8)
def rows(path):
    """[(section, page, label, least, most, unit, line)] of the tables that hold limits. least and most are texts, "" where there is none."""
    out, where, cols, since = [], "", {}, 0
    for n, text in enumerate(paged(path), 1):
        if n > since + 1:                                    # a table goes over to the next page, and no further
            where = ""
        for line in text.split("\n"):
            if not line.strip() or len(line) > 400 or re.search(r"(?i)submit|copyright|www\.", line):
                continue
            if re.search(r"(\. ?){4}", line):                 # dots lead to a figure with its unit in one maker's tables, and to a page number in every table of contents
                if not re.search(r"\d ?(V|A|mA|W|mW|°C)\W*$", line):
                    continue
                line = re.sub(r"(\. ?){4,}", "   ", line)
            head = next((k for k, pat in HEADS if re.search(pat, line)), None)
            if head is not None and len(re.findall(NUMBER, line)) <= 4 and len(line.strip()) < 110 and not re.search(r"(?i)\b(see|exceed|beyond|under|within|indicated|exposure|revision|added|changed|listed)\b", line) and not (head == "run" and re.search(r"(?i)\b(over|unless)\b", line)):
                where, cols, since = head, {}, n
                continue
            spots = {k: m.start() + len(m[0]) / 2 for k, pat in (("min", r"(?i)\bmin\b\.?|\bminimum\b"), ("typ", r"(?i)\btyp\b\.?|\bnom\b"), ("max", r"(?i)\bmax\b\.?|\bmaximum\b"), ("value", r"(?i)\bvalues?\b|\bratings?\b|\blimits?\b"), ("unit", r"(?i)\bunits?\b"))
                     if (m := re.search(pat, line))}
            if "max" in spots and ("min" in spots or "unit" in spots) or "value" in spots and "unit" in spots:
                cols = spots
                continue
            if not where or re.match(r"\s*(\(\d+\)|\d\.|note)\s", line, re.I):
                continue
            unit = re.search(r"(?:(?<![\w.])|(?<=\d))(mV|V|mA|uA|A|W|mW|°C/W|K/W|°C|ohm|mohm|kohm)\s*$", line)
            least = most = ""
            if m := re.search(rf"((?:(?:VSS|GND|AGND) ?)?{NUMBER}|(?:VSS|GND|AGND) ?[+-] ?\d+(?:\.\d+)?)\s*V?\s*(?:to|~|\.\.\.?|…)\s*({LEVEL})", line):               # "-0.3 V to VDD + 0.3"
                label, least, most = line[:m.start()], m[1], m[2]
            elif m := re.search(rf"(?:\+/-|±)\s*({NUMBER})", line):
                label, least, most = line[:m.start()], "-" + m[1], m[1]
            else:
                edge = min([v for k, v in cols.items() if k in ("min", "typ", "max", "value")], default=None)
                cells = [m for m in re.finditer(rf"(?<!\S){LEVEL}(?=\s|$|m?[VAW]\b)", line) if edge is None or m.end() > edge - 12]
                if not cells:
                    continue
                label = line[:cells[0].start()]
                for m in cells:
                    at = (m.start() + m.end()) / 2
                    near = min((k for k in cols if k in ("min", "typ", "max", "value")), key=lambda k: abs(cols[k] - at), default="max")
                    if near == "min" and not least:
                        least = m[0]
                    elif near in ("max", "value") and not most:
                        most = m[0]
            if label.strip():
                out.append((where, n, re.sub(r"\s+", " ", label).strip(), least, most, unit[1] if unit else "", re.sub(r"\s+", " ", line).strip()))
    return out


def _level(text, names, supply=""):
    """"VM + 0.7" -> 'VM+0.7' if there is such a pin, a number as a number, else None."""
    text = re.sub(r"\s+", "", text)
    if re.fullmatch(NUMBER, text):
        return float(text)
    m = re.fullmatch(r"([A-Z][A-Z0-9_()]*)([+-]\d+(?:\.\d+)?)", text)
    if m and m[1] in GROUND:
        return float(m[2])
    pin = m and (next((p for p in names if _same(p, m[1])), None) or (supply if m[1] in ALIKE[2] else None))
    return f"{pin}{m[2]}" if pin else None


def _plain(pin):
    return re.sub(r"~|\{|\}|_\{", "", pin).upper()


GROUND = {"GND", "VSS", "AGND", "PGND", "DGND", "VSSA", "EP", "PAD"}
ALIKE = [{"VI", "VIN", "IN"}, {"VO", "VOUT", "OUT"}, {"V+", "VS", "VCC", "VDD", "VVS"}]          # what one maker calls VIN is VI for the next, and KiCad follows a third


def _same(pin, word):
    p, w = _plain(pin), re.sub(r"[()]", "", word).upper()
    return p == w or w == "V" + p or any(p in g and w in g for g in ALIKE[:2])


def pins_in(label, names):
    """The pins that a row speaks of. "IN1, IN2" and "INx" both do."""
    words = {re.sub(r"[()]", "", w) for w in re.split(r"[\s,;/]+", label)} | set(re.split(r"[\s,;()]+", label))
    out = []
    for p in names:
        q = _plain(p)
        if len(q) > 1 and q not in GROUND and any(_same(p, w) and w == w.upper() or re.fullmatch(r"[A-Z_]+x", w) and re.fullmatch(re.escape(w[:-1]) + r"[\dA-H]", q) for w in words):
            out.append(p)
    return out


def advice(path, most=14):
    """What the maker asks for in words: sentences about a capacitor or a resistor with a value. [(page, sentence)]"""
    out, had = [], set()
    for n, text in enumerate(paged(path, layout=False)[:60], 1):
        for s in re.split(r"(?<=[.!])\s+(?=[A-Z])", re.sub(r"\s+", " ", text)):
            if 30 < len(s) < 330 and re.search(r"(?i)capacitor|resistor|bypass|decoupl|pull-?up|pull-?down|thermal pad|exposed pad|\bfloat|unconnected|left open|solder", s) and re.search(
                    r"(?i)\d\s*-?\s*(uF|nF|pF|kohm|k\b|ohm|mohm|V\b)|must|do not", s) and re.search(r"(?i)recommend|must|should|requir|need|connect|place|do not|at least|minimum|sufficient|typical", s):
                key = re.sub(r"\W+", "", s.lower())[:60]
                if key not in had:
                    had.add(key)
                    out.append((n, s.strip()))
    rank = lambda q: (len(re.findall(r"(?i)must|requir|recommend|do not|at least", q[1])) * 2 + len(re.findall(r"\d\s*-?\s*(?:uF|nF|kohm)", q[1])), -q[0])
    return sorted(sorted(out, key=rank, reverse=True)[:most])


def recipes(path, most=8):
    """Rows of the maker's own table of parts for an application: the most useful lines of a datasheet. [(page, line)]"""
    out = []
    for n, text in enumerate(paged(path)[:80], 1):
        for line in text.split("\n"):
            if len(re.findall(r"\d\s?(?:uF|nF|pF|uH|nH|k(?:ohm)?|mohm)\b", line)) >= 4 and len(line) < 260:
                out.append((n, re.sub(r"\s+", " ", line).strip()))
    return out[:most]


# --- the draft ---------------------------------------------------------------------------------------------------------------------------

def guess_model(sym, shelf="", said=""):
    lib = sym.partition(":")[0]
    kind = next((m for pat, m in MODELS if re.search(pat, lib)), None) or next((m for pat, m in SHELVES if re.search(pat, shelf)), "load")
    if kind == "nmos" and re.search(r"(?i)p-?(channel|mos)", said + library.symbol(sym, library_paths()).props.get("Description", "") + library.symbol(sym, library_paths()).props.get("ki_keywords", "")):
        kind = "pmos"
    return kind


def _toml(d):
    show = lambda v: json.dumps(v) if isinstance(v, str) else f"{v:g}" if v != int(v) else f"{v:.1f}"
    key = lambda k: k if re.fullmatch(r"[\w-]+", k) else json.dumps(k)
    return "{ " + ", ".join(f"{key(k)} = [{', '.join(show(x) for x in v)}]" for k, v in d.items()) + " }"


def limits(table, section, names, supply=""):
    """({pin: [least, most]}, pages, rows that nobody placed)."""
    got, pages, left = {}, set(), []
    for where, n, label, least, most, unit, line in table:
        if where != section:
            continue
        # a transient is no limit for a steady state, and "BOOT to SW" is not a voltage to ground
        odd = re.search(r"(?i)transient|\d-?\s?ns\b|pulse|peak|surge|respect to", label) or (m := re.search(r"\bto\s+([A-Z][A-Z0-9]+)", label)) and not re.search(r"GND|VSS|EP$|PAD", m[1])
        odd = odd or re.search(r"(?i)current|dissipation|temperature|\bESD\b|human body|charged|latch", label)
        volts = unit == "V" or not unit and least             # the V often stands once, for several rows
        hit = [] if odd or not volts else pins_in(label, names)
        if not hit and not odd and volts:
            hit = ["*"] if re.search(r"(?i)(any|all|other|each)\s+(other\s+)?(\w+\s+)?(pins?|i/?os?|inputs?)", label) else [supply] if supply and re.search(r"(?i)supply\s+(voltage|input)", label) else []
        lo, hi = _level(least, names, supply) if least else 0.0, _level(most, names, supply) if most else None
        if hit and lo is not None and hi is not None and (not isinstance(lo, float) or not isinstance(hi, float) or lo < hi):
            for p in hit:
                got.setdefault(p, [lo, hi])
            pages.add(n)
        elif re.search(r"\d", line) and (unit or hit):
            left.append((n, line))
    return got, pages, left


def draft(name, row, sym, path):
    """(text for parts.toml, text for cards.toml, remarks for the designer)"""
    s = library.symbol(sym, library_paths())
    names, remarks = list(dict.fromkeys(q.name for q in s.pins if q.name and q.name != "~")), []
    kind, foot = guess_model(sym, (row or {}).get("componentTypeEn") or "", facts(row) if row else ""), s.props.get("Footprint", "")
    feeds = [q.name for q in s.pins if library.feeds(q)]
    supply = next((n for n in feeds if re.fullmatch(r"VDD|VCC|VIN|VM|VS|V\+|3V3|IOVDD", n)), feeds[0] if feeds else "")
    code, maker = (row or {}).get("componentCode", ""), (row or {}).get("componentBrandEn", "")
    part = [f"[{json.dumps(name)}]", f'symbol = "{sym}"', *([] if foot else ['footprint = ""          # the symbol names none']), f'lcsc = "{code}"', f'maker = "{maker}"', 'seen = "jlc"             # the order code. The figures stand on the card',
            f'about = {json.dumps((facts(row) if row else s.props.get("Description", ""))[:150], ensure_ascii=False)}']
    card, pages = [f"[{json.dumps(name)}]", "", f'model = "{kind}"', "draft = true          # compare every line with its page, add what is missing, then remove this"], set()
    if kind in ("mcu", "load") and supply:
        card.append(f'supply = "{supply}"')
    notes = []
    if path:
        table = rows(path)
        high, pa, left = limits(table, "abs", names, supply)
        use, pr, more = limits(table, "run", names, supply)
        use = {p: v for p, v in use.items() if p in feeds}
        pages |= pa | (pr if use else set())
        card.append(f"abs = {_toml(high)}" if high else "# abs = { VIN = [-0.3, 38.0] }          no table was understood: look for \"absolute maximum\"")
        if use:
            card.append(f"run = {_toml(use)}")
        silent = [p for p in names if p not in high and "*" not in high and not re.search(r"(?i)gnd|vss|^ep$|pad|^nc$|^P[A-K]\d", p)]
        if silent and high:
            notes.append(f"no limit was found for {', '.join(silent[:14])}")
        notes += [f"p. {n}: {line[:170]}" for n, line in dict.fromkeys(left + more)][:14]
        notes += [f"p. {n}: {line[:170]}" for w, n, label, *_, line in table if w == "electric" and re.search(r"(?i)V_?I[HL]\b|high.{0,12}voltage|low.{0,12}voltage|threshold|resistance|R_?DS|reference|feedback|quiescent|supply current|limit|pull|shut", label)][:14]
        notes += [f"p. {n}: {line[:150]}" for w, n, label, *_, line in table if w == "heat" and re.search(r"(?i)ambient|θJA|Rth\(?j-?a", line)][:3]
    if kind == "mcu":
        card += ['reset = { PA13 = "up 40k", PA14 = "down 40k", PA15 = "up 40k", PB4 = "up 40k", "*" = "open" }          # check the resistors and the page' if "STM32" in name.upper() else
                 'reset = { "*" = "open" }          # which pins pull or drive before firmware runs?']
    if kind in ("ldo", "buck"):
        into = next((n for n in names if re.fullmatch(r"(?i)(P?V?IN|VI|VCC|VIN\d?)", n)), supply)
        outs = next((n for n in names if re.fullmatch(r"(?i)(SW|LX|PH)" if kind == "buck" else r"(?i)(V?OUT|VO)", n)), "")
        feed = next((n for n in names if re.fullmatch(r"(?i)(V?FB|ADJ|VSENSE)", n)), "")
        card += [f'pins = {{ in = "{into}", out = "{outs}" }}', "limit = 0.0          # A: the lowest current limit that the maker guarantees"]
        if feed:
            card.append(f'fb = {{ pin = "{feed}", volts = 0.0 }}          # the reference. The bench works out the output from your two resistors')
    card += MORE.get(kind, [])
    if kind in ("nmos", "pmos"):
        card += ["vds = 0.0", "vgs = 0.0", "vth = 0.0             # the highest: it has to be surely on", "rds = 0.0             # the highest, at the gate voltage that you use", "on = 0.0              # that gate voltage", "watts = 0.0"]
    card += ["asks = [", '    # { id = "input", text = "10 uF at VIN, p. 13", cap = { pin = "VIN", min = "10u" } },', "]"]
    said = advice(path) if path else []
    if path and (tables := recipes(path)):
        card += ["# The maker's own values for an application:", *[f"#   p. {n}: {x[:200]}" for n, x in tables]]
    card[1] = f'doc = "{maker} {base(name)}' + (f", p. {', '.join(map(str, sorted(pages)))}" if pages else "") + '"'
    if notes:
        card += ["# What the machine could not place:", *[f"#   {x}" for x in notes]]
    if said:
        card += ["# What the maker asks for in words. Turn what matters into asks:", *[f"#   p. {n}: {s}" for n, s in said]]
    return "\n".join(part) + "\n", "\n".join(card) + "\n", remarks


def convert(code, folder):
    """JLCPCB's own drawing of a part that KiCad has not drawn, in lib/own beside board.py. It belongs to EasyEDA: for yourself, not for a public repository."""
    tool = shutil.which("easyeda2kicad") or shutil.which("easyeda2kicad", path=str(Path(sys.executable).parent))
    if not tool:
        return ""
    lib = Path(folder) / "lib"
    lib.mkdir(exist_ok=True)
    drawn = lambda: set(re.findall(r'^(?:\t| {2})\(symbol "([^"]+)"', (lib / "own.kicad_sym").read_text(encoding="utf-8"), re.M)) if (lib / "own.kicad_sym").exists() else set()
    was = drawn()
    subprocess.run([tool, "--symbol", "--footprint", f"--lcsc_id={code}", "--output", str(lib / "own")], capture_output=True, text=True, timeout=120)
    if not drawn() - was:
        return ""
    for what, at in (("sym", lib / "own.kicad_sym"), ("fp", lib / "own.pretty")):          # it writes an older format, whose arcs nobody reads any more
        try:
            kicad.run(what, "upgrade", "--force", at)
        except kicad.GateError:
            pass
    text = (lib / "own.kicad_sym").read_text(encoding="utf-8")          # their drawings state no pin types, and KiCad then complains about every wire. The card says what a pin is
    (lib / "own.kicad_sym").write_text(re.sub(r"\(pin unspecified\b", "(pin passive", text), encoding="utf-8")
    add_library(lib)
    _names.cache_clear()
    library._packed.cache_clear()
    return f"own:{sorted(drawn() - was)[0]}"


def learn(name, folder=None):
    """Look a part up everywhere, and write the draft beside board.py. Returns the lines to print."""
    total, found = search(name, 25)
    fits = [r for r in found if name.upper() == r["componentCode"].upper() or r["componentModelEn"].upper().startswith(name.upper())]
    row = max(fits, key=lambda r: (bool(r["stockCount"]), name.upper() in (r["componentCode"].upper(), r["componentModelEn"].upper()), r["stockCount"]), default=None)
    name = row["componentModelEn"] if row else name
    out = [f"{name}: " + (f"{row['componentCode']}, {row['componentBrandEn']}, {row.get('componentSpecificationEn')}, {row['stockCount']} on the shelf, {price(row)} USD at 10" + ("" if row["stockCount"] else ". **Nobody can solder it today**") if row else "JLCPCB does not list it")]
    if not row and found:
        out.append("  close to it: " + ", ".join(r["componentModelEn"] for r in found[:8]))
    syms = symbols(name)
    if not syms and row and folder and (own := convert(row["componentCode"], folder)):
        syms = [own]
        out.append("KiCad has not drawn it, so JLCPCB's symbol and footprint were converted into lib/own. **Compare every pin with the datasheet**: nobody has. They belong to EasyEDA, so do not publish them")
    if not syms:
        return out + ["KiCad has not drawn it. " + (f"JLCPCB's drawing can be converted: `pip install easyeda2kicad` once, then `boardc learn {name} BOARD` with the folder of your board" if row else "Draw it into lib/ beside board.py, from the pin table of its datasheet")]
    sym = library.symbol(syms[0], library_paths())
    out.append(f"symbol {syms[0]}" + (f" (also {', '.join(syms[1:4])})" if len(syms) > 1 else "") + f", footprint {sym.props.get('Footprint') or 'none: choose one'}")
    if len(sym.pins) <= 40:
        out.append("pins " + ", ".join(f"{q.number}={q.name or '?'}" for q in sorted(sym.pins, key=lambda q: (len(q.number), q.number))))
    if row and sym.props.get("Footprint"):
        try:
            m = jlcpart.measure(jlcpart.fetch(row["componentCode"]), sym.props["Footprint"], {q.number: q.name for q in sym.pins}, False)
            out.append("JLCPCB's pads " + (f"land on it, {m['worst']:g} mm off at most" if m["ok"] else f"**do not land on it**: {m['note'] or 'another package'}") + (f". Pin names that differ: {'; '.join(m['names_differ'])}" if m["names_differ"] else ""))
        except (OSError, KeyError, ValueError, TypeError, library.LibraryError) as e:
            out.append(f"JLCPCB's footprint could not be compared: {e}")
    part = SimpleNamespace(lcsc=row["componentCode"] if row else "", mpn=name, value=name, datasheet="", symbol=syms[0], sym=sym)
    path = datasheets.fetch(part)
    for r in [r for r in found if row and r is not row and base(r["componentModelEn"]) == base(name) and r["componentBrandEn"] == row["componentBrandEn"]][:3] if not path else ():
        path = datasheets.fetch(SimpleNamespace(lcsc=r["componentCode"], mpn=name, value=name, datasheet="", symbol=syms[0], sym=sym))
        if path:
            out.append(f"no sheet under {row['componentCode']}: this one is of {r['componentModelEn']}, by the same maker")
            break
    if path:
        text = paged(path)
        if sum(map(len, text)) >= 800 and len(re.findall(r"(?i)voltage|current|temperature|电压|电流", " ".join(text[:4]))) < 3:
            out.append(f"  its text is scrambled, so nothing below comes from it. Look at the pages as pictures: pdftoppm -r 90 -png -f 1 -l 3 {path} page")
        out.append(f"datasheet {path}, {len(text) - 1} pages" + ("" if speaks_of(text, name) else f". **It does not speak of {base(name)}**: a relative's sheet. Get the right one, put it at that place, and call this again"))
        if sum(map(len, text)) < 800:
            out.append("  it is a scan, so nothing could be read from it")
    else:
        out.append("no datasheet could be fetched. Give its address as datasheet = \"https://...\" in parts.toml, or find another part: a part without a sheet is a guess")
    entry, card, _ = draft(name, row, syms[0], path)
    if folder:
        folder = Path(folder)
        for file, text in (("parts.toml", entry), ("cards.toml", card)):
            have = (folder / file).read_text(encoding="utf-8") if (folder / file).exists() else ""
            if f"[{json.dumps(name)}]" in have or re.search(rf"^\[{re.escape(name)}\]", have, re.M):
                out.append(f"{file} has an entry already, left alone")
            else:
                (folder / file).write_text(have + ("\n" if have else "") + text, encoding="utf-8")
                out.append(f"written to {folder / file}")
    return [*out, "", entry, card]


def check(name):
    if not re.search(r"[A-Za-z0-9]{3}", name):
        raise DesignError(f"{name!r} is not the name of a part")
    return name
