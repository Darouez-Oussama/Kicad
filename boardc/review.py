"""Independent review, in rounds, by a reviewer who did not design the board.

`boardc review <board>` packs what a reviewer needs into review/round-N, and hides one planted fault in it. A new agent reads the pack
and writes findings.json. The designer answers each finding, and the next round starts from a new agent. The loop ends at the first
round that finds nothing that matters. A round that misses the planted fault proves nothing, so it cannot end the loop."""
import copy
import hashlib
import json
import os
import random
import re
import shutil
import time
from pathlib import Path

from pcbgate import kicad

from . import place, sch
from .build import Stop
from .model import DesignError

LEAST = 4                       # rounds to go through before giving up on a board that keeps failing
GRADES = ("dead", "degraded", "untidy")
ANSWERS = ("fixed", "wrong", "accepted")
KEYS = Path(os.environ.get("BOARDC_CACHE", Path.home() / ".cache" / "boardc")) / "review"
STARTS = ["the chips: rebuild each one's connections from its datasheet, pin by pin, before you look at the calculations",
          "the outside world: every connector, cable, polarity, surge, short circuit and wrong plug a user can manage, then the power tree",
          "the power-up sequence and the firmware: straps, resets, clocks, default levels, what moves before the code runs, how it is programmed and debugged",
          "the copper and the mechanics: the layer plots, return paths, hot parts, heatsinks, clearances to cables and screws, hand soldering"]


# --- the design a verdict is about -------------------------------------------------------------------------------------

def design(b):
    """Changes with circuit, values, part choice and placement. Not with rerouting: the copper is judged again in every build."""
    parts = [(p.ref, p.value, p.footprint, p.mpn, p.lcsc, p.volts, p.assemble, sorted(p.pins.items()), sorted(p.labels.items()), round(p.x, 2), round(p.y, 2), p.rot % 360)
             for p in b.parts.values() if p.assemble != "none"]
    return hashlib.sha256(json.dumps([b.size, b.stack.name, parts], default=str).encode()).hexdigest()[:16]


def _log(b):
    path = b.folder / "review" / "log.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"rounds": []}


