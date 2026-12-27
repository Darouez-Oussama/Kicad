"""The datasheet of the very part that is ordered, by its order code. They belong to their makers, so they stay in a cache and in review packs, out of git."""
import json
import os
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CACHE = Path(os.environ.get("BOARDC_CACHE", Path.home() / ".cache" / "boardc")) / "datasheets"
CATALOGUE = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList"
AGENT = {"User-Agent": "Mozilla/5.0 (boardc)"}


def label(p):
    return p.mpn or p.value


def subjects(b):
    """What a reviewer must account for: one entry per different part, without the chip resistors and capacitors."""
    out = {}
    for p in b.parts.values():
        chip = p.ref[0] in "RC" and re.search(r"_(0402|0603|0805|1206)_", p.footprint) or p.ref.startswith("FB")
        if p.assemble != "none" and not chip:
            out.setdefault(label(p), []).append(p)
    return out


def _get(url, data=None, timeout=25):
    head = {**AGENT, **({"Content-Type": "application/json"} if data else {})}
    with urllib.request.urlopen(urllib.request.Request(url, data, head), timeout=timeout) as r:
        return r.read()


def _listed(code):
    """The address JLCPCB's own catalogue gives for an order code."""
    ask = json.dumps(dict(keyword=code, currentPage=1, pageSize=5, searchSource="search")).encode()
    rows = ((json.loads(_get(CATALOGUE, ask)).get("data") or {}).get("componentPageInfo") or {}).get("list") or []
    return next((r.get("dataManualUrl") for r in rows if r.get("componentCode") == code), None)


def fetch(p):
    """Path of the PDF, or None. Tries the order code first, then the address in the part's own data."""
    name = p.lcsc or re.sub(r"\W+", "_", label(p))
    path = CACHE / f"{name}.pdf"
    if path.exists():
        return path
    tries = [p.datasheet]
    if p.lcsc:
        try:
            tries.append(_listed(p.lcsc))
        except (OSError, ValueError):
            pass
    if label(p).upper().startswith(p.symbol.split(":")[1].upper().rstrip("X")):          # a symbol borrowed from another part brings that part's datasheet
        tries.append(p.sym.props.get("Datasheet", ""))
    for url in tries:
        if not url or not str(url).startswith("http"):
            continue
        try:
            data = _get(str(url))
            inside = re.search(rb"https://datasheet\.lcsc\.com/[^\"'\\\s]+\.pdf[^\"'\\\s]*", data) if data[:5] != b"%PDF-" else None
            if inside:                                                # LCSC's address leads to a page that shows the PDF
                data = _get(inside[0].decode())
        except (OSError, ValueError):
            continue
        if data[:5] == b"%PDF-":
            CACHE.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            return path
    return None


def gather(b, out=None, only=None):
    """({label: file name}, [labels without one]). Copies the PDFs into out, named so that a reviewer finds them."""
    import shutil
    every = {k: v for k, v in subjects(b).items() if only is None or k in only}
    with ThreadPoolExecutor(6) as pool:
        got = dict(zip(every, pool.map(lambda ps: fetch(ps[0]), every.values())))
    have = {}
    for name, path in got.items():
        if path:
            have[name] = re.sub(r"[^\w.+-]+", "_", name) + ".pdf"
            if out:
                out.mkdir(parents=True, exist_ok=True)
                shutil.copy(path, out / have[name])
    return have, [n for n, p in got.items() if not p]
