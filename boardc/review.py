"""Independent review by agents who did not design the board.

`boardc review <board>` makes a pack for each of two reviewers and hides a different planted fault in each. A new agent reads one pack and
writes findings.json. The designer answers each finding, but cannot close a serious one alone: a judge who knows neither side rules on what
the designer calls wrong, and only the user can accept a fault. The loop ends when two reviewers of the same design and copper both found
their planted fault, accounted for every part, and found nothing else that matters."""
import hashlib
import json
import os
import re
import shutil
import time
from pathlib import Path

from pcbgate import kicad

from . import datasheets, place, plant, sch
from .build import Stop, load
from .model import DesignError
from .sexp import dump, parse

NEED = 2                        # clean reviews of one design
LEAST = 4                       # designs to go through before giving up on a board that keeps failing
GRADES = ("dead", "degraded", "untidy")
ANSWERS = ("fixed", "wrong", "accepted")
PACKS = Path(os.environ.get("BOARDC_CACHE", Path.home() / ".cache" / "boardc")) / "review"      # away from the project, so that nobody reads the history by accident
STARTS = ["the chips: rebuild each one's connections from its datasheet, pin by pin, before you look at the calculations",
          "the outside world: every connector, cable, polarity, surge, short circuit and wrong plug a user can manage, then the power tree",
          "the power-up sequence and the firmware: straps, resets, clocks, default levels, what moves before the code runs, how it is programmed and debugged",
          "the copper and the mechanics: the layer plots, return paths, hot parts, heatsinks, clearances to cables and screws, hand soldering"]


# --- what a verdict is about --------------------------------------------------------------------------------------------

def design(b):
    """Changes with circuit, values, part choice and placement."""
    parts = [(p.ref, p.value, p.footprint, p.mpn, p.lcsc, p.volts, p.assemble, sorted(p.pins.items()), sorted(p.labels.items()), round(p.x, 2), round(p.y, 2), p.rot % 360)
             for p in b.parts.values() if p.assemble != "none"]
    return hashlib.sha256(json.dumps([b.size, b.stack.name, parts], default=str).encode()).hexdigest()[:16]


def copper(b):
    """Changes with every track, via and outline of a pour."""
    path = b.folder / "kicad" / f"{b.name}.kicad_pcb"
    if not path.exists():
        return ""
    t = path.read_text(encoding="utf-8")
    tracks = re.findall(r"\((?:segment|via)\s+\((?:start|at) [^)]*\)\s+\((?:end|size) [^)]*\)\s+\((?:width|drill) [^)]*\)", t)
    pours = re.findall(r"\(polygon\s+\(pts\s+(.*?)\)\s+\)\s", t, re.S)
    return hashlib.sha256("\n".join(sorted(re.sub(r"\s+", " ", x) for x in tracks + pours)).encode()).hexdigest()[:16]


def _log(b):
    path = b.folder / "review" / "log.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"rounds": []}