def _save(b, log):
    out = b.folder / "review"
    out.mkdir(exist_ok=True)
    (out / "log.json").write_text(json.dumps(log, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "REVIEW.md").write_text(_page(b, log), encoding="utf-8")


def status(b, log=None):
    """(may be ordered, one line)."""
    rounds = (log or _log(b))["rounds"]
    done = [r for r in rounds if "findings" in r]
    if not done:
        return False, "Not reviewed yet. Run `boardc review`"
    last = done[-1]
    open_ = [f["id"] for f in last["findings"] if "answer" not in f]
    if open_:
        return False, f"Round {last['n']} has {len(open_)} findings without an answer"
    if not last["caught"]:
        return False, f"Round {last['n']} missed the planted fault, so it proves nothing. Another reviewer is needed"
    real = _real(last)
    if real:
        return False, f"Round {last['n']} found {len(real)} real problems. They were fixed, and nobody has looked since" + (
            f". After {len(done)} rounds, ask why this design keeps failing before you go on" if len(done) >= LEAST else "")
    if last["design"] != design(b):
        return False, f"Round {last['n']} was clean, but the design has changed since"
    kept = [f for r in done for f in r["findings"] if f.get("answer") == "accepted" and f["grade"] != "untidy"]
    return True, f"Reviewed in {len(done)} round{'s' if len(done) > 1 else ''}. The last reviewer found the planted fault and nothing else that matters" + (
        f". Known and accepted: {'; '.join(f['what'] for f in kept)}" if kept else "")


def _real(r):
    return [f for f in r["findings"] if f["grade"] != "untidy" and f.get("answer") == "fixed"]


# --- the planted fault ------------------------------------------------------------------------------------------------

def _plants(b):
    """Faults that would matter, by kind: (places, sentence, change to make on a copy of the board)."""
    out = {"swap": [], "flip": [], "strap": [], "value": []}
    chosen = {(c.ref, q): f for c in b.choices if c.picked >= 0 for q, f in zip(c.options[c.picked][0], c.options[c.picked][2])}
    kind = lambda n: b.nets[n].kind if n in b.nets else "signal"

    def fixed(p, q):
        """Firmware cannot move this function to another pin. On an ESP32 it can, and two ADC inputs may trade places."""
        f = chosen.get((p.ref, q), "GPIO")
        return f != "GPIO" and "ADC" not in f and "ESP32" not in p.symbol
    for p in b.parts.values():
        if p.ref[0] == "U" and len(p.pins) >= 5 and "USBLC6" not in p.symbol and "74" not in p.symbol:
            sym = {q.number: q for q in p.sym.pins}
            live = [(q, n) for q, n in p.pins.items() if kind(n) not in ("power", "ground") and q in sym and (len(p.sym.pins) < 28 or fixed(p, q))]
            for i, (q, n) in enumerate(live):
                for r, m in live[i + 1:]:
                    twins = re.fullmatch(r"(OUT|IN)\d", sym[q].name) and sym[q].name[:-1] == sym[r].name[:-1]            # a motor that turns the other way is one line of firmware
                    if n != m and not twins and abs(int(re.sub(r"\D", "", q) or 0) - int(re.sub(r"\D", "", r) or 0)) <= 3:
                        out["swap"].append(([f"{p.ref}.{q}", f"{p.ref}.{r}"], f"{p.ref}: {n} and {m} exchanged on pins {q} and {r}", ("pins", p.ref, {q: m, r: n})))
            rail = next((n for q, n in p.pins.items() if q in sym and sym[q].etype == "power_in" and kind(n) == "power"), None)
            for q, n in p.pins.items():
                if rail and q in sym and sym[q].etype == "input" and kind(n) in ("power", "ground") and sym[q].name and not sym[q].name.startswith("V") and not re.match("FB|SENSE", sym[q].name):
                    out["strap"].append(([f"{p.ref}.{q}"], f"{p.ref} pin {q} ({sym[q].name}) tied to {'GND' if kind(n) == 'power' else rail}", ("pins", p.ref, {q: "GND" if kind(n) == "power" else rail})))
        if (p.ref[0] == "D" and "LED" not in p.symbol or p.symbol == "Device:C_Polarized") and len(p.pins) == 2:
            (q, n), (r, m) = p.pins.items()
            out["flip"].append(([p.ref], f"{p.ref} turned round", ("pins", p.ref, {q: m, r: n})))
        if p.ref[0] == "R":
            hit = {"5.1k": "51k", "120": "12", "49.9": "499", "12.1k": "121k"}.get(p.value.split()[0])
            if hit:
                out["value"].append(([p.ref], f"{p.ref} is {hit} instead of {p.value}", ("value", p.ref, hit)))
    return {k: v for k, v in out.items() if v}


def _plant(b, n):
    """A copy of the board with one fault. Which one follows from the design and the round, so a round can be repeated."""
    rng = random.Random(f"{design(b)}|{n}|{len(_log(b)['rounds'])}")
    past = {r.get("planted") for r in _log(b)["rounds"]}
    kinds = _plants(b)
    kinds = {k: v for k, v in ((k, [q for q in v if q[1] not in past]) for k, v in kinds.items()) if v} or kinds         # a new fault each time
    if not kinds:
        raise DesignError("nothing on this board can carry a planted fault")
    where, text, (what, ref, new) = rng.choice(kinds[rng.choice(sorted(kinds))])
    bad = copy.deepcopy(b)
    if what == "pins":
        bad.parts[ref].pins.update(new)
    else:
        p = bad.parts[ref]
        p.mpn, p.value = p.mpn.replace(p.value.split()[0], new), new          # nothing about the row may give it away
    nets = list(new.values()) if what == "pins" else [new]
    return bad, dict(where=where, what=text, words=nets)


# --- the pack ----------------------------------------------------------------------------------------------------------

def _tables(b, bad):
    t = ["# The design", "", f"{b.title}, revision {b.rev}. {b.size[0]:g} x {b.size[1]:g} mm, {len(b.layers)} copper layers ({b.stack.name}), ambient {b.ambient[0]} to {b.ambient[1]} °C.", "",
         "Pin tables, schematic and parts list describe one design. The layer plots and pictures show how it was laid out.", "", "## Supplies and nets with a budget", "",
         "| Net | Kind | Range | Normal | Worst current |", "|---|---|---|---|---|"]
    for n in bad.nets.values():
        if n.amps or n.kind in ("power", "clock"):
            t.append(f"| {n.name} | {n.kind} | {n.v[0]:g} to {n.v[1]:g} V | {f'{n.work[0]:g} to {n.work[1]:g} V' if n.work else ''} | {f'{n.amps:g} A' if n.amps else ''} |")
    where = {}
    for p in bad.parts.values():
        for q, n in p.pins.items():
            where.setdefault(n, []).append(f"{p.ref}.{q}")
    chosen = {(c.ref, q): f for c in bad.choices if c.picked >= 0 for q, f in zip(c.options[c.picked][0], c.options[c.picked][2])}
    t += ["", "## Pins", "", "Every pin of every part with more than two pins, and of every connector. `also on the net` leaves out the rest when there are more than eight."]
    for p in bad.parts.values():
        if p.assemble == "none" or len(p.sym.pins) <= 2 and p.ref[0] not in "JD":
            continue
        t += ["", f"### {p.ref}  {p.value}" + (f"  ({p.mpn}, {p.maker})" if p.mpn else ""), "", f"{p.sym.props.get('Description', '')} Footprint `{p.footprint}`. Datasheet: {p.datasheet or p.sym.props.get('Datasheet', '') or 'not given'}", "",
              "| Pad | Name | Net | Also on the net |", "|---|---|---|---|"]
        for q in sorted(p.sym.pins, key=lambda q: (len(q.number), q.number)):
            n = p.pins.get(q.number)
            also = [r for r in where.get(n, []) if r != f"{p.ref}.{q.number}"]
            use = chosen.get((p.ref, q.number))
            t.append(f"| {q.number} | {p.labels.get(q.number) or q.name}{f' as {use}' if use else ''} | {n or 'not connected: ' + p.nc.get(q.number, '')} | {', '.join(also[:8])}{f' and {len(also) - 8} more' if len(also) > 8 else ''} |")
    t += ["", "## Two-pin parts", "", "Pad 1 of a diode is its cathode, pad 1 of a polarised capacitor its plus.", "", "| Part | Value | Rated | Pad 1 | Pad 2 | Maker's number | Footprint | Block |", "|---|---|---|---|---|---|---|---|"]
    for p in bad.parts.values():
        if len(p.sym.pins) == 2 and p.ref[0] not in "J" and p.assemble != "none":
            t.append(f"| {p.ref} | {p.value} | {f'{p.volts:g} V' if p.volts else ''} | {p.pins.get('1', '')} | {p.pins.get('2', '')} | {p.mpn} | {p.footprint.split(':')[1]} | {p.group} |")
    t += ["", "## Placement", "", "Millimetres from the top left corner, y down, seen from the top.", "", "| Part | x | y | Turned | Cable leaves to |", "|---|---|---|---|---|"]
    t += [f"| {p.ref} | {p.x:.1f} | {p.y:.1f} | {p.rot:g}° | {p.edge} |" for p in b.parts.values()]
    t += ["", "## Distances that were asked for", "", "| Pin | To | Is | Wanted |", "|---|---|---|---|"] + [f"| {a} | {z} | {d:.1f} mm | {m:g} mm |" for a, z, d, m, _ in place.near_report(b)]
    for name, g in b.groups.items():
        if g["notes"]:
            t += ["", f"Designer's notes on {name}: " + " ".join(g["notes"])]
    return "\n".join(t) + "\n"


def _calcs(b, supply):
    t = ["# The designer's calculations", "", "Read these after you have formed your own view. Check the formula, the inputs and the limit, not only the result.", ""]
    for g in b.groups:
        rows = [c for c in b.calcs if c.group == g]
        if rows:
            t += [f"## {g}", "", "| Quantity | Result | Allowed | Formula | Limit from | Why |", "|---|---|---|---|---|---|"]
            t += [f"| {c.title} | {c.value:.4g} {c.unit} | {'' if c.lo is None else f'{c.lo:.4g}'} .. {'' if c.hi is None else f'{c.hi:.4g}'} | {c.formula} | {c.source} | {c.why} |".replace("\n", " ") for c in rows] + [""]
    if supply:
        t += ["## Solved on the finished copper", "", "| Supply | Current | Worst drop | At |", "|---|---|---|---|"] + [f"| {r['net']} | {r['amps']:.2f} A | {r['drop'] * 1000:.1f} mV | {r['where']} |" for r in supply if "error" not in r]
    return "\n".join(t) + "\n"


def _brief(b, n, request):
    return f"""# Review {n} of {b.title}, revision {b.rev}

You did not design this board. Your job is to find what would make it fail: dead on arrival, damaged by normal use, unreliable, or impossible to
build, program or debug. Being polite about it helps nobody: boards cost weeks.

Work only from this folder and from datasheets you open yourself. Do not look at the project this folder came from, at its history or at
earlier reviews: they would tell you what the designer believed.

## What was asked for

{request}

## What you have

- `DESIGN.md`: supplies, every pin of every chip and connector with its net, all other parts, positions
- `schematic.pdf`, `layers.pdf` (one copper layer per page), `top.png`, `bottom.png`, `angle.png`
- `CALCULATIONS.md`: the designer's arithmetic. Open it last

ERC, DRC, schematic against board, voltage drop, track heating and the order codes have been checked by machine. Do not repeat that. Look for what
a machine cannot know: a wrong idea.

**One fault was planted in `DESIGN.md` and `schematic.pdf`.** It is of the kind that kills a board. A review that does not report it will be thrown
away. Real faults may be there too, and they are what matters.

## How

1. Read the request. Write down what this board must do and survive, before you look at the design.
2. Begin with {STARTS[(n - 1) % len(STARTS)]}.
3. Then cover the rest: power and protection, each chip's required connections, levels and polarities, what happens before firmware runs, connectors
   and cables, faults a user can cause, layout of the sensitive parts, assembly, first power-up.
4. Look at every picture and at every page of the PDFs.
5. For each finding, try to prove yourself wrong before you write it down. A finding needs evidence: a datasheet and page, a pin and its net, or a
   calculation. If you cannot open the datasheet, say so in `evidence`, and lower `sure`.

## What to write

`findings.json` in this folder, and nothing else:

```json
{{
 "reviewer": "what you are, for example a new agent without the design conversation",
 "findings": [
  {{"where": ["U1.5", "R3"], "grade": "dead", "sure": "high",
    "what": "one sentence: what is wrong",
    "evidence": "datasheet name and page, or the numbers",
    "consequence": "what the user would see",
    "fix": "what you would change"}}
 ],
 "checked": ["what you verified, one item each, with the source"],
 "not_checked": ["what you could not verify, and why"]
}}
```

`grade` is `dead` (does not work, or is damaged), `degraded` (works sometimes, or outside a limit) or `untidy` (works, could be better).
An empty list is a good result if it is true. Do not add findings to look useful.
"""


def pack(b, pro, supply=None):
    """The next round's folder. Returns (path, round number)."""
    from . import report, shapes
    log = _log(b)
    rounds = log["rounds"]
    if rounds and "findings" in rounds[-1] and any("answer" not in f for f in rounds[-1]["findings"]):
        raise Stop(f"round {rounds[-1]['n']} still has findings without an answer: " + ", ".join(f["id"] for f in rounds[-1]["findings"] if "answer" not in f))
    if rounds and "findings" not in rounds[-1]:
        rounds.pop()                                       # a pack that nobody reviewed is replaced
    n = len(rounds) + 1
    out = b.folder / "review" / f"round-{n}"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    bad, plant = _plant(b, n)
    KEYS.mkdir(parents=True, exist_ok=True)
    (KEYS / f"{b.name}-{n}.json").write_text(json.dumps(plant))          # not in the pack, and not where the reviewer looks
    doc = re.search(r'^\s*"""(.*?)"""', (b.folder / "board.py").read_text(encoding="utf-8"), re.S)
    (out / "BRIEF.md").write_text(_brief(b, n, "\n".join(l.strip() for l in (doc[1] if doc else b.title).strip().splitlines())), encoding="utf-8")
    (out / "DESIGN.md").write_text(_tables(b, bad), encoding="utf-8")
    (out / "CALCULATIONS.md").write_text(_calcs(b, supply), encoding="utf-8")
    tmp = out / "tmp"
    tmp.mkdir()
    sch.write(bad, tmp)
    (tmp / f"{b.name}.kicad_pro").write_text(pro.file("pro").read_text(encoding="utf-8"), encoding="utf-8")
    kicad.run("sch", "export", "pdf", "-o", out / "schematic.pdf", tmp / f"{b.name}.kicad_sch")
    shutil.rmtree(tmp)
    page = re.sub(r'\(paper "[^"]*"\)', f'(paper "User" {2 * (b.size[0] + 60):g} {2 * (b.size[1] + 60):g})', pro.file("pcb").read_text(encoding="utf-8"), count=1)
    plot = out / "plot.kicad_pcb"                          # twice the size on a sheet that holds all of it
    plot.write_text(page, encoding="utf-8")
    kicad.run("pcb", "export", "pdf", "--mode-multipage", "--layers", ",".join(b.layers), "--common-layers", "Edge.Cuts,F.Fab", "--scale", "2", "-o", out / "layers.pdf", plot)
    for f in out.glob("plot.*"):
        f.unlink()
    shapes.gather(pro.file("pcb"), offline=True)
    for side in ("top", "bottom", "angle"):
        report.render(pro, side).save(out / f"{side}.png")
    rounds.append(dict(n=n, design=design(b), started=time.strftime("%Y-%m-%d")))
    _save(b, log)
    return out, n


# --- findings and answers ------------------------------------------------------------------------------------------------

def _places(p):
    ref, _, pin = str(p).partition(".")
    return ref, pin


def _is_plant(f, plant):
    """The finding points at the planted fault: the same part, and the same pin, or at least the same net in its text."""
    text = f"{f['what']} {f['evidence']}"
    for w in f["where"]:
        ref, pin = _places(w)
        for q in plant["where"]:
            r, k = _places(q)
            if ref == r and (not k or pin == k or not pin and any(n in text for n in plant["words"])):
                return True
    return False


def take(b, path):
    """Read findings.json of the open round. Returns the round."""
    log = _log(b)
    if not log["rounds"] or "findings" in log["rounds"][-1]:
        raise Stop("no round is waiting for findings: run `boardc review` first")
    r = log["rounds"][-1]
    if r["design"] != design(b):
        raise Stop("the design has changed since this round was packed. Its findings are about another board: run `boardc review` again")
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    miss = [k for k in ("findings", "checked", "not_checked") if k not in data]
    for i, f in enumerate(data.get("findings", []), 1):
        miss += [f"finding {i}: {k}" for k in ("where", "grade", "what", "evidence") if not f.get(k)]
        if f.get("grade") not in GRADES:
            miss.append(f"finding {i}: grade must be one of {', '.join(GRADES)}")
    if miss:
        raise Stop("findings.json is incomplete: " + "; ".join(miss[:8]))
    plant = json.loads((KEYS / f"{b.name}-{r['n']}.json").read_text())
    same = [f for f in data["findings"] if _is_plant(f, plant)]
    best = min(same, key=lambda f: GRADES.index(f["grade"]), default=None)
    rest = [f for f in data["findings"] if f is not best]
    r.update(reviewer=data.get("reviewer", ""), planted=plant["what"], caught=bool(best), caught_by=best["what"] if best else "", checked=data["checked"], not_checked=data["not_checked"],
             findings=[dict(id=f"{r['n']}.{i}", **{k: f.get(k, "") for k in ("where", "grade", "sure", "what", "evidence", "consequence", "fix")}) for i, f in enumerate(rest, 1)])
    _save(b, log)
    return r


def answer(b, which, verdict, why):
    log = _log(b)
    f = next((f for r in log["rounds"] for f in r.get("findings", []) if f["id"] == which), None)
    if not f:
        raise Stop(f"there is no finding {which}")
    if verdict not in ANSWERS or len(why.split()) < 4:
        raise Stop(f"answer with one of {', '.join(ANSWERS)} and a reason that someone else can check")
    f.update(answer=verdict, why=why)
    _save(b, log)
    return f


def _page(b, log):
    _, line = status(b, log)
    t = [f"# Reviews of {b.title}, revision {b.rev}", "", f"**{line}.**", "", "Made by `boardc review`. Every round was done by a reviewer who had not seen the design conversation or the earlier rounds. One fault was planted",
         "in each pack: a reviewer who misses it is replaced.", ""]
    for r in log["rounds"]:
        if "findings" not in r:
            t += [f"## Round {r['n']}", "", "Packed, waiting for a reviewer.", ""]
            continue
        t += [f"## Round {r['n']}, {r['started']}", "", f"Planted: {r['planted']}. " + (f"Found: \"{r['caught_by']}\"" if r["caught"] else "**Missed, so this round proves nothing.**"), ""]
        if r["findings"]:
            t += ["| | Where | Grade | Finding | Evidence | Answer |", "|---|---|---|---|---|---|"]
            t += ["| " + " | ".join(str(v).replace("|", "/").replace("\n", " ") for v in (f["id"], ", ".join(f["where"]), f["grade"], f["what"], f["evidence"], f"**{f['answer']}**: {f['why']}" if "answer" in f else "open")) + " |" for f in r["findings"]]
        else:
            t.append("No other findings.")
        t += ["", f"Checked by the reviewer: {len(r['checked'])} items. Not checked: " + ("; ".join(r["not_checked"]) or "nothing named") + ".", ""]
    return "\n".join(t)
