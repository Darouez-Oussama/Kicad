"""One independent check of the circuit, before anything is placed.

Of the 23 serious faults that reviewers found in finished boards, none was in the copper. So the circuit is what a second pair of eyes looks at, while a
change still costs a minute. Every block has a fingerprint of its parts, values and wiring. A block that independent reviewers have already passed, on this board
or on another one, is not checked again: the reviewer gets what is new, and how it is connected with the rest."""
import collections
import hashlib
import json
import random
import shutil
import time
from pathlib import Path

from . import bench, datasheets, plant, review
from .build import Stop, from_kicad, load

LINKS = "Connections between the blocks"
SHIPPED = Path(__file__).with_name("proven.json")


# --- fingerprints ------------------------------------------------------------------------------------------------------------------

def _hash(x):
    return hashlib.sha256(json.dumps(x, default=str).encode()).hexdigest()[:16]


def blocks(b):
    """{title: fingerprint}. The same circuit has the same fingerprint on every board, whatever its nets and references are called."""
    name = {p.ref: {q.number: q.name for q in p.sym.pins} for p in b.parts.values()}
    ends = collections.defaultdict(list)                     # net -> [(group, part, pin)]
    for p in b.parts.values():
        if p.assemble != "none":
            for n, net in p.pins.items():
                ends[net].append((p.group, p, name[p.ref].get(n, n)))
    for c in b.choices:
        for i, net in enumerate(c.nets):
            p = b.parts[c.ref]
            ends[net].append((p.group, p, "/".join(sorted({o[2][min(i, len(o[2]) - 1)] for o in c.options}))[:200]))

    def token(net, group):
        n = b.nets[net]
        if n.kind == "ground":
            return "GND"
        volts = [round(x, 2) for x in (n.work or n.v)] if n.kind == "power" else ""
        if volts and volts[0] > 0.9 * volts[1]:              # a regulated rail: its nominal voltage is what a circuit was checked for
            volts = [round(sum(volts) / 2, 1)]
        return [n.kind, volts, sorted([p.mpn or p.value, pin] for g, p, pin in ends[net] if g == group)]

    out = {}
    for title in b.groups:
        parts = [p for p in b.parts.values() if p.group == title and p.assemble != "none"]
        if parts:
            chosen = {net for c in b.choices for net in c.nets if c.picked >= 0}      # which pin carries them is the layout's business
            out[title] = _hash(sorted(json.dumps([p.mpn or p.value, p.value.split()[0] if p.ref[0] in "RCL" else "", p.footprint,
                                                  sorted(([name[p.ref].get(n, n), token(net, title)] for n, net in p.pins.items() if net not in chosen), key=str)], default=str) for p in parts))
    shared = sorted(json.dumps([b.nets[net].kind, sorted({(p.mpn, pin) for _, p, pin in e if p.ref[0] not in "RCLT"})], default=str)
                    for net, e in ends.items() if len({g for g, _, _ in e}) > 1 and net != "GND")
    out[LINKS] = _hash(shared)
    return out


def passed(log):
    """({fingerprint: title} of the blocks that an attentive reviewer found nothing serious in, {fingerprint} of those with a real fault)."""
    good, bad = {}, set()
    for r in log.get("rounds", []):
        if "blocks" not in r or "findings" not in r:
            continue
        at = lambda f: {r["home"].get(str(w).partition(".")[0]) for w in f["where"]} - {None}
        real = [f for f in r["findings"] if review._serious(f) and f.get("answer") != "wrong"]
        hit = {t for f in real for t in at(f) or {LINKS}}
        bad |= {sig for t, sig in r["blocks"].items() if t in hit}
        if r.get("caught") and all("answer" in f for f in r["findings"]):
            good.update({sig: t for t, sig in r["blocks"].items() if t not in hit})
    return good, bad


