"""The independent check of the circuit, before anything is placed.

Of the 23 serious faults that reviewers found in finished boards, none was in the copper. So the circuit is what a second pair of eyes looks at, while a change still
costs a minute. Every board gets one look at its whole circuit, also at blocks that somebody has passed on another board: three faults were found in blocks after they
had passed. What was seen before, under which load, and what was found there, is information for the reviewer and not a reason to skip a block. After that a change
brings back only what has changed on this board, and what it is connected to."""
import collections
import hashlib
import json
import random
import shutil
import time
from pathlib import Path

from . import bench, blind, datasheets, learn, plant, review
from .build import Stop, from_kicad, load
from .model import DesignError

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


def loads(b):
    """{title: what the block has to stand on this board}. The fingerprint does not know it: a block that was fine at 0.5 A is another question at 2 A."""
    out = {}
    for title in b.groups:
        parts = [p for p in b.parts.values() if p.group == title and p.assemble != "none"]
        rails = {n: b.nets[n] for n in sorted({net for p in parts for net in p.pins.values()}) if b.nets[n].kind == "power"}
        # what it takes from a supply, and all that the supply carries if the supply comes from here
        amps = {k: float(n.amps or 0) if n.source and any(p.ref == n.source[0] for p in parts) else float(sum(p.draws.get(k, 0) for p in parts)) for k, n in rails.items()}
        out[title] = dict(nets={k: [*map(float, n.work or n.v), round(amps[k], 4)] for k, n in rails.items()}, air=list(map(float, b.ambient)), rise=float(b.board_rise))
    return out


def harder(now, then):
    """Does a block have to stand more than when it was checked? Returns why, or ''."""
    if now["air"][1] > then["air"][1] + 1 or now["air"][0] < then["air"][0] - 1 or now["rise"] > then["rise"] + 3:
        return "warmer or colder than when it was checked"
    for net, (lo, hi, amps) in now["nets"].items():
        if net in then["nets"]:
            a, z, i = then["nets"][net]
            if amps > 1.1 * i + 0.01:
                return f"{amps:g} A on {net}, {i:g} A when it was checked"
            if hi > z + 0.05 or lo < a - 0.05:
                return f"{lo:g} to {hi:g} V on {net}, {a:g} to {z:g} V when it was checked"
    return ""


def told(load):
    """The conditions in a few words."""
    amps = max([n[2] for n in load["nets"].values()], default=0)
    volts = [n[:2] for n in load["nets"].values()]
    return ", ".join(([f"up to {amps:g} A"] if amps else []) + ([f"{min(v[0] for v in volts):g} to {max(v[1] for v in volts):g} V"] if volts else []) + [f"air {load['air'][0]:g} to {load['air'][1]:g} C"])


def _counts(r):
    """A review by somebody who found the planted fault, and whose findings have all been answered."""
    return bool(r.get("caught")) and "findings" in r and all("answer" in f for f in r["findings"])


def _whole(r):
    """Did this review cover the whole circuit? Every review of a finished board does."""
    return _counts(r) and (r.get("scope") != "circuit" or bool(r.get("whole")))


def passed(log):
    """({fingerprint: title} of the blocks that an attentive reviewer found nothing serious in, {fingerprint} of those with a real fault).

    The last look counts: a fault may be cured in the block beside, and a later reviewer who finds nothing passes this one as it is."""
    good, bad = {}, set()
    for r in log.get("rounds", []):
        if "blocks" not in r or "findings" not in r:
            continue
        at = lambda f: {r["home"].get(str(w).partition(".")[0]) for w in f["where"]} - {None}
        real = [f for f in r["findings"] if review._serious(f) and f.get("answer") != "wrong"]
        hit = {t for f in real for t in at(f) or {LINKS}}
        for t, sig in r["blocks"].items():
            if t in hit:
                bad.add(sig)
                good.pop(sig, None)
            elif _counts(r):
                good[sig] = t
                bad.discard(sig)
    return good, bad


