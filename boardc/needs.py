"""What the user will connect to the board, in numbers, and who said so.

Everything else in this tool asks how a board fails when it is mistreated. This asks whether it does its job. The table [[outside]] in expect.toml is written from the
request, before the design. It has one entry for every connector: which pump, which motor, which cell, which probe. The bench then runs the ordinary day: each load starts,
runs at the lowest supply, stands still while nobody drives it, and is switched off. What nobody has confirmed stays marked as assumed, up to the order sheet.

    [[outside]]
    at = "PUMP"                      # the connector, or several, by the name printed on the board
    what = "12 V membrane pump"
    between = ["+", "-"]             # its two pins
    amps = 1.0                       # running. For a supply: the most that it delivers
    start = 3.0                      # A at the start, for so many seconds
    seconds = 0.2
    least = 9.0                      # V, the lowest at which it still does its work
    coil = true                      # it kicks back when it is switched off: motor, pump, relay, valve
    said = "assumed"                 # user, datasheet, standard or assumed

For a supply: volts = [11.4, 12.6]. For a sensor: signal = [0, 3.0], the range of its output, with `between` its output and its ground."""
import re

from .model import DesignError

KEYS = {"at", "what", "between", "amps", "start", "seconds", "least", "coil", "volts", "signal", "said", "why"}
SAID = {"user": "you said so", "datasheet": "from its datasheet", "standard": "given by the standard", "assumed": "assumed"}


def connectors(b):
    return [p for p in b.parts.values() if p.ref[0] == "J" and not p.ref.startswith("JP") and p.assemble != "none"]


def attach(b, rows):
    """Read the table into b.outside. Returns what is wrong with it."""
    from .expect import by_label
    out, faults = [], []
    for r in rows:
        if "at" not in r:
            faults.append("an [[outside]] entry does not say at which connector")
            continue
        if r.get("said") not in SAID:
            faults.append(f"{r.get('at')}: said must be one of {', '.join(SAID)}. Only what the user really said is \"user\"")
            continue
        if not str(r.get("what", "")).strip():
            faults.append(f"{r.get('at')}: what will be connected there?")
        for at in r["at"] if isinstance(r["at"], list) else [r["at"]]:
            hit = [p for p in connectors(b) if at in (p.ref, p.value)]
            if len(hit) != 1:
                faults.append(f"{at!r} names {len(hit)} connectors of this board")
                continue
            q = dict(r, at=at, ref=hit[0].ref)
            if "between" in r:
                try:
                    q["plus"], q["minus"] = (hit[0].pins[by_label(b, hit[0], pin)] for pin in r["between"])
                except (DesignError, KeyError) as e:
                    faults.append(f"{at}: {e}")
                    continue
            q.setdefault("start", q.get("amps", 0.0))
            q.setdefault("seconds", 0.1)
            out.append(q)
    b.outside = out
    known = {q["ref"] for q in out}
    missing = [p for p in connectors(b) if p.ref not in known]
    if missing:
        faults.append("nobody has said what will be connected to " + ", ".join(p.value or p.ref for p in missing) + ". Add an [[outside]] entry for each. Ask the user, and mark as assumed what you do not know")
    return faults


def kind(b, q):
    """supply, switch (a transistor between load and ground), bridge, rail (hangs on a supply of this board) or signal."""
    net = b.nets.get(q.get("plus", ""))
    if "volts" in q:
        return "supply"
    if "signal" in q:
        return "signal"
    if not net or "amps" not in q:
        return ""
    if net.kind == "power":
        return "rail" if q["minus"] in b.grounds else "switch"
    return "high" if q["minus"] in b.grounds else "bridge"


def before(b, net):
    """The net on the other side of a fuse in the lead, or this one."""
    return next((p.pins["1"] for p in b.parts.values() if p.ref[0] == "F" and not p.ref.startswith("FB") and p.pins.get("2") == net), net)


def behind(b, net):
    """The supplies that hang on this one through fuses, transistors and diodes, at the same voltage."""
    out = {net}
    while True:
        more = {n for p in b.parts.values() if re.match(r"(F|FB|Q|L)\d", p.ref) and out & set(p.pins.values()) for n in p.pins.values()}
        for p in (p for p in b.parts.values() if p.ref[0] == "D"):
            to = {q.name: p.pins.get(q.number) for q in p.sym.pins}
            more |= {to["K"]} if to.get("A") in out and to.get("K") else set()
        more = {n for n in more if b.nets[n].kind == "power"} - out
        if not more:
            return out
        out |= more