def proven(b):
    """What independent reviewers have passed: on this board, on the boards beside it, and on the boards that this tool came with. One real fault takes a block off the list."""
    out = {k: v["title"] for k, v in json.loads(SHIPPED.read_text(encoding="utf-8")).items()} if SHIPPED.exists() else {}
    wrong = set()
    for path in sorted(b.folder.parent.glob("*/review/log.json")):
        good, bad = passed(json.loads(path.read_text(encoding="utf-8")))
        out.update(good)
        wrong |= bad
    return {k: v for k, v in out.items() if k not in wrong}


def fresh(b):
    """The blocks that nobody has checked yet."""
    known = proven(b)
    return [t for t, sig in blocks(b).items() if sig not in known]


def state(b):
    """(checked, one line) for a board as board.py describes it."""
    if not (b.folder / "board.py").exists():
        return False, "Not reviewed yet. Run `boardc review --circuit`"
    b = load(b.folder)
    new = fresh(b)
    if new:
        return False, "Nobody independent has checked " + ", ".join(new) + ". Run `boardc review --circuit`"
    log = review._log(b)
    here = [r for r in log["rounds"] if r.get("scope") == "circuit" and "findings" in r]
    n = len(blocks(b)) - 1
    return True, f"Circuit checked before the layout: {n} blocks and their connections, each passed by an independent reviewer who found a planted fault" + (
        f" ({len(here)} check{'s' * (len(here) > 1)} for this board, the rest on boards before it)" if here else "")


# --- the pack ------------------------------------------------------------------------------------------------------------------------

def _cards(b, titles, skip):
    """What the design took from the datasheets, so that a second reader can compare."""
    t = ["# What the designer read in the datasheets", "", "The simulation is only as good as these figures. Compare them with the pages named. Not every part is listed.", ""]
    seen = set()
    for p in b.parts.values():
        c = bench.card(b, p)
        if not c or p.group not in titles or p.ref in skip or p.mpn in seen:
            continue
        seen.add(p.mpn)
        t += [f"## {p.mpn}", "", f"{c['doc']}", ""]
        for key, text in (("abs", "Absolute maximum, volts to ground"), ("run", "Normal range"), ("reset", "Pins until firmware runs"), ("pull", "Resistors inside"), ("quiet", "Level needed while nobody drives the pin")):
            if key in c:
                t.append(f"- {text}: " + "; ".join(f"`{k}` {' to '.join(map(str, v)) if isinstance(v, list) else v}" for k, v in c[key].items()))
        rest = {k: v for k, v in c.items() if k not in ("doc", "model", "abs", "run", "reset", "pull", "quiet", "asks", "supply", "logic", "bus", "inner")}
        if rest:
            t.append("- Other figures: " + ", ".join(f"{k} = {v}" for k, v in rest.items()))
        t += [f"- It asks for: {q['text']}" for q in c.get("asks", [])] + [""]
    return "\n".join(t) + "\n"


def _bench(r, skip):
    """What happened on the bench, without the rows that would betray the planted fault."""
    t = ["# What the simulator did with the circuit", "", "Every situation was solved as a circuit. For each kind, the value that came closest to a limit. Not every part is listed.",
         "Your question is not whether these numbers are right. It is **which situation is missing**.", "", "| Situations | Result |", "|---|---|"]
    t += [f"| {name} | {how} |" for area, name, _, how, _ in r.checks() if area == "Bench" and not any(s in how for s in skip)]
    t += ["", "All situations: " + "; ".join(dict.fromkeys(c.name for c in r.cases)) + "."]
    t += ["", "## How the demands of the datasheets are met", "", "| Part | Demand | Met by |", "|---|---|---|"]
    t += [f"| {d.ref} {d.part} | {d.text} | {d.how} |" for d in r.asks if d.ref not in skip and not any(s in d.how or s == d.part for s in skip)]
    return "\n".join(t) + "\n"