def _shipped():
    return json.loads(SHIPPED.read_text(encoding="utf-8")) if SHIPPED.exists() else {"blocks": {}, "found": {}}


def _siblings(b):
    """[(board, log)] of the boards beside this one, itself included."""
    out = []
    for path in sorted(b.folder.parent.glob("*/review/log.json")):
        try:
            out.append((load(path.parent.parent), json.loads(path.read_text(encoding="utf-8"))))
        except (Stop, DesignError, OSError, SyntaxError, ValueError):
            continue
    return out


def seen(b, beside=None):
    """{fingerprint: [(board, conditions)]}: where independent reviewers have passed this very block before. A real fault takes it off the list."""
    out, wrong = {k: [(n, v.get("loads", {}).get(n, "")) for n in v["boards"]] for k, v in _shipped()["blocks"].items()}, set()
    for o, log in _siblings(b) if beside is None else beside:
        good, bad = passed(log)
        wrong |= bad
        now = {sig: told(l) for (t, sig), l in ((q, loads(o).get(q[0])) for q in blocks(o).items()) if l}
        for sig in good:
            if all(n != o.name for n, _ in out.setdefault(sig, [])):
                out[sig].append((o.name, now.get(sig, "")))
    return {k: v for k, v in out.items() if k not in wrong}


def found(b, beside=None):
    """{kind of block: [(board, what was wrong)]}: the serious faults that were ever found in blocks of that kind."""
    beside = _siblings(b) if beside is None else beside
    here = {o.name for o, _ in beside}                       # their own logs say it better
    out = {k: [tuple(q) for q in v if q[0] not in here] for k, v in _shipped()["found"].items()}
    for o, log in beside:
        for r in log.get("rounds", []):
            for f in r.get("findings", []):
                if review._serious(f) and f.get("answer") == "fixed":
                    refs = [str(w).partition(".")[0] for w in f["where"]]
                    homes = {r.get("home", {}).get(x) or (o.parts[x].group if x in o.parts else None) for x in refs}
                    for kind in {o.groups[t].get("block") for t in homes if t in o.groups} - {"", None}:
                        row = (o.name, f["what"] if "source" not in f else f"{review.short(f['evidence'])} (the same kind of fault was first found on {f['source'].partition('/')[0]})")
                        if row not in out.setdefault(kind, []):
                            out[kind].append(row)
    return out


def due(b):
    """(whole, {block: why}): what an independent reviewer still has to look at on this board."""
    log, sigs, now = review._log(b), blocks(b), loads(b)
    mine = {sig for sig, v in _shipped()["blocks"].items() if b.name in v["boards"]}
    good, bad = passed(log)
    mine = (mine | set(good)) - bad
    if not any(_whole(r) for r in log.get("rounds", [])):
        return True, {t: "" for t in sigs}
    then = {}
    for r in log["rounds"]:
        if _counts(r):
            then.update({t: l for t, l in r.get("loads", {}).items()})
    out = {t: "new or changed" for t, sig in sigs.items() if sig not in mine}
    for t, l in now.items():
        if t in sigs and t not in out and t in then and (why := harder(l, then[t])):
            out[t] = why
    if len(out) > len(sigs) / 2:                             # so much is new that it is another board
        return True, {t: "" for t in sigs}
    return False, out


def neighbours(b, titles):
    """Blocks that share a signal with these, feed them or live from them."""
    groups, out = {}, set()
    for p in b.parts.values():
        if p.assemble != "none":
            for net in p.pins.values():
                groups.setdefault(net, set()).add(p.group)
    for c in b.choices:
        for net in c.nets:
            groups.setdefault(net, set()).add(b.parts[c.ref].group)
    for net, on in groups.items():
        n = b.nets[net]
        if n.kind == "ground" or not on & set(titles):
            continue
        source = b.parts[n.source[0]].group if n.source and n.source[0] in b.parts else None
        out |= on if n.kind != "power" or source in titles else {source} - {None}
    return [t for t in b.groups if t in out and t not in titles]