def _save(b, log):
    out = b.folder / "review"
    out.mkdir(exist_ok=True)
    (out / "log.json").write_text(json.dumps(log, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "REVIEW.md").write_text(_page(b, log), encoding="utf-8")


def _serious(f):
    return f["grade"] != "untidy"


def _real(r):
    return [f for f in r["findings"] if _serious(f) and f.get("answer") == "fixed"]


def _clean(b, log):
    """Reviews of exactly this design and copper that count: planted fault found, every part accounted for, nothing serious left, and none before a real fault."""
    done = [r for r in log["rounds"] if "findings" in r]
    after = max((r["n"] for r in done if _real(r)), default=0)
    d, c = design(b), copper(b)
    return [r for r in done if r["n"] > after and r["design"] == d and r.get("copper") == c and r["caught"] and "parts" in r and not _unasked(log, r)]


def twice(b, log=None):
    """Has it been through the full review, by two reviewers of exactly this design and copper?"""
    return len(_clean(b, log or _log(b))) >= NEED


def _unasked(log, r):
    """Faults from other boards that neither this reviewer nor a separate question about this very design has covered."""
    return [c["id"] for c in log.get("carried", []) if c["id"] not in r.get("carried", {}) and (c.get("answer") or {}).get("design") != r["design"]]


def unheard(log):
    """Faults from other boards that no attentive reviewer of this board, whatever its version, has been asked about."""
    asked = {k for r in log["rounds"] if r.get("caught") for k in r.get("carried", {})}
    return [c for c in log.get("carried", []) if c["id"] not in asked and "answer" not in c]


def unchecked(b, log=None):
    """({part: why} that no counting reviewer checked, [those whose datasheet lay in the pack])."""
    log = log or _log(b)
    rs = _clean(b, log)
    if not rs:
        return {}, []
    out = {k: v for k, v in rs[-1]["parts"].items() if all(str(r["parts"].get(k, "not checked")).lower().startswith("not checked") for r in rs)}
    return out, [k for k in out if any(k in r.get("sheets", []) for r in rs)]


def status(b, log=None):
    """(may be ordered, one line)."""
    good, line = _status(b, log)
    if good and (b.folder / "layout.py").exists():
        if not _clean(b, log or _log(b)):
            return False, line + ". The copper was drawn by hand, and nobody but the designer has looked at it as it is now: `boardc review --copper`"
        return True, line + ". The copper was drawn by hand, and a new reviewer has looked at exactly this copper"
    return good, line


def _status(b, log=None):
    log = log or _log(b)
    from . import circuit
    done = [r for r in log["rounds"] if "findings" in r]
    if not done:
        return circuit.state(b)
    every = [f for r in done for f in r["findings"]]
    open_ = [f["id"] for f in every if "answer" not in f]
    if open_:
        return False, f"{len(open_)} findings have no answer: {', '.join(open_)}"
    wait = [f["id"] for f in every if _serious(f) and f["answer"] == "wrong" and not f.get("judge") and "parts" in _round(log, f)]
    if wait:
        return False, f"The designer calls {', '.join(wait)} wrong. A judge has to rule on it: `boardc review --judge`"
    clean = _clean(b, log)
    if len(clean) >= NEED:
        gone, had = unchecked(b, log)
        if had:
            return False, f"Nobody checked {', '.join(had)}, although the datasheet was in the pack"
        kept = [f for f in every if f.get("user")]
        return True, f"Reviewed by {len(clean)} independent reviewers on exactly this design, after {len(done)} reviews in all. Each found the planted fault and nothing else that matters" + (
            ". Accepted by the user: " + "; ".join(f"{f['what']} (\"{f['user']}\")" for f in kept) if kept else "")
    if not twice(b, log):
        good, line = circuit.state(b)
        if good or any(r.get("scope") == "circuit" for r in done) or (b.folder / "board.py").exists() and any(circuit._whole(r) for r in done):
            return good, line
    last = done[-1]
    failed = len({r["design"] for r in done if _real(r)})
    why = (f"Review {last['n']} found {len(_real(last))} real problems. They were fixed, and nobody has looked since" if _real(last)
           else f"Review {last['n']} missed the planted fault, so it proves nothing" if not last["caught"]
           else "The design or its copper has changed since the last review" if (last["design"], last.get("copper")) != (design(b), copper(b))
           else f"A fault found on another board may apply here ({', '.join(_unasked(log, last))}). `boardc review --ask` settles that with one short question" if _unasked(log, last)
           else f"{len(clean)} of {NEED} clean reviews")
    if len(clean) == 0 and _unasked(log, last) and "--ask" in why:
        return False, why
    return False, why + f". {NEED - len(clean)} more clean review{'s' if NEED - len(clean) > 1 else ''} needed" + (
        f". This board failed with {failed} different designs: ask what the findings have in common before you go on" if failed >= LEAST else "")


def _round(log, f):
    return next(r for r in log["rounds"] if any(g is f or g["id"] == f["id"] for g in r.get("findings", [])))


# --- the pack ----------------------------------------------------------------------------------------------------------

def _open(b, p, q):
    """Why a pin has no net. Two reviewers took the gates that the layout still has to hand out for forgotten ones."""
    if q.number in p.nc:
        return "not connected: " + p.nc[q.number]
    if any(c.ref == p.ref and c.picked < 0 for c in b.choices):
        return "for the layout to give out" + ("; if it is left over, it goes to ground" if q.etype == "input" else "")
    return "not connected"


def _tables(bad, hide, placed=True):
    """The design as tables. bad carries the planted fault, hide names the blocks whose notes would betray it."""
    b = bad
    t = ["# The design", "", f"{b.title}, revision {b.rev}. {b.size[0]:g} x {b.size[1]:g} mm, {len(b.layers)} copper layers ({b.stack.name}), ambient {b.ambient[0]} to {b.ambient[1]} °C.", "",
         "## Supplies and nets with a budget", "", "| Net | Kind | Range | Normal | Worst current |", "|---|---|---|---|---|"]
    for n in b.nets.values():
        if n.amps or n.kind in ("power", "clock"):
            t.append(f"| {n.name} | {n.kind} | {n.v[0]:g} to {n.v[1]:g} V | {f'{n.work[0]:g} to {n.work[1]:g} V' if n.work else ''} | {f'{n.amps:g} A' if n.amps else ''} |")
    where = {}
    for p in b.parts.values():
        for q, n in p.pins.items():
            where.setdefault(n, []).append(f"{p.ref}.{q}")
    for c in b.choices:
        for n in c.nets if c.picked < 0 else ():
            where.setdefault(n, []).append(f"{c.ref} (pin chosen by the layout)")
    chosen = {(c.ref, q): f for c in b.choices if c.picked >= 0 for q, f in zip(c.options[c.picked][0], c.options[c.picked][2])}
    t += ["", "## Pins", "", "Every pin of every part with more than two pins, and of every connector. `Printed` is the text on the board beside the pin.", "`Also on the net` leaves out the rest when there are more than eight."]
    for p in b.parts.values():
        if p.assemble == "none" or len(p.sym.pins) <= 2 and p.ref[0] not in "JD":
            continue
        t += ["", f"### {p.ref}  {p.value}" + (f"  ({p.mpn})" if p.mpn and p.mpn != p.value else ""), "", f"Footprint `{p.footprint}`", "",
              "| Pad | Name | Printed | Net | Also on the net |", "|---|---|---|---|---|"]
        for q in sorted(p.sym.pins, key=lambda q: (len(q.number), q.number)):
            n = p.pins.get(q.number)
            also = [r for r in where.get(n, []) if r != f"{p.ref}.{q.number}"]
            use = chosen.get((p.ref, q.number))
            t.append(f"| {q.number} | {q.name}{f' as {use}' if use else ''} | {p.labels.get(q.number, '') if place.printable(p) else ''} | {n or _open(b, p, q)} | {', '.join(also[:8])}{f' and {len(also) - 8} more' if len(also) > 8 else ''} |")
    if waiting := [c for c in b.choices if c.picked < 0]:
        t += ["", "## Signals whose pin the layout will choose", "", "Every option is a legal function of the chip, from its maker's own table.", "", "| Chip | Signals | Functions | Ways |", "|---|---|---|---|"]
        for c in waiting:
            kinds = list(dict.fromkeys(" + ".join(o[2]) for o in c.options))
            t.append(f"| {c.ref} | {', '.join(c.nets)} | {'; '.join(kinds[:4])}{f'; and {len(kinds) - 4} more' if len(kinds) > 4 else ''} | {len(c.options)} |")
    t += ["", "## Two-pin parts", "", "Pad 1 of a diode is its cathode, pad 1 of a polarised capacitor its plus.", "", "| Part | Value | Rated | Pad 1 | Pad 2 | Maker's number | Footprint | Block |", "|---|---|---|---|---|---|---|---|"]
    for p in b.parts.values():
        if len(p.sym.pins) == 2 and p.ref[0] not in "J" and p.assemble != "none":
            t.append(f"| {p.ref} | {p.value} | {f'{p.volts:g} V' if p.volts else ''} | {p.pins.get('1', '')} | {p.pins.get('2', '')} | {p.mpn} | {p.footprint.split(':')[1]} | {p.group} |")
    if extras := [p for p in b.parts.values() if p.note.startswith("Needs")]:
        t += ["", "## Bought separately", "", "From the order sheet. Not soldered, so in no parts list.", "", *[f"- {p.ref}: {p.note}." for p in extras]]
    if placed:
        t += ["", "## Placement", "", "Millimetres from the top left corner, y down, seen from the top.", "", "| Part | x | y | Turned | Side | Cable leaves to |", "|---|---|---|---|---|---|"]
        t += [f"| {p.ref} | {p.x:.1f} | {p.y:.1f} | {p.rot:g}° | {p.side} | {p.edge} |" for p in b.parts.values()]
        t += ["", "## Distances that were asked for", "", "| Pin | To | Is | Wanted |", "|---|---|---|---|"] + [f"| {a} | {z} | {d:.1f} mm | {m:g} mm |" for a, z, d, m, _ in place.near_report(b)]
    for name, g in b.groups.items():
        if g["notes"] and name not in hide:
            t += ["", f"Designer's notes on {name}: " + " ".join(g["notes"])]
    return "\n".join(t) + "\n"


def _calcs(b, supply, hide=(), skip=()):
    t = ["# The designer's calculations", "", "Read these after you have formed your own view. Check the formula, the inputs and the limit, not only the result. Not every block is listed.", ""]
    for g in b.groups:
        rows = [c for c in b.calcs if c.group == g and not any(s in f"{c.title} {c.formula} {c.source} {c.why}" for s in skip)]          # a sentence elsewhere can name the true part
        if rows and g not in hide:
            t += [f"## {g}", "", "| Quantity | Result | Allowed | Formula | Limit from | Why |", "|---|---|---|---|---|---|"]
            t += [f"| {c.title} | {c.value:.4g} {c.unit} | {'' if c.lo is None else f'{c.lo:.4g}'} .. {'' if c.hi is None else f'{c.hi:.4g}'} | {c.formula} | {c.source} | {c.why} |".replace("\n", " ") for c in rows] + [""]
    if b.ruled:
        t += ["## Rules of thumb that the designer set aside", "", "Judge whether the reason holds.", "", *[f"- {r['check']}: {r['why']}" for r in b.ruled], ""]
    if supply:
        t += ["## Solved on the finished copper", "", "| Supply | Current | Worst drop |", "|---|---|---|"] + [f"| {r['net']} | {r['amps']:.2f} A | {r['drop'] * 1000:.1f} mV |" for r in supply if "error" not in r]
    return "\n".join(t) + "\n"


def short(text, most=320):
    """Whole sentences, up to about so many letters."""
    out = ""
    for s in re.split(r"(?<=[.!?]) (?=[A-Z])", text):
        if out and len(out) + len(s) > most:
            break
        out += (" " if out else "") + s
    return out if len(out) <= 2 * most else out[:most].rpartition(" ")[0] + " ..."


def asked(b):
    """What the last attentive reviewer of this board would have asked the user."""
    for r in reversed(_log(b)["rounds"]):
        if r.get("caught") and r.get("questions"):
            return r["questions"]
    return []


def _request(b):
    from . import needs
    doc = re.search(r'^\s*"""(.*?)"""', (b.folder / "board.py").read_text(encoding="utf-8"), re.S)
    text = "\n".join(l.strip() for l in (doc[1] if doc else b.title).strip().splitlines())
    if b.outside:
        text += "\n\nWhat will be connected, and who said so. What is assumed may be wrong: say what the board does then.\n\n| Connector | What | In numbers | Source |\n|---|---|---|---|\n" + "\n".join(
            f"| {at} | {what} | {nums} | {said} |" for at, what, nums, said, _ in needs.table(b))
    return text


FILES = """- `DESIGN.md`: supplies, every pin of every chip and connector with its net, all other parts, positions
- `schematic.pdf`, `layers.pdf` (one copper layer per page), `top.png`, `bottom.png`, `angle.png`
- `datasheets/`: the datasheet of the very part that would be ordered, where one could be fetched
- `CALCULATIONS.md`: the designer's arithmetic. Open it last"""


def _brief(b, n, bad, have, lost, carried):
    subj = datasheets.subjects(bad)
    rows = "\n".join(f"| {k} | {', '.join(p.ref for p in ps)} | {'`datasheets/' + have[k] + '`' if k in have else 'none could be fetched'} |" for k, ps in subj.items())
    ask = ("""
## Faults found on other boards

These were found on boards that share a part or a circuit with this one. For each, say in `carried` whether it applies here, and why.

""" + "\n".join(f"- `{c['id']}` ({c['grade']}, about {', '.join(c['parts']) or 'the same circuit block'}): {c['what']}" for c in carried) + "\n") if carried else ""
    more = """,
 "carried": {"board/1.2": "does not apply: reason with evidence, or: applies, see finding"}""" if carried else ""
    return f"""# Review of {b.title}, revision {b.rev}

You did not design this board. Your job is to find what would make it fail: dead on arrival, damaged by normal use, unreliable, or impossible to
build, program or debug. Being polite about it helps nobody: boards cost weeks.

Work only from this folder and from datasheets. Do not look at the project this folder came from or at its history: they would tell you what the
designer believed.

## What was asked for

{_request(b)}

## What you have

{FILES}

ERC, DRC, schematic against board, voltage drop, track heating and the pads of every order code have been checked by machine. Do not repeat that. Look for
what a machine cannot know: a wrong idea.

**One serious fault was planted in this pack.** It is shown the same way in every document, so comparing them with each other will not find it. It can be in the
circuit, in a value, in the choice of a part, in the printing or in the copper. A review that does not report it will be thrown away. Real faults may be there too,
and they are what matters.

## How

1. Read the request. Write down what this board must do and survive, before you look at the design.
2. Begin with {STARTS[(n - 1) % len(STARTS)]}.
3. Then cover the rest: power and protection, each chip's required connections, levels and polarities, what happens before firmware runs, connectors
   and cables, faults a user can cause, layout of the sensitive parts, assembly, first power-up.
4. Look at every picture and at every page of the PDFs, one layer at a time.
5. Account for every part in the table below: does it do what this place needs, is it within its ratings, are its pins right?
6. For each finding, try to prove yourself wrong before you write it down. A finding needs evidence: a datasheet and page, a pin and its net, or a
   calculation. A file in `datasheets/` can be for a relative of the part: check its title first.

## Parts to account for

| Part | Used as | Datasheet |
|---|---|---|
{rows}
{ask}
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
 "parts": {{"{next(iter(subj))}": "ok: what you compared, with the page. Or: finding. Or: not checked: why"}},
 "checked": ["what else you verified, one item each, with the source"],
 "not_checked": ["what you could not verify, and why"]{more}
}}
```

`parts` needs one entry for every line of the table. `grade` is `dead` (does not work, or is damaged), `degraded` (works sometimes, or outside a limit, or
fails in a situation the user must expect) or `untidy` (works, could be better). An empty list of findings is a good result if it is true. Do not add findings to look useful.
"""


def _draw(b, pro, out, bad, fault=None):
    """Schematic, plots and pictures of the board, with the fault drawn in if there is one."""
    from . import report, shapes
    tmp = out / "tmp"
    shutil.copytree(pro.root, tmp, ignore=shutil.ignore_patterns("*.kicad_sch", "pcbgate-*", "*.lck", "*-backups"))
    sch.write(bad, tmp)
    kicad.run("sch", "export", "pdf", "-o", out / "schematic.pdf", tmp / f"{b.name}.kicad_sch")
    tree = parse(pro.file("pcb").read_text(encoding="utf-8"))
    work = kicad.Project(tmp, b.name)
    if fault:
        plant.draw(tree, fault, bad)
    work.file("pcb").write_text(dump(tree) + "\n", encoding="utf-8")
    if fault and fault.kind == "slit":
        kicad.run("pcb", "drc", "--refill-zones", "--save-board", "--format", "json", "-o", tmp / "refill.json", work.file("pcb"))
    shapes.gather(work.file("pcb"), offline=True)
    for side in ("top", "bottom", "angle"):
        report.render(work, side).save(out / f"{side}.png")
    page = re.sub(r'\(paper "[^"]*"\)', f'(paper "User" {2 * (b.size[0] + 60):g} {2 * (b.size[1] + 60):g})', work.file("pcb").read_text(encoding="utf-8"), count=1)
    work.file("pcb").write_text(page, encoding="utf-8")                              # twice the size, on a sheet that holds all of it
    kicad.run("pcb", "export", "pdf", "--mode-multipage", "--layers", ",".join(b.layers), "--common-layers", "Edge.Cuts,F.Fab", "--scale", "2", "-o", out / "layers.pdf", work.file("pcb"))
    shutil.rmtree(tmp)


def _names(b, bad, fault, subj):
    """{name in the pack: true name}. Only the planted part goes by another name in the log."""
    here = {datasheets.label(bad.parts[r]): datasheets.label(b.parts[r]) for r in fault.where if r in b.parts and r in bad.parts} if fault.kind != "slit" else {}
    return {k: here.get(k, k) for k in subj}


def pack(b, pro, supply=None, count=None):
    """Packs for the reviews that are still missing. Returns [(path, number)]."""
    log = _log(b)
    log["rounds"] = rounds = [r for r in log["rounds"] if "findings" in r]                # a pack that nobody reviewed is replaced
    open_ = [f["id"] for r in rounds for f in r["findings"] if "answer" not in f]
    if open_:
        raise Stop(f"these findings still have no answer: {', '.join(open_)}")
    count = count or max(1, NEED - len(_clean(b, log)))
    tree = parse(pro.file("pcb").read_text(encoding="utf-8"))
    from . import circuit
    d, c, sigs, out = design(b), copper(b), circuit.blocks(load(b.folder)), []
    past, kinds = [r.get("planted") for r in rounds], []
    keys = b.folder / "review" / "keys"
    keys.mkdir(parents=True, exist_ok=True)
    (keys / ".gitignore").write_text("*\n")
    for _ in range(count):
        n = max([r["n"] for r in rounds], default=0) + 1
        name = hashlib.sha256(f"{b.name}|{d}|{c}|{n}".encode()).hexdigest()[:10]
        fault = plant.choose(b, tree, name, past, kinds)
        if fault is None:
            raise DesignError("nothing on this board can carry a planted fault")
        past.append(fault.what), kinds.append(fault.kind)
        bad, hide = plant.spoil(b, fault)
        folder = PACKS / name
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True)
        have, lost = datasheets.gather(bad, folder / "datasheets")
        carried = log.get("carried", [])
        (folder / "BRIEF.md").write_text(_brief(b, n, bad, have, lost, carried), encoding="utf-8")
        (folder / "DESIGN.md").write_text(_tables(bad, hide), encoding="utf-8")
        (folder / "CALCULATIONS.md").write_text(_calcs(b, supply, hide, [b.parts[r].mpn for r in fault.where if r in b.parts and b.parts[r].mpn] if fault.kind == "part" else ()), encoding="utf-8")
        _draw(b, pro, folder, bad, fault)
        subj = list(datasheets.subjects(bad))
        real = _names(b, bad, fault, subj)
        (keys / f"{n}.json").write_text(json.dumps(dict(fault.record(), ask=subj, names=real, carried=[x["id"] for x in carried])))
        rounds.append(dict(n=n, pack=name, design=d, copper=c, blocks=sigs, loads=circuit.loads(load(b.folder)), home={p.ref: p.group for p in b.parts.values()}, started=time.strftime("%Y-%m-%d"), sheets=[real.get(k, k) for k in have]))
        out.append((folder, n))
    _save(b, log)
    return out