def _brief(b, new, subj, have, asks, spot):
    old = [t for t in blocks(b) if t not in new and t != LINKS]
    rows = "\n".join(f"| {k} | {', '.join(p.ref for p in ps)} | {'`datasheets/' + have[k] + '`' if k in have else 'none could be fetched'} |" for k, ps in subj.items())
    carried = ("\n## Faults found on other boards\n\nSay for each in `carried` whether it applies here, and why.\n\n" + "\n".join(f"- `{c['id']}`: {c['what']}" for c in asks) + "\n") if asks else ""
    more = ',\n "carried": {"board/1.2": "does not apply: reason with evidence, or: applies, see finding"}' if asks else ""
    return f"""# Check of a circuit: {b.title}, revision {b.rev}

You did not design this. Nothing is placed yet, so everything can still be changed at no cost. Find what would make the finished board fail: dead, damaged by normal
use, unreliable, or impossible to build, program or debug.

Work only from this folder and from datasheets. Do not look at the project this folder came from.

## What was asked for

{review._request(b)}

## What is new, and yours to check completely

{chr(10).join('- ' + t for t in new)}

{'Already passed by independent reviewers on other boards, so check only how they are connected here: ' + ', '.join(old) + '.' if old else ''}

## What you have

- `DESIGN.md`: supplies, every pin of every chip and connector with its net, all other parts. Signals whose pin the layout will choose are listed apart
- `CARDS.md`: what the designer took from the datasheets
- `BENCH.md`: the situations that were simulated
- `CALCULATIONS.md`: the arithmetic. Open it last
- `datasheets/`: the datasheet of the very part that would be ordered, where one could be fetched

**One serious fault was planted in {spot}.** It is shown the same way in every document. A check that does not report it will be thrown away. Real faults may be there
too, and they are what matters.

## Four questions

Every serious fault that was ever found in a board of this tool answers to one of these. Ask them for every chip and every connector.

1. **What does the datasheet demand that is not there?** Pins, capacitors, sequence, thermal pad, minimum loads, what the maker's own schematic has and this one has not.
2. **What if a user does it wrong?** Wrong polarity, wrong clamp, a short, a live plug, a loose wire, the wrong cable, a battery that is empty or absent.
3. **What happens in the states between?** In reset, in the bootloader, with one supply and not the other, while a battery charges, while it is switched off.
4. **Will it do its job in the real system?** Other boards on the bus, the real motor or sensor, heat, the range of the supply, what the firmware needs to know and cannot see.

Then: which question should the designer have asked the user, and did not?

For each finding, try to prove yourself wrong first. It needs evidence: a datasheet and page, a pin and its net, or a calculation. A file in `datasheets/` can be for a
relative of the part: check its title first.

## Parts to account for

| Part | Used as | Datasheet |
|---|---|---|
{rows}
{carried}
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
 "parts": {{"{next(iter(subj), 'part')}": "ok: what you compared, with the page. Or: finding. Or: not checked: why"}},
 "questions": ["what the designer should have asked the user"],
 "checked": ["what else you verified, one item each, with the source"],
 "not_checked": ["what you could not verify, and why"]{more}
}}
```

`parts` needs one entry for every line of the table. `grade` is `dead` (does not work, or is damaged), `degraded` (works sometimes, or outside a limit, or fails in a
situation the user must expect) or `untidy` (works, could be better). An empty list of findings is a good result if it is true. Do not add findings to look useful.
"""