def state(b):
    """(checked, one line) for a board as board.py describes it."""
    if not (b.folder / "board.py").exists():
        return False, "Not reviewed yet. Run `boardc review --circuit`"
    b = load(b.folder)
    log = review._log(b)
    whole, new = due(b)
    if whole:
        return False, "Nobody independent has looked at the whole circuit of this board yet. Run `boardc review --circuit`"
    if new:
        return False, "Nobody independent has checked " + ", ".join(t + (f" ({why})" if why != "new or changed" else "") for t, why in new.items()) + ". Run `boardc review --circuit`"
    if ask := review.unheard(log):
        return False, f"A fault found on another board may apply here ({', '.join(c['id'] for c in ask)}). `boardc review --ask` settles that with one short question"
    looks = [i for i, r in enumerate(log["rounds"]) if _whole(r)]
    later = sum(_counts(r) for r in log["rounds"][looks[-1] + 1:])
    return True, f"The whole circuit, {len(blocks(b)) - 1} blocks and their connections, was checked by an independent reviewer who found a planted fault" + (
        f" ({len(looks)} times over the versions of this board)" if len(looks) > 1 else "") + (f", and what has changed since by {later} more" if later else "")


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


def _bench(r, skip, own=()):
    """What happened on the bench, without the rows that would betray the planted fault."""
    t = ["# What the simulator did with the circuit", "", "Every situation was solved as a circuit. For each kind, the value that came closest to a limit. Not every part is listed.",
         "Your question is not whether these numbers are right. It is **which situation is missing**.", "", "| Situations | Result |", "|---|---|"]
    t += [f"| {name} | {how} |" for area, name, _, how, _ in r.checks() if area == "Bench" and not any(s in how for s in skip)]
    t += ["", "All situations: " + "; ".join(dict.fromkeys(c.name for c in r.cases)) + "."]
    t += ["", "## How the demands of the datasheets are met", "", "| Part | Demand | Met by |", "|---|---|---|"]
    t += [f"| {d.ref} {d.part} | {d.text} | {d.how} |" for d in r.asks if d.ref not in skip and not any(s in d.how or s == d.part for s in skip)]
    if own:
        t += ["", "## What no check would notice", "", "These mistakes were made on purpose in the circuits that the designer drew without a block of the library, and nothing objected. So nobody but you stands behind these parts. "
              "Begin here. Not every part is listed.", "", *[f"- {x}" for x in own if not any(s in x for s in skip)]]
    return "\n".join(t) + "\n"


def _past(b, skip):
    """{block: what the reviewer should know about its past}. Words that would betray the planted fault are left out."""
    beside = _siblings(b)
    known, faults, now = seen(b, beside), found(b, beside), loads(b)
    out = {}
    for title, sig in blocks(b).items():
        if title == LINKS:
            continue
        on = [f"{n} ({c})" if c else n for n, c in known.get(sig, [])]
        bad = [f"{n}: {what}" for n, what in faults.get(b.groups[title].get("block"), []) if not any(s in what for s in skip)]
        out[title] = (f"passed on {'; '.join(on[:4])}" if on else "**nobody has checked it**", told(now[title]), bad)
    return out