# --- findings and answers ------------------------------------------------------------------------------------------------

def take(b, path):
    """Read a reviewer's findings.json. Returns the review."""
    path, log = Path(path), _log(b)
    home = path.resolve().parent.name
    done = next((r for r in log["rounds"] if r.get("pack") == home and "findings" in r), None)
    sha = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    if done and not done["caught"] and done.get("sha") == sha:          # the very same words may be judged again, after this tool has learned to read them
        done.pop("findings")
    elif done:                                    # never book it to another review that happens to be open
        raise Stop(f"these findings were already read, as review {done['n']}")
    waiting = [r for r in log["rounds"] if "findings" not in r]
    r = next((r for r in waiting if r.get("pack") == home), waiting[0] if len(waiting) == 1 else None)
    if r is None:
        raise Stop("no review is waiting for these findings: run `boardc review` first" if not waiting else f"which review is this? Put the file back into its pack folder: {', '.join(r.get('pack', '?') for r in waiting)}")
    from . import circuit
    if (r["design"], r.get("copper")) != ((circuit._hash(circuit.blocks(load(b.folder))), "") if r.get("scope") == "circuit" else (design(b), copper(b))):
        raise Stop("the board has changed since this review was packed. Its findings are about another board: run `boardc review` again")
    key = b.folder / "review" / "keys" / f"{r['n']}.json"
    if not key.exists():
        raise Stop(f"{key} is gone, so nobody can tell whether the planted fault was found. Run `boardc review` again for a new pack")
    fault = json.loads(key.read_text())
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise Stop(f"{path.name} is not valid JSON: {e}") from None
    miss = [k for k in ("findings", "parts", "checked", "not_checked") if k not in data]
    for i, f in enumerate(data.get("findings", []), 1):
        if isinstance(f.get("where"), str):
            f["where"] = [w for w in re.split(r"[,\s]+", f["where"]) if w]
        miss += [f"finding {i}: {k}" for k in ("where", "grade", "what", "evidence") if not f.get(k)]
        if f.get("grade") not in GRADES:
            miss.append(f"finding {i}: grade must be one of {', '.join(GRADES)}")
    miss += [f"parts: no entry for {k}" for k in fault["ask"] if not str(data.get("parts", {}).get(k, "")).strip()]
    miss += [f"carried: no answer to {k}" for k in fault["carried"] if not str(data.get("carried", {}).get(k, "")).strip()]
    if miss:
        raise Stop("findings.json is incomplete. Ask the same reviewer to complete it: " + "; ".join(miss[:12]) + (f" and {len(miss) - 12} more" if len(miss) > 12 else ""))
    best = min((f for f in data["findings"] if plant.found(f, fault)), key=lambda f: GRADES.index(f["grade"]), default=None)
    rest = [f for f in data["findings"] if f is not best]
    r.update(sha=sha, reviewer=re.sub(r"\s*\(?\bclaude-[a-z]+-[\w.-]+\)?", "", str(data.get("reviewer", "")), flags=re.I), planted=fault["what"], caught=bool(best), caught_by=best["what"] if best else "", checked=data["checked"], not_checked=data["not_checked"],
             parts={fault["names"].get(k, k): data["parts"][k] for k in fault["ask"]}, carried={k: data["carried"][k] for k in fault["carried"]},
             findings=[dict(id=f"{r['n']}.{i}", **{k: f.get(k, "") for k in ("where", "grade", "sure", "what", "evidence", "consequence", "fix")}) for i, f in enumerate(rest, 1)])
    if "questions" in data:
        r["questions"] = data["questions"]
    _save(b, log)
    return r