def paper(b):
    """What the numbers alone say: supplies against the design, sensors against their inputs, small consumers against what their supply was sized for. [(ok, text, share of the limit that is used, entry)]"""
    out = []
    for q in b.outside:
        p, k = b.parts[q["ref"]], kind(b, q)
        if k == "supply":
            n = next((b.nets[x] for x in dict.fromkeys(p.pins.values()) if b.nets[x].kind == "power" and b.nets[x].source and b.nets[x].source[0] == p.ref), None)
            if n is None:
                out.append((False, f"{q['at']} is called a supply, but the design takes nothing from it", 1, q))
                continue
            lo, hi = n.work or n.v
            if "volts" in q:
                a, z = q["volts"]
                out.append((a >= lo - 1e-6 and z <= hi + 1e-6, f"{q['at']} gives {a:g} to {z:g} V, and the design stands {lo:g} to {hi:g} V", 0, q))
            if q.get("amps"):
                peak = n.amps + sum(max(0.0, z["start"] - b.parts[z["ref"]].draws.get(z["plus"], 0.0)) for z in b.outside if kind(b, z) in ("switch", "high") and (z["plus"] if kind(b, z) == "switch" else b.parts[b.nets[z["plus"]].source[0]].pins.get("8")) in behind(b, n.name))
                out.append((peak <= q["amps"], f"{q['at']} delivers {q['amps']:g} A, and the board takes up to {peak:.3g} A" + (" when everything starts at once" if peak > n.amps else ""), peak / q["amps"], q))
        elif k == "signal":
            n, (a, z) = b.nets[q["plus"]], q["signal"]
            out.append((a >= n.v[0] - 0.05 and z <= n.v[1] + 0.05, f"{q['at']} puts out {a:g} to {z:g} V, and its input was designed for {n.v[0]:g} to {n.v[1]:g} V", 0, q))
        elif k == "rail":
            got = p.draws.get(q["plus"], 0.0)
            out.append((q["start"] <= got * 1.001, f"{q['at']} takes {q['start']:g} A from {q['plus']}, and that supply counts on {got:g} A there", 0, q))
        if k in ("switch", "bridge", "high") and (got := p.draws.get(q["plus"])) is not None:
            out.append((q["amps"] <= got * 1.001, f"{q['at']} takes {q['amps']:g} A, and its tracks and parts were sized for {got:g} A", 0, q))
        if k in ("switch", "bridge", "high") and (least := [b.sure[n] for n in (before(b, q["plus"]), before(b, q["minus"])) if n in b.sure]):
            amps, why = min(least)
            out.append((q["start"] <= amps, f"{q['at']} starts with {q['start']:g} A, and the driver is sure to give {amps:.3g} A: {why}", q["start"] / amps, q))
    from .bench import card
    for p in b.parts.values():                               # what a relay switches is an electrical thing, too
        k = card(b, p) if p.assemble != "none" else None
        if k and k["model"] == "relay":
            on = {p.pins[str(q)] for c in k["contacts"] for q in c if q and str(q) in p.pins}
            on |= {n for f in b.parts.values() if f.ref[0] == "F" and on & set(f.pins.values()) for n in f.pins.values()}
            for q in b.outside:
                if q.get("amps") and on & set(b.parts[q["ref"]].pins.values()):
                    out.append((q["start"] <= k["amps"], f"{q['at']} takes {q['start']:g} A at the start, and a contact of {p.ref} carries {k['amps']:g} A", q["start"] / k["amps"], q))
    for nets, amps, why in b.shares:
        those = [q for q in b.outside if kind(b, q) in ("switch", "bridge", "high") and {before(b, q["plus"]), before(b, q["minus"])} & set(nets)]
        need = sum(q["start"] for q in those)
        if those:
            out.append((need <= amps, f"{' and '.join(q['at'] for q in those)} start together with {need:g} A, and are sure to get {amps:.3g} A: {why}", need / amps, those[0]))
    return out


def numbers(q):
    unit = [("amps", "{:g} A"), ("start", "{:g} A at the start"), ("least", "at least {:g} V")]
    text = [f.format(q[k]) for k, f in unit if q.get(k) and not (k == "start" and q["start"] == q.get("amps"))]
    text += [f"{q[k][0]:g} to {q[k][1]:g} V" for k in ("volts", "signal") if k in q]
    return ", ".join(text)


def table(b):
    """For the reviewer and for the order sheet: one line per entry of the request, equal ones together."""
    rows = {}
    for q in b.outside:
        rows.setdefault((q["what"], numbers(q), q["said"], q.get("why", "")), []).append(q["at"])
    return [(", ".join(at), what, nums, SAID[said], why) for (what, nums, said, why), at in rows.items()]


def tight(b, rows=()):
    """What is only assumed, and leaves less than a fifth of its limit: the board stands or falls with it. rows: what the bench measured."""
    out = {}
    use = [(q, u, text) for ok, text, u, q in paper(b)] + [(q, r.use, f"{r.what} {r.value:.3g} of {r.limit:.3g} {r.unit}") for r in rows for q in b.outside if r.case.group == f"{q['at']} does its work" and (r.what.startswith(q["at"]) or "heats by" in r.what)]
    for q, u, text in use:
        if q["said"] == "assumed" and u > 0.8:
            key = (q["what"], numbers(q))
            if key not in out or u > out[key][1]:
                out[key] = ((out[key][0] if key in out else []) + [q["at"]], u, text)
            elif q["at"] not in out[key][0]:
                out[key][0].append(q["at"])
    return [(", ".join(dict.fromkeys(at)), what, text) for (what, _), (at, u, text) in out.items()]