def _brief(b, whole, new, near, subj, have, asks, past, skip=()):
    row = lambda t: f"| {t} | {past[t][0]} | {past[t][1]} |"
    head = ["| Block | Before | Has to stand here |", "|---|---|---|"]
    if whole:
        task = ["## The whole circuit is yours", "", "Every block, also those that somebody has passed on another board. Three serious faults were found in blocks after they had passed, by people who asked a question that nobody",
                "had asked. So begin with the blocks that were passed before: they are where attention is lowest. Compare what they had to stand there with what they have to stand here.", "", *head, *[row(t) for t in past]]
        spot = "this circuit, in a new block or in one that was passed before"
    else:
        task = ["## What has changed, and is yours to check completely", "", *head, *[row(t) if t in past else f"| {t} | changed | |" for t in new], *[f"\n{t}: {why}." for t, why in new.items() if why not in ("", "new or changed")], "",
                "## What is connected to it", "", ("These blocks were checked on this board and have not changed. Look at each as far as the change reaches it: what it feeds, what it lives from, what happens when one of the two fails: "
                                                    + ", ".join(near) + ".") if near else "Nothing."]
        spot = "what has changed or in what is connected to it"
    faults = [f"- {q}" for t in (past if whole else [*[t for t in new if t in past], *near]) for q in past[t][2]]
    if faults:
        task += ["", "## Faults that were found in blocks of these kinds before", "", "All of them were corrected. They show how such blocks fail, and none of them needs to be reported again unless it is still there.", "", *dict.fromkeys(faults)]
    chosen = [f"- {job}: {part}, not " + ", ".join(f"{k} ({w})" for k, w in over.items()) for job, part, over in b.compared if not any(x in f"{part} {over}" for x in skip)]
    alone = [x for x in learn.untested(b) if not any(x in s or s in x for s in skip)]
    if chosen or alone:
        task += ["", "## Is it the right part?", "", *chosen, *([f"- Taken from the library of the tool, and compared with nothing: {', '.join(alone)}. If one of them does this job badly, that is a finding"] if alone else [])]
    task = "\n".join(task)
    rows = "\n".join(f"| {k} | {', '.join(p.ref for p in ps)} | {'`datasheets/' + have[k] + '`' if k in have else 'none could be fetched'} |" for k, ps in subj.items())
    carried = ("\n## Faults found on other boards\n\nSay for each in `carried` whether it applies here, and why.\n\n" + "\n".join(f"- `{c['id']}`: {c['what']}" for c in asks) + "\n") if asks else ""
    more = ',\n "carried": {"board/1.2": "does not apply: reason with evidence, or: applies, see finding"}' if asks else ""
    return f"""# Check of a circuit: {b.title}, revision {b.rev}

You did not design this. Nothing is placed yet, so everything can still be changed at no cost. Find what would make the finished board fail: dead, damaged by normal
use, unreliable, or impossible to build, program or debug.

Work only from this folder and from datasheets. Do not look at the project this folder came from.

## What was asked for

{review._request(b)}

{task}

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


def pack(b, again=False):
    """The pack for one reviewer. b as it comes from board.py. again: the whole circuit, although it has been looked at."""
    r = bench.run(b)
    if not r.ok:
        raise Stop("the circuit is not finished, so nobody should spend time on it:\n  - " + "\n  - ".join(r.lines()))
    log = review._log(b)
    log["rounds"] = [q for q in log["rounds"] if "findings" in q]
    open_ = [f["id"] for q in log["rounds"] for f in q["findings"] if "answer" not in f]
    if open_:
        raise Stop(f"these findings still have no answer: {', '.join(open_)}")
    whole, new = due(b)
    if again and not whole:
        whole, new = True, {t: "" for t in blocks(b)}
    if not new:
        raise Stop("the whole circuit of this board has been checked, and nothing has changed since. --again asks for one more look at all of it")
    near = [] if whole else neighbours(b, new)
    sigs, n = blocks(b), max([q["n"] for q in log["rounds"]], default=0) + 1
    name = _hash([b.name, sigs, n])[:10]
    rng = random.Random(name)
    known = seen(b)                                          # a reviewer who skims what was passed before must not get through
    sides = [s for s in ([t for t in new if sigs[t] in known], [t for t in new if sigs[t] not in known]) if any(p.group in s for p in b.parts.values())] if whole else [[*new, *near]]
    area = rng.choice(sides)
    refs = [p.ref for p in b.parts.values() if p.group in area]
    pool = [f for f in plant.candidates(b) if f.kind in ("turned", "value", "part", "missing")]
    past = [q.get("planted") for q in log["rounds"]]
    mine = [f for f in pool if f.where[0] in refs] or pool
    mine = [f for f in mine if f.what not in past] or mine
    if not mine:
        raise Stop("nothing in this circuit can carry a planted fault")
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
    (folder / "BRIEF.md").write_text(_brief(b, whole, new, near, subj, have, asks, _past(b, skip), skip), encoding="utf-8")
    (folder / "DESIGN.md").write_text(review._tables(bad, hide, placed=False), encoding="utf-8")
    (folder / "CALCULATIONS.md").write_text(review._calcs(b, None, hide, skip), encoding="utf-8")
    (folder / "CARDS.md").write_text(_cards(b, new, skip), encoding="utf-8")
    (folder / "BENCH.md").write_text(_bench(r, skip, blind._together([m for m in blind.look(b.folder) if not m.by])), encoding="utf-8")
    real = review._names(b, bad, fault, subj)
    keys = b.folder / "review" / "keys"
    keys.mkdir(parents=True, exist_ok=True)
    (keys / ".gitignore").write_text("*\n")
    (keys / f"{n}.json").write_text(json.dumps(dict(fault.record(), ask=list(subj), names=real, carried=[x["id"] for x in asks])))
    log["rounds"].append(dict(n=n, scope="circuit", whole=whole, pack=name, design=_hash(sigs), copper="", blocks={t: sigs[t] for t in new}, loads={t: l for t, l in loads(b).items() if t in new}, home={p.ref: p.group for p in b.parts.values()},
                              started=time.strftime("%Y-%m-%d"), sheets=[real.get(k, k) for k in have]))
    review._save(b, log)
    return folder, n, whole, new


def ship(folders):
    """Write proven.json, which tells the reviewers of other people's boards what is known about a block: for whoever maintains this tool."""
    out, before, today, stands, faults = {}, _shipped()["blocks"], {}, {}, {}
    names = {load(folder).name for folder in folders}
    for folder in folders:
        b = load(folder)
        now = set(blocks(b).values())
        for t, sig in blocks(b).items():
            today.setdefault(sig, []).append(b.name)
            stands.setdefault(sig, {})[b.name] = told(loads(b)[t]) if t != LINKS else ""
        for kind, rows in found(b, [(b, review._log(b))]).items():
            faults.setdefault(kind, []).extend(q for q in map(list, rows) if q not in faults.get(kind, []) and (q[0] == b.name or q[0] not in names))          # what was shipped before is replaced by the logs
        for sig, title in ((s, t) for s, t in passed(review._log(b))[0].items() if s in now):          # a version that was replaced had a reason to be
            out.setdefault(sig, dict(title=title, boards=[]))["boards"].append(b.name)
        from_kicad(b)
        if review.twice(b):
            for title, sig in blocks(load(folder)).items():
                if title != LINKS:
                    out.setdefault(sig, dict(title=title, boards=[]))["boards"].append(b.name)
    for sig, v in before.items():                            # proven earlier, on a version of the board whose other parts have changed since
        if sig in today:                                     # boards that merely use the block today do not count as a place where it was checked
            out.setdefault(sig, dict(title=v["title"], boards=[]))["boards"] += [n for n in v["boards"] if n in today[sig]]
    for v in out.values():
        v["boards"] = sorted(set(v["boards"]))
    out = {k: v for k, v in out.items() if v["boards"]}
    for sig, v in out.items():
        v["loads"] = {n: stands[sig][n] for n in v["boards"] if n in stands.get(sig, {})}
    SHIPPED.write_text(json.dumps(dict(blocks=dict(sorted(out.items(), key=lambda q: q[1]["title"])), found=dict(sorted(faults.items()))), indent=1) + "\n", encoding="utf-8")
    return out