def _find(log, which):
    f = next((f for r in log["rounds"] for f in r.get("findings", []) if f["id"] == which), None)
    if not f:
        raise Stop(f"there is no finding {which}")
    return f


def answer(b, which, verdict, why, user="", rule=""):
    log = _log(b)
    f = _find(log, which)
    if verdict not in ANSWERS or len(why.split()) < 4:
        raise Stop(f"answer with one of {', '.join(ANSWERS)} and a reason that someone else can check")
    if _serious(f) and verdict == "accepted" and len(user.split()) < 3:
        raise Stop(f"{which} is graded {f['grade']}, so only the user can accept it. Ask them, and pass their own words with --user-said. The words are printed on the order sheet")
    if _serious(f) and verdict == "wrong" and f.get("judge", {}).get("verdict") == "right":
        raise Stop(f"a judge has already ruled that {which} is right: {f['judge']['evidence']}")
    f.update(answer=verdict, why=why)
    if rule:
        if verdict != "fixed" or not ruled(b, rule)[0]:
            raise Stop(f"the bench has no demand or situation with the words {rule!r} on this board, or it is not met. --rule is for a fault that the bench finds now")
        f["rule"] = rule
    if user:
        f["user"] = user
    _save(b, log)
    return f


# --- the judge -------------------------------------------------------------------------------------------------------------

