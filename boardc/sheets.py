"""Is every figure of a card printed on the page of the datasheet that the card names?

The simulator believes the cards, and somebody typed them. Two were wrong: a fuse at twice its melting value, a diode with a typical figure for a guaranteed one. This compares each
figure with the text of the PDF behind the order code, and looks at the column it stands in: a typical value is no limit. It cannot tell whether the row is the right one: that
stays with whoever writes the card. Figures that are worked out from others are named in the card: computed = { "abs VCP" = "VM + 7 V, p. 5" }."""
import functools
import re
import subprocess

from . import bench, datasheets, learn

SINGLE = ("vds", "vgs", "vth", "vbr", "vf", "vr", "i2t", "rds", "leak", "amps", "limit", "clamp", "vebo", "on")


@functools.cache
def _text(path, first, last):
    return subprocess.run(["pdftotext", "-layout", "-f", str(first), "-l", str(last), str(path), "-"], capture_output=True, text=True).stdout


def pages(doc):
    """The pages that "TI SLUS810K, p. 5 to 9, 17 and 30" names."""
    m = re.search(r"\bp\. ?(.*)$", doc)
    return [n for a, z in re.findall(r"(\d+)(?: to (\d+))?", m[1] if m else "") for n in range(int(a), int(z or a) + 1)]


def figures(card):
    for key in SINGLE:
        v = card.get(key)
        for x in v if isinstance(v, list) else v.values() if isinstance(v, dict) else [v]:
            if isinstance(x, (int, float)) and x:
                yield key, float(x)
    for key in ("abs", "run"):
        for pin, v in card.get(key, {}).items():
            for x in v:
                if isinstance(x, (int, float)) and x:
                    yield f"{key} {pin}", float(x)


def printed(x, text):
    """In volts, millivolts or microamps, with or without a trailing zero."""
    return any(re.search(rf"(?<![\d.]){re.escape(f)}(?!\d|\.\d)", text) for f in _forms(x))


def _forms(x):
    x = abs(x)
    return {f for k in (1, 1e3, 1e6, 1e9) for s in ("{:.4g}", "{:.1f}", "{:.2f}", "{:.3f}", "{:.4f}") if float(f := s.format(x * k)) and "e" not in f}


def only_typical(x, text):
    """Does the figure stand only in the column Typ of the tables on this page? Only then: many numbers are printed twice."""
    forms, columns, seen = _forms(x), None, set()
    for line in text.split("\n"):
        head = {n: m.start() + len(m[0]) / 2 for n, pat in (("min", r"(?i)\bmin\b\.?|\bminimum\b"), ("typ", r"(?i)\btyp\b\.?|\btypical\b|\bnom\b"), ("max", r"(?i)\bmax\b\.?|\bmaximum\b")) if (m := re.search(pat, line))}
        if "typ" in head and "max" in head:
            columns = head
        elif len(line) > 5:
            for m in re.finditer(r"(?<![\d.])\d+(?:\.\d+)?(?![\d.])", line):
                if m[0] in forms:
                    at = (m.start() + m.end()) / 2
                    near = min(columns, key=lambda n: abs(columns[n] - at)) if columns else None
                    seen.add(near if near and abs(columns[near] - at) < 8 else None)
    return seen == {"typ"}


def compare(rows):
    """rows: [(name, card, order code)]. Returns [(name, ok, look or none, what)]."""
    out = []
    for name, card, code in rows:
        on, path = pages(card.get("doc", "")), datasheets.CACHE / f"{code}.pdf"
        told = [(k, x) for k, x in figures(card) if k not in card.get("computed", {})]
        if not told:
            out.append((name, "ok", "nothing to compare"))
            continue
        if not on:
            out.append((name, "look", "the card names no page"))
            continue
        if not code or not path.exists():
            out.append((name, "none", "no PDF at hand"))
            continue
        sheets_, whole = [_text(path, p, p) for p in on], _text(path, 1, 60)
        if len(whole.strip()) < 300:
            out.append((name, "none", "the PDF is a scan: look at it"))
            continue
        doubt = [] if card.get("model") not in ("mcu", "load", "bridge", "buck", "ldo") or learn.speaks_of([whole] * 4, name) else [f"the PDF behind {code} never names {learn.base(name)}: a relative's sheet?"]
        for k, x in told:
            where = [t for t in sheets_ if printed(x, t)]
            if not where:
                doubt.append(f"{k} = {x:g} is {'on another page' if printed(x, whole) else 'nowhere in the PDF'}")
            elif all(only_typical(x, t) for t in where):
                doubt.append(f"{k} = {x:g} stands in the column of typical values")
        out.append((name, "look", "; ".join(doubt)) if doubt else (name, "ok", f"{len(told)} figures on p. {', '.join(map(str, on[:9]))}"))
    return out


def board(b):
    """The cards of the parts on this board. Fetches the datasheets that are missing."""
    rows = {}
    for p in b.parts.values():
        card = bench.card(b, p)
        if card and p.assemble != "none" and p.mpn not in rows:
            datasheets.fetch(p)
            if isinstance(card.get("i2t"), dict):                # a series: only the rating that is on this board
                rating = f"{int(re.search(r'0451(\d+)', p.mpn)[1]):g}"
                card = dict(card, i2t=card["i2t"].get(rating), computed={"i2t": 1} if f"i2t {rating}" in card.get("computed", {}) else {})
            rows[p.mpn] = (p.mpn, card, p.lcsc)
    return compare(rows.values())