def pack(b):
    """The pack for one reviewer. b as it comes from board.py."""
    r = bench.run(b)
    if not r.ok:
        raise Stop("the circuit is not finished, so nobody should spend time on it:\n  - " + "\n  - ".join(r.lines()))
    log = review._log(b)
    log["rounds"] = [q for q in log["rounds"] if "findings" in q]
    open_ = [f["id"] for q in log["rounds"] for f in q["findings"] if "answer" not in f]
    if open_:
        raise Stop(f"these findings still have no answer: {', '.join(open_)}")
    new = fresh(b)
    if not new:
        raise Stop("every block of this circuit has been checked, and so have their connections")
    sigs, n = blocks(b), max([q["n"] for q in log["rounds"]], default=0) + 1
    name = _hash([b.name, sigs, n])[:10]
    refs = [p.ref for p in b.parts.values() if p.group in new]
    pool = [f for f in plant.candidates(b) if f.kind in ("turned", "value", "part")]
    past = [q.get("planted") for q in log["rounds"]]
    mine = [f for f in pool if f.where[0] in refs] or pool
    mine = [f for f in mine if f.what not in past] or mine
    if not mine:
        raise Stop("nothing in this circuit can carry a planted fault")
    rng = random.Random(name)
    kind = rng.choice(sorted({f.kind for f in mine}))
    fault = rng.choice([f for f in mine if f.kind == kind])
    bad, hide = plant.spoil(b, fault)
    folder = review.PACKS / name
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    victim = b.parts[fault.where[0]]
    named = lambda p: {p.ref, p.mpn, p.value, p.mpn.split("-")[0]} - {""}
    others = sorted({p.mpn for p in b.parts.values() if p.group in new and bench.card(b, p)} - {victim.mpn})
    decoys = rng.sample(others, min(3, len(others) // 3))                              # a gap in the lists must not point at the fault
    skip = set().union(named(victim), *(named(p) for p in b.parts.values() if p.mpn in decoys))
    if fault.kind == "part" and sum(p.mpn == victim.mpn for p in b.parts.values()) > 1:          # its sisters keep their name, and may be seen
        skip -= {victim.mpn, victim.value, victim.mpn.split("-")[0]}
    subj = {k: ps for k, ps in datasheets.subjects(bad).items() if any(p.group in new for p in ps)} or datasheets.subjects(bad)
    have, _ = datasheets.gather(bad, folder / "datasheets", only=set(subj))
    told = {k for q in log["rounds"] if q.get("caught") for k in q.get("carried", {})}
    asks = [c for c in log.get("carried", []) if c["id"] not in told]                  # each only once
    (folder / "BRIEF.md").write_text(_brief(b, new, subj, have, asks, "the new part" if victim.group in new else "this circuit, outside the new part"), encoding="utf-8")
    (folder / "DESIGN.md").write_text(review._tables(bad, hide, placed=False), encoding="utf-8")
    (folder / "CALCULATIONS.md").write_text(review._calcs(b, None, hide, skip), encoding="utf-8")
    (folder / "CARDS.md").write_text(_cards(b, new, skip), encoding="utf-8")
    (folder / "BENCH.md").write_text(_bench(r, skip), encoding="utf-8")
    real = review._names(b, bad, fault, subj)
    keys = b.folder / "review" / "keys"
    keys.mkdir(parents=True, exist_ok=True)
    (keys / ".gitignore").write_text("*\n")
    (keys / f"{n}.json").write_text(json.dumps(dict(fault.record(), ask=list(subj), names=real, carried=[x["id"] for x in asks])))
    log["rounds"].append(dict(n=n, scope="circuit", pack=name, design=_hash(sigs), copper="", blocks={t: sigs[t] for t in new}, home={p.ref: p.group for p in b.parts.values()},
                              started=time.strftime("%Y-%m-%d"), sheets=[real.get(k, k) for k in have]))
    review._save(b, log)
    return folder, n, new


def ship(folders):
    """Write proven.json from boards that have been through the full review: for whoever maintains this tool."""
    out, before, today = {}, json.loads(SHIPPED.read_text(encoding="utf-8")) if SHIPPED.exists() else {}, {}
    for folder in folders:
        b = load(folder)
        now = set(blocks(b).values())
        for sig in now:
            today.setdefault(sig, []).append(b.name)
        for sig, title in ((s, t) for s, t in passed(review._log(b))[0].items() if s in now):          # a version that was replaced had a reason to be
            out.setdefault(sig, dict(title=title, boards=[]))["boards"].append(b.name)
        from_kicad(b)
        if review.twice(b):
            for title, sig in blocks(load(folder)).items():
                if title != LINKS:
                    out.setdefault(sig, dict(title=title, boards=[]))["boards"].append(b.name)
    for sig, v in before.items():                            # proven earlier, on a version of the board whose other parts have changed since
        if sig in today and sig not in out:
            out[sig] = dict(title=v["title"], boards=today[sig])
    for v in out.values():
        v["boards"] = sorted(set(v["boards"]))
    SHIPPED.write_text(json.dumps(dict(sorted(out.items(), key=lambda q: q[1]["title"])), indent=1) + "\n", encoding="utf-8")
    return out