def disputes(log):
    return [f for r in log["rounds"] for f in r.get("findings", []) if _serious(f) and f.get("answer") == "wrong" and not f.get("judge") and "parts" in r]


def pack_disputes(b, pro, supply=None):
    """A pack without any planted fault, for an agent who was neither designer nor reviewer."""
    log = _log(b)
    fs = disputes(log)
    if not fs:
        raise Stop("nothing is in dispute")
    folder = PACKS / hashlib.sha256(f"{b.name}|judge|{[f['id'] for f in fs]}|{design(b)}".encode()).hexdigest()[:10]
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    datasheets.gather(b, folder / "datasheets")
    (folder / "DESIGN.md").write_text(_tables(b, ()), encoding="utf-8")
    (folder / "CALCULATIONS.md").write_text(_calcs(b, supply), encoding="utf-8")
    _draw(b, pro, folder, b)
    cases = "\n".join(f"### {f['id']}\n\n- Claim: {f['what']}\n- Where: {', '.join(f['where'])}\n- Evidence for it: {f['evidence']}\n- Said to follow: {f['consequence']}\n- Objection: {f['why']}\n" for f in fs)
    (folder / "BRIEF.md").write_text(f"""# Rule on a dispute about {b.title}, revision {b.rev}

Two engineers disagree about the claims below. One says there is a fault, the other says there is none. You were neither. Find out for each claim who is right,
from this folder and from datasheets, not from who sounds surer. Do not look at the project this folder came from.

## What the board is for

{_request(b)}

## What you have

{FILES}

## The claims

{cases}
## What to write

`verdict.json` in this folder:

```json
{{"verdicts": [{{"id": "{fs[0]['id']}", "verdict": "right", "evidence": "datasheet and page, or numbers"}}]}}
```

`right` means that the claimed fault is real, `wrong` that it is not. When the documents do not settle it, the claim counts as `right`: an open question on a board is a fault.
""", encoding="utf-8")
    return folder


def rule(b, path):
    """Read verdict.json. A claim that is right goes back to the designer, who can no longer call it wrong."""
    log = _log(b)
    try:
        rows = json.loads(Path(path).read_text(encoding="utf-8"))["verdicts"]
        by = {v["id"]: v for v in rows if v["verdict"] in ("right", "wrong") and v["evidence"].strip()}
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise Stop(f"{Path(path).name} cannot be read: {type(e).__name__} {e}") from None
    out = []
    for f in disputes(log):
        if f["id"] not in by:
            raise Stop(f"no verdict with evidence on {f['id']}")
        f["judge"] = dict(verdict=by[f["id"]]["verdict"], evidence=by[f["id"]]["evidence"], objection=f["why"])
        if f["judge"]["verdict"] == "right":
            f.pop("answer"), f.pop("why")
        out.append(f)
    _save(b, log)
    return out


# --- questions -----------------------------------------------------------------------------------------------------------------

def questions(b, log):
    """Faults of other boards that a finished review of this design was not asked about."""
    rs = [r for r in log["rounds"] if "parts" in r and r["design"] == design(b)]
    late = {c["id"] for c in unheard(log)}
    return [c for c in log.get("carried", []) if c["id"] in late or rs and any(c["id"] in _unasked(log, r) for r in rs)]


def pack_questions(b, pro, supply=None):
    """A short pack for one new agent: does a fault that was found on another board apply to this one? A finished board needs no full review for that."""
    log = _log(b)
    asked = questions(b, log)
    if not asked:
        raise Stop("there is no open question about this design")
    folder = PACKS / hashlib.sha256(f"{b.name}|ask|{[c['id'] for c in asked]}|{design(b)}".encode()).hexdigest()[:10]
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    datasheets.gather(b, folder / "datasheets")
    (folder / "DESIGN.md").write_text(_tables(b, ()), encoding="utf-8")
    (folder / "CALCULATIONS.md").write_text(_calcs(b, supply), encoding="utf-8")
    _draw(b, pro, folder, b)
    cases = "\n".join(f"### {c['id']}\n\n- Fault there: {c['what']}\n- Evidence there: {c['evidence']}\n- Shared with this board: {', '.join(c['parts']) or 'the same circuit block'}\n" for c in asked)
    (folder / "BRIEF.md").write_text(f"""# Does it apply to {b.title}, revision {b.rev}?

The faults below were found on other boards that share a part or a circuit with this one. You designed neither. Say for each whether this board has the same fault, from
this folder and from datasheets. Do not look at the project this folder came from. You need not review the rest of the board.

## What the board is for

{_request(b)}

## What you have

{FILES}

## The faults

{cases}
## What to write

`answers.json` in this folder:

```json
{{"answers": [{{"id": "{asked[0]['id']}", "applies": false, "where": ["Q1.3", "only if it applies: the parts of this board"], "evidence": "the pins, values and datasheet page that settle it"}}]}}
```

When the documents do not settle it, the answer is `true`: an open question on a board is a fault.
""", encoding="utf-8")
    return folder


def hear(b, path):
    """Read answers.json. A fault that applies becomes a finding of this board."""
    log = _log(b)
    try:
        by = {a["id"]: a for a in json.loads(Path(path).read_text(encoding="utf-8"))["answers"] if isinstance(a["applies"], bool) and a["evidence"].strip()}
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise Stop(f"{Path(path).name} cannot be read: {type(e).__name__} {e}") from None
    asked = questions(b, log) or [c for c in log.get("carried", []) if c["id"] in by and "answer" not in c]
    miss = [c["id"] for c in asked if c["id"] not in by]
    if miss:
        raise Stop(f"no answer with evidence on {', '.join(miss)}")
    real = [r for r in log["rounds"] if "parts" in r]
    last = ([r for r in real if r["design"] == design(b)] or real)[-1]                   # the board may have changed while the question was out
    for c in asked:
        a = by[c["id"]]
        c["answer"] = dict(design=last["design"], applies=a["applies"], evidence=a["evidence"])
        if a["applies"]:
            last["findings"].append(dict(id=f"{last['n']}.{len(last['findings']) + 1}", where=[w for w in a.get("where", []) if str(w).partition(".")[0] in b.parts] or c["parts"] or ["board"], grade=c["grade"], sure="high", source=c.get("source", c["id"]), what=c["what"], evidence=a["evidence"], consequence="", fix=""))
    _save(b, log)
    return asked


# --- other boards ------------------------------------------------------------------------------------------------------------

def ruled(b, rule):
    """(does the bench ask this of the board, and is it met, in how many places)"""
    from . import bench, needs
    r = bench.run(b)
    rows = [(f"{d.id} {d.text}", d.ok) for d in r.asks] + [(f"{x.case.group} {x.case.name}: {x.what}", x.ok or bool(getattr(x, "why", ""))) for x in r.rows] + [(text, ok) for ok, text, _, _ in needs.paper(b)]
    hit = [ok for text, ok in rows if rule.lower() in text.lower()]
    return bool(hit) and all(hit), len(hit)


def carry(b, f, folders=None):
    """Tell the boards beside this one about a real fault, if they share the part or the block it was found in. Returns their names.

    Connectors and fuses are everywhere and say nothing. When the fault has become a rule of the bench, and the rule is met on the other board, the machine has answered for it."""
    if not _serious(f) or f.get("answer") != "fixed":
        return []
    refs = [str(w).partition(".")[0] for w in f["where"]]
    here = [b.parts[r] for r in refs if r in b.parts]
    special = set(datasheets.subjects(b))
    parts = ({datasheets.label(p) for p in here if p.ref[0] not in "JF"} or {datasheets.label(p) for p in here}) & special
    blocks = {b.groups[p.group].get("block") for p in here if p.group in b.groups} - {"", None}
    told = []
    for path in folders if folders is not None else sorted(b.folder.parent.glob("*/board.py")):
        if path.parent.resolve() == b.folder.resolve():
            continue
        try:
            o = load(path.parent)
        except (Stop, DesignError, OSError, SyntaxError):
            continue
        same = parts & set(datasheets.subjects(o))
        if not same and not blocks & {g.get("block") for g in o.groups.values()}:
            continue
        log = _log(o)
        name = f"{b.name}/{f['id']}"
        first = f.get("source", name)                        # an inherited fault goes on under its first name: nobody is asked twice, and it does not come home
        if first.partition("/")[0] == o.name or any(c.get("source", c["id"]) == first and c["id"] != name for c in log.get("carried", [])):
            continue
        if all(c["id"] != name for c in log.setdefault("carried", [])):
            log["carried"].append(dict(id=name, source=first, grade=f["grade"], what=f["what"], evidence=f["evidence"], parts=sorted(same)))
            met, n = ruled(o, f["rule"]) if f.get("rule") else (False, 0)
            if met:
                log["carried"][-1]["answer"] = dict(design="", applies=False, evidence=f"The bench asks this of every board now (\"{f['rule']}\"), and it is met here in {n} place{'s' if n > 1 else ''}. No agent was asked.")
            _save(o, log)
            if met:
                continue
        told.append(o.name)
    return told


def _page(b, log):
    _, line = status(b, log)
    t = [f"# Reviews of {b.title}, revision {b.rev}", "", f"**{line}.**", "", "Made by `boardc review`. Every review was done by an agent that had not seen the design conversation or the other reviews. One fault was planted in each",
         "pack: a reviewer who misses it is replaced.", ""]
    gone, _ = unchecked(b, log)
    if gone:
        t += ["No reviewer could check these:", "", *[f"- {k}: {str(v).partition(':')[2].strip() or v}" for k, v in gone.items()], ""]
    said = [c for c in log.get("carried", []) if c.get("answer")]
    if said:
        t += ["Asked separately about faults of other boards:", "", *[f"- {c['id']}: {'applies' if c['answer']['applies'] else 'does not apply'}. {c['answer']['evidence']}" for c in said], ""]
    for r in log["rounds"]:
        if "findings" not in r:
            t += [f"## Review {r['n']}", "", "Packed, waiting for a reviewer.", ""]
            continue
        t += [f"## Review {r['n']}, {r['started']}", "", f"Planted: {r['planted']}. " + (f"Found: \"{r['caught_by']}\"" if r["caught"] else "**Missed, so this review proves nothing.**"), ""]
        if "parts" not in r:
            t += ["Made under the first rules, which did not ask for every part. It does not count any more.", ""]
        if r["findings"]:
            t += ["| | Where | Grade | Finding | Evidence | Answer |", "|---|---|---|---|---|---|"]
            for f in r["findings"]:
                said = f"**{f['answer']}**: {f['why']}" if "answer" in f else "open"
                said += f" **Judge**: the claim is {f['judge']['verdict']}. {f['judge']['evidence']}" if f.get("judge") else ""
                said += f" **User**: \"{f['user']}\"" if f.get("user") else ""
                t.append("| " + " | ".join(str(v).replace("|", "/").replace("\n", " ") for v in (f["id"], ", ".join(f["where"]), f["grade"], f["what"], f["evidence"], said)) + " |")
        else:
            t.append("No other findings.")
        if r.get("carried"):
            t += ["", "Asked about faults of other boards:", "", *[f"- {k}: {v}" for k, v in r["carried"].items()]]
        if r.get("parts"):
            ok = [k for k, v in r["parts"].items() if not str(v).lower().startswith("not checked")]
            t += ["", f"Parts accounted for: {len(ok)} of {len(r['parts'])}."]
        t += ["", "Not checked: " + ("; ".join(map(str, r["not_checked"])) or "nothing named") + ".", ""]
    return "\n".join(t)
