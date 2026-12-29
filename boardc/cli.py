"""Command line. Exit codes: 0 good, 1 the design failed, 2 the tool could not run."""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from pcbgate.kicad import GateError

from . import __version__, bench, blind, build, circuit, fab, gates, hand, jlcpart, learn, library, pen, sheets, sketch, stage
from .model import DesignError


def quiet(line):
    if "still overlap" not in line:
        print(line, flush=True)


def git_state(folder):
    r = subprocess.run(["git", "-C", str(folder), "rev-parse", "HEAD"], capture_output=True, text=True)
    d = subprocess.run(["git", "-C", str(folder), "status", "--porcelain", "--", "."], capture_output=True, text=True)
    return ("" if r.returncode else r.stdout.strip()), d.returncode != 0 or bool(d.stdout.strip())


def cmd_build(a):
    b, pro = build.build(a.board, seconds=a.seconds, again=a.replace, log=quiet, easyeda=a.easyeda_models, offline=a.offline, auto=a.auto)
    lock = jlcpart.lock(b.folder) if a.offline else jlcpart.survey(b, log=lambda s: None)
    return finish(b, pro, lock, rules=not a.fast, offline=a.offline, force=a.force_fab)


def finish(b, pro, lock, rules=True, offline=False, force=False):
    """Judge the KiCad files as they are now, then write the report and the order folder from exactly these files."""
    checks, extra = gates.run(b, pro, rules=rules)
    gates.known(b, lock, checks)
    drawn(b, pro, checks, offline)
    good = gates.show(checks)
    if any(not v["block"] and any(p.group == g for p in b.parts.values() if p.assemble != "none") for g, v in b.groups.items()):
        said = blind.lines(blind.look(b.folder))             # what the figures above cannot say
        print("blind: " + "\n".join(l for l in said[:16] if l) + (f"\n  and {len(said) - 16} more: `boardc blind`" if len(said) > 16 else ""))
    from . import report, review
    report.write(b, pro, checks, extra, b.folder / "report.html", lock)
    print(f"report: {b.folder / 'report.html'}")
    if good or force:
        bad, _ = fab.export(b, pro, checks, lock, commit="" if git_state(b.folder)[1] else git_state(b.folder)[0], extra=extra)
        good = good and not bad
        print("review: " + review.status(b)[1])
        if not pen.exists(b) and (why := sketch.too_big(b)):
            print(f"layout: automatic, and this board has {why}. `boardc sketch` writes it down as layout.py, where you can improve it")
    else:
        fab.stamp(b)
        print("no fab/ folder was written: a board that fails its checks is not ordered" + (". The one that is there belongs to an older state of the board, and says so now" if fab.stale(b) else ""))
    return 0 if good else 1


def cmd_draw(a):
    """The drawing in layout.py, looked at in seconds: what does not fit, and where. KiCad is asked by `boardc build`."""
    b = build.load(a.board)
    if not pen.exists(b):
        raise build.Stop(f"no layout.py in {b.folder}. It holds a function draw(p): see boardc/pen.py")
    p = build.by_hand(b, print)
    faults = p.faults()
    for kind, text, x, y in faults[:a.most]:
        print(f"  {kind:7} {text}" + (f" at ({x:.2f}, {y:.2f})" if x is not None else ""))
    if len(faults) > a.most:
        print(f"  and {len(faults) - a.most} more")
    from . import draw
    out = Path(a.picture) if a.picture else b.folder / "layout.png"
    box = tuple(map(float, a.box.split(","))) if a.box else None
    draw.copper(b, out, box=box, scale=a.scale or (30 if box else 16), marks=[(x, y) for _, _, x, y in faults if x is not None])
    if a.weak and len(faults) < 12 and (soft := sketch.weak(p, a.weak)):
        print("weakest spots, worst first. None is a fault:")
        for _, text, x, y in soft:
            print(f"  {text} at ({x:.1f}, {y:.1f})")
    print(f"{len(faults)} faults. Picture: {out}" if faults else f"nothing collides and nothing is open. Picture: {out}. Now `boardc build {a.board}`")
    return 1 if faults else 0


def cmd_sketch(a):
    """A first layout.py out of the automatic placement, for the designer to improve."""
    path = sketch.write(a.board, seconds=a.seconds, log=quiet)
    print(f"{path}: every part has its place, and the router finds the wires. `boardc draw {a.board}` shows it and names its weakest spots. Take over one group after the other")
    return 0


def cmd_quote(a):
    """The same board on another number of layers, complete and judged, for a second price."""
    b = build.load(a.board)
    twin = b.stack.twin
    if not twin:
        raise build.Stop(f"{b.stack.name} has no counterpart with other layers and the same outer ones")
    if not pen.exists(b):
        raise build.Stop("only a layout that is drawn in layout.py can be put on another number of layers: the automatic one is made for its own")
    from .jlc import STACKUPS
    from . import model
    n = len(STACKUPS[twin].layers)
    out = b.folder / "quote" / f"{n}-layers"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for f in ("board.py", "layout.py", "expect.toml", "parts.toml", "cards.toml", "jlc.lock.json"):
        if (b.folder / f).exists():
            shutil.copy(b.folder / f, out / f)
    for d in ("lib", "3d", "review"):
        if (b.folder / d).is_dir():
            shutil.copytree(b.folder / d, out / d)
    model.STACK = twin
    try:
        c, pro = build.build(out, log=quiet, offline=a.offline)
        lock = jlcpart.lock(b.folder) if a.offline else jlcpart.survey(c, log=lambda s: None)
        done = finish(c, pro, lock, rules=False, offline=a.offline)
    finally:
        model.STACK = ""
    print(f"{len(b.layers)} layers: {b.folder / 'fab'}\n{n} layers: {out / 'fab'}\nUpload both, set what each ORDER.md says, and order the cheaper one.")
    return done


def drawn(b, pro, checks, offline):
    """A connector that faces inwards is seen in the picture, if it is in the picture."""
    from pcbgate import kicad

    from . import shapes
    version = re.match(r"[\d.]+", kicad.run("version"))
    _, lost = shapes.gather(pro.file("pcb"), version[0] if version else "master", offline)
    names = {Path(x).stem for x in lost}
    bare = [p.ref for p in b.parts.values() if p.footprint.split(":")[1] in names or p.assemble != "none" and p.footprint not in shapes.DRAWN and "model" not in [n[0] for n in p.fp.raw if isinstance(n, list)]]
    checks.append(gates.Check("Layout", "Every part can be seen in the pictures", "warn" if bare else "pass",
                              f"no 3D body for {', '.join(bare)}. Go online once, use --easyeda-models, or put <footprint name>.step in the board's 3d/ folder" if bare else "a body for every part" + (f", a plain one from the footprint's outline for {', '.join(p.ref for p in b.parts.values() if p.footprint in b.plain)}" if b.plain else "")))


def cmd_check(a):
    """Judge the KiCad files as they are now, for example after routing by hand."""
    b = build.load(a.board)
    _, moved = build.from_kicad(b)
    if moved:
        print(f"{moved} parts were moved in KiCad since the last build")
    from pcbgate import kicad

    from . import planes, rules, sch
    pro = kicad.Project(b.folder / "kicad", b.name)
    if pen.exists(b):
        p = pen.draw(b, quiet)
        build.from_kicad(b)
        if fab.differs(b, p):
            print("the copper in KiCad is not what layout.py draws. This judges KiCad's. The next build would draw layout.py again, so write into it what should stay")
    else:
        masks, _, _ = planes.share(b, planes.choose(b))
        b.routing = dict(classes=rules.compile_rules(b, masks), masks=masks)
    b.net_names, _ = sch.verify(b, kicad.read_netlist(pro))
    return finish(b, pro, jlcpart.lock(b.folder), rules=not a.fast, offline=True)


def cmd_review(a):
    """The packs for the next reviewers, what they found, the designer's answers, and the judge."""
    from pcbgate import kicad

    from . import physics, review, sch
    b = build.load(a.board)
    if (b.folder / "placement.json").exists() and json.loads((b.folder / "placement.json").read_text())["design"] == b.key:
        build.from_kicad(b)
    elif not (a.circuit or a.findings or a.answer or a.answers or a.verdict or a.status):
        raise build.Stop("there is no layout of this design yet. The circuit comes first: `boardc review --circuit`")
    if a.circuit:
        path, n, whole, new = circuit.pack(build.load(a.board), again=a.again)
        print(f"To be checked: {'the whole circuit' if whole else ', '.join(new) + ', and what is connected to it'}\n\nStart one new agent, without this conversation, with only this:\n\n  Check the circuit in {path}. Start with BRIEF.md and do what it says. Do not open files outside this folder, except datasheets. Pictures and notes that you make go into this folder too, nowhere else.\n\n"
              f"then: boardc review {a.board} --findings {path / 'findings.json'}")
        return 0
    if a.answer:
        f = review.answer(b, *a.answer, user=a.user_said or "", rule=a.rule or "")
        print(f"{f['id']} {f['answer']}: {f['why']}")
        told = review.carry(b, f)
        if told:
            print(f"  the same part or circuit is on {', '.join(told)}. The next reviewers there are asked whether the fault applies")
    elif a.findings:
        r = review.take(b, a.findings)
        print(f"review {r['n']}: planted fault ({r['planted']}) " + (f"found, as \"{r['caught_by']}\"" if r["caught"] else "MISSED: this review proves nothing, use another reviewer"))
        for f in r["findings"]:
            print(f"  {f['id']}  {f['grade']:8} {', '.join(f['where'])}: {f['what']}\n        {f['evidence']}")
        for q in r.get("questions", []):
            print(f"  ask the user: {q}")
    elif a.verdict:
        for f in review.rule(b, a.verdict):
            print(f"{f['id']}: the claim is {f['judge']['verdict']}. {f['judge']['evidence']}" + ("\n  It needs a real answer now" if f["judge"]["verdict"] == "right" else ""))
    elif a.answers:
        for c in review.hear(b, a.answers):
            print(f"{c['id']}: {'APPLIES, and is now a finding of this board' if c['answer']['applies'] else 'does not apply'}. {c['answer']['evidence']}")
    elif not a.status:
        good, line = review.status(b)
        if good and not a.again:
            print(line)
            return 0
        pro = kicad.Project(b.folder / "kicad", b.name)
        b.net_names, _ = sch.verify(b, kicad.read_netlist(pro))
        supply = physics.supplies(b, physics.Copper(pro.file("pcb"), origin=(50, 50)), b.net_names)
        ask = "{} the circuit board in {}. Start with BRIEF.md and do what it says. Do not open files outside this folder, except datasheets. Pictures and notes that you make go into this folder too, nowhere else."
        if a.judge:
            path = review.pack_disputes(b, pro, supply)
            print("Start one new agent, without this conversation, with only this:\n\n  " + ask.format("Rule on a dispute about", path) + f"\n\nthen: boardc review {a.board} --verdict {path / 'verdict.json'}")
            return 0
        if a.ask:
            path = review.pack_questions(b, pro, supply)
            print("Start one new agent, without this conversation, with only this:\n\n  " + ask.format("Answer the questions about", path) + f"\n\nthen: boardc review {a.board} --answers {path / 'answers.json'}")
            return 0
        packs = review.pack(b, pro, supply, 1 if a.copper or a.again and good and review.twice(b) else None)             # a board with a checked circuit only gets both full reviews
        print(f"{len(packs)} review{'s' if len(packs) > 1 else ''}. Start a new agent for each, at the same time, without this conversation, with only its own line:\n")
        for path, n in packs:
            print("  " + ask.format("Review", path))
        print("\nthen, for each:\n\n" + "\n".join(f"  boardc review {a.board} --findings {path / 'findings.json'}" for path, _ in packs))
        fab.stamp(b)
        return 0
    fab.stamp(b)
    good, line = review.status(b)
    print(line)
    return 0 if good else 1


def cmd_calc(a):
    """The arithmetic only: seconds, no placement."""
    b = build.load(a.board)
    group = None
    for c in b.calcs:
        if c.group != group:
            group = c.group
            print(f"\n{group}")
        lim = "" if c.verdict == "info" else f"[{'' if c.lo is None else format(c.lo, '.4g')} .. {'' if c.hi is None else format(c.hi, '.4g')}]"
        print(f"  {c.verdict.upper():4} {c.title}: {c.value:.4g} {c.unit} {lim}  {c.formula}" + (f"  ({c.why})" if c.why and c.verdict != "pass" else ""))
    bad = b.problems()
    print("\n" + ("Problems:\n  - " + "\n  - ".join(bad) if bad else f"{len(b.parts)} parts, {len(b.nets)} nets, no contradictions"))
    return 1 if bad else 0


def cmd_bench(a):
    """Everything that can be known before the layout: the arithmetic, the request, and the circuit plugged in and mistreated in a simulator. Seconds."""
    b = build.load(a.board)
    r = bench.run(b)
    for area, name, ok, how, _ in r.checks():
        if a.all or not ok or area == "Bench":
            print(f"  {'PASS' if ok else 'FAIL'} {name}: {how}")
    paper = b.problems() + build.on_paper(b, offline=True)      # "all met" must not be said while the arithmetic or the request says no
    if (same := learn.untested(b)) and r.ok and not paper:
        print(f"\ntaken from the library, compared with nothing: {', '.join(same)}. `boardc find` shows what else there is, b.chose() writes down why")
    print(f"\n{len(r.cases)} situations, {len(r.asks)} demands. " + ("All met." if r.ok and not paper else "Not finished:\n  - " + "\n  - ".join(paper + ([] if r.ok else r.lines()))))
    return 0 if r.ok and not paper else 1


def cmd_blind(a):
    """Makes mistakes in this circuit, one at a time, and lists those that every check lets through."""
    b = build.load(a.board)
    if not bench.run(b).ok:
        raise build.Stop("the circuit is not finished yet: `boardc bench` first. What is wrong already would hide what goes unnoticed")
    every = blind.look(b.folder, a.all)
    print("\n".join(blind.lines(every)))
    if not a.all:                                            # so that `boardc next` and the reviewer know that somebody looked, and at which design
        (b.folder / "blind.json").write_text(json.dumps(dict(design=b.key, made=len(every), noticed=sum(bool(m.by) for m in every), unnoticed=[m.text for m in every if not m.by and not m.block]), indent=1) + "\n")
    return 0


def cmd_next(a):
    """Where this board stands, what is missing, and the next command."""
    print("\n".join(stage.lines(a.board)))
    return 0


def cmd_find(a):
    """What JLCPCB can solder today, before anybody looks into the library of this tool."""
    total, rows, kinds = learn.find(" ".join(a.words), a.most)
    if rows:
        print(f"{total} parts, those with the most in stock:\n")
        for name, code, stock, cost, kind, pack, sign, what in rows:
            print(f"  {name:22} {code:10} {stock:>8} in stock  {cost if cost is not None else '?':>7} USD at 10  {kind:5} {pack:18.18} {what[:150]}" + (f"  [{sign}]" if sign else ""))
        print("\ncard: this tool has its limits. listed: it has the order code. symbol: KiCad has drawn it, so `boardc learn NAME BOARD` drafts the rest in a minute")
    else:
        print(f"nothing in stock under these words ({total} parts). The catalogue wants every word, or the name of a shelf")
    if len(kinds) > 1 or not rows:
        print("shelves: " + "; ".join(kinds))
    return 0 if rows else 1


def cmd_learn(a):
    """A first card for a part that nobody has described yet."""
    if a.board and not (Path(a.board) / "board.py").exists():
        raise build.Stop(f"no board.py in {a.board}")
    if a.board and (Path(a.board) / "lib").is_dir():
        from .model import add_library
        add_library(Path(a.board) / "lib")
    print("\n".join(learn.learn(learn.check(a.part), a.board)))
    return 0


def cmd_stock(a):
    """Order codes for resistor and capacitor values that the library does not have."""
    said = learn.stock(build.load(a.board))
    print("\n".join(said) or "every resistor and capacitor has its order code")
    return 1 if any("nothing suitable" in x for x in said) else 0


def cmd_new(a):
    folder = Path(a.board)
    if (folder / "board.py").exists():
        raise build.Stop(f"{folder / 'board.py'} exists already")
    folder.mkdir(parents=True, exist_ok=True)
    for f in (Path(__file__).parent / "template").iterdir():
        shutil.copy(f, folder / f.name)
    print(f"{folder}: edit board.py and expect.toml, then `boardc calc {folder}`")
    return 0


def cmd_pins(a):
    """C header for the firmware, so that code and copper cannot disagree."""
    b = build.load(a.board)
    build.from_kicad(b)
    print(f"/* Generated by boardc from {b.name}, rev {b.rev}. Do not edit. */\n#pragma once\n")
    for c in b.choices:
        p = b.parts[c.ref]
        if len(p.sym.pins) < 28:
            continue
        name = {q.number: q.name for q in p.sym.pins}
        pads, _, labels = c.options[c.picked]
        for net, q, f in zip(c.nets, pads, labels):
            w = "".join(ch if ch.isalnum() else "_" for ch in net).upper()
            print(f'#define PIN_{w:24} {name[q]:8} /* {f} */')
    return 0


def cmd_parts(a):
    """Compare order codes with JLCPCB's own records."""
    b = build.load(a.board)
    lock = jlcpart.survey(b, shared=a.shared)
    n = {jlcpart.key(p) for p in b.parts.values() if p.lcsc and p.assemble != "none"}
    left = n - set(lock)
    print(f"{len(n) - len(left)} of {len(n)} order codes measured" + (f"; missing: {', '.join(sorted(left))}" if left else ""))
    return 1 if left or any(not lock[k]["ok"] for k in n & set(lock)) else 0


def cmd_cards(a):
    """Compare the cards with the datasheets: seconds, and no opinion."""
    rows = sheets.board(build.load(a.board))
    for name, verdict, what in rows:
        if verdict != "ok" or a.all:
            print(f"  {'LOOK' if verdict == 'look' else verdict:5} {name}: {what}")
    n = [v for _, v, _ in rows]
    print(f"{n.count('ok')} of {len(n)} cards stand on the pages they name" + (f", {n.count('look')} to look at" if "look" in n else "") + (f", {n.count('none')} that a machine cannot compare" if "none" in n else ""))
    return 1 if "look" in n else 0


def cmd_adopt(a):
    """Take what was changed by hand in KiCad, so that the next build keeps it."""
    b = build.load(a.board)
    if pen.exists(b) or a.copper:
        hand.adopt(a.board)
        print(f"Run `boardc draw {a.board}` to see what it means, then `boardc build {a.board}`.")
        return 0
    data, n = build.from_kicad(b)
    build.save_placement(b, {k: v for k, v in data.items() if k != "design"})
    print(f"{n} parts moved. Run `boardc build {a.board}` to route again. If you drew copper as well, use `boardc adopt {a.board} --copper` instead: it writes the whole board into layout.py.")
    return 0


def cmd_doctor(a):
    from pcbgate import kicad
    ok = True
    for name, f in (("Python", lambda: sys.version.split()[0]), ("KiCad", lambda: kicad.run("version")), ("KiCad libraries", lambda: library.share()),
                    ("EasyEDA (JLCPCB part records)", lambda: bool(jlcpart.fetch("C14663")) and "reachable")):
        try:
            print(f"ok    {name}: {f()}")
        except Exception as e:
            ok = ok and "EasyEDA" in name
            print(f"{'warn' if 'EasyEDA' in name else 'FAIL'}  {name}: {e}")
    return 0 if ok else 2


def main(argv=None):
    ap = argparse.ArgumentParser(prog="boardc", description="A board compiler: board.py in, checked KiCad project and JLCPCB order folder out.")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(required=True, metavar="command")

    def add(name, fn, text, *opts):
        p = sub.add_parser(name, help=text)
        if name not in ("doctor", "find", "learn"):
            p.add_argument("board", help="folder with board.py")
        for names, kw in opts:
            p.add_argument(*names, **kw)
        p.set_defaults(fn=fn)
    flag = dict(action="store_true")
    add("new", cmd_new, "start a board from the template")
    add("bench", cmd_bench, "try the circuit in a simulator before it is placed: every supply, every wrong wire", (["--all"], dict(action="store_true", help="show the demands that are met, too")))
    add("blind", cmd_blind, "what would nobody notice? Makes mistakes in this circuit, one at a time, and lists those that every check lets through",
        (["--all"], dict(action="store_true", help="in the blocks of the library, too. Takes a minute or two on a large board")))
    add("cards", cmd_cards, "compare the figures of the cards with the datasheets, and find typical values taken for limits", (["--all"], dict(action="store_true", help="show the good ones, too")))
    add("calc", cmd_calc, "run the calculations only, in seconds")
    add("build", cmd_build, "calculate, place, route, check, solve the copper, write report and fab/",
        (["--seconds"], dict(type=float, default=60, help="time for the placement search, roughly")), (["--replace"], dict(**flag, help="search a new placement even if the design is unchanged")),
        (["--fast"], dict(**flag, help="skip proving the custom rules")), (["--offline"], dict(**flag, help="do not ask EasyEDA for part records, or KiCad's server for 3D models")),
        (["--easyeda-models"], dict(**flag, help="detailed 3D models from JLCPCB through easyeda2kicad, where KiCad has none. For your own use: EasyEDA owns them")),
        (["--auto"], dict(**flag, help="let the tool place and route, although there is a layout.py")),
        (["--force-fab"], dict(**flag, help="write fab/ although checks failed, marked as such")))
    add("draw", cmd_draw, "look at the drawing in layout.py, in seconds: what does not fit, and where",
        (["--box"], dict(metavar="X0,Y0,X1,Y1", help="picture of this part of the board only")), (["--scale"], dict(type=float, help="pixels for a millimetre")),
        (["--picture"], dict(metavar="FILE", help="where to put the picture, layout.png beside board.py if not given")), (["--most"], dict(type=int, default=60, help="how many faults to print")),
        (["--weak"], dict(type=int, default=8, help="how many weak spots to print. 0: none")))
    add("sketch", cmd_sketch, "a first layout.py out of the automatic placement: every part with its place, the wires left to the router. For a board that deserves better than automatic",
        (["--seconds"], dict(type=float, default=40, help="time for the placement search, if there is none yet")))
    add("quote", cmd_quote, "the same board on the other number of layers (four or six), complete and judged, for a second price", (["--offline"], flag))
    add("check", cmd_check, "judge the KiCad files as they are, for example after hand routing, and write fab/ from them when they pass", (["--fast"], flag))
    add("review", cmd_review, "independent review: packs for two new reviewers, their findings, your answers",
        (["--findings"], dict(metavar="FILE", help="read a reviewer's findings.json")), (["--answer"], dict(nargs=3, metavar=("ID", "fixed|wrong|accepted", "WHY"), help="answer one finding")),
        (["--rule"], dict(metavar="WORDS", help="with fixed: words from the demand or situation with which the bench finds this fault now. Boards that meet it need no agent")),
        (["--user-said"], dict(metavar="WORDS", help="with accepted: the user's own words. Only the user may accept a serious fault")), (["--judge"], dict(**flag, help="pack what the designer calls wrong for a neutral agent")),
        (["--ask"], dict(**flag, help="pack only the questions that faults of other boards raise, for one new agent")), (["--answers"], dict(metavar="FILE", help="read its answers.json")),
        (["--verdict"], dict(metavar="FILE", help="read the judge's verdict.json")),
        (["--circuit"], dict(**flag, help="before the layout: pack the whole circuit for one independent reviewer, or, once somebody has seen all of it, what has changed")), (["--copper"], dict(**flag, help="one new reviewer for the finished board, for a layout that was drawn by hand")), (["--status"], dict(**flag, help="may this board be ordered?")), (["--again"], dict(**flag, help="one more review although the board is through")))
    add("parts", cmd_parts, "compare every order code with JLCPCB's record", (["--shared"], dict(**flag, help=argparse.SUPPRESS)))
    add("pins", cmd_pins, "C header of the pin plan")
    add("adopt", cmd_adopt, "keep what you changed in KiCad: moved parts, and with a layout.py or --copper also wires, vias and areas",
        (["--copper"], dict(**flag, help="write the board as it is in KiCad into a new layout.py, every wire where it is")))
    add("find", cmd_find, "what JLCPCB has in stock: \"Brushed DC Motor Drivers\", TMC2209, \"3.3V CAN\"", (["words"], dict(nargs="+", help="a kind of part, a name, or the beginning of one")),
        (["--most"], dict(type=int, default=15, help="how many to show")))
    add("learn", cmd_learn, "describe a new part: symbol, footprint, order code, and a draft of its card from the datasheet",
        (["part"], dict(help="order name or JLCPCB code: DRV8871DDAR or C126376")), (["board"], dict(nargs="?", default="", help="folder with board.py. Without it the draft is only shown")))
    add("next", cmd_next, "where the board stands, what is missing, and the next command. Right after a break, too")
    add("stock", cmd_stock, "find order codes for resistor and capacitor values that the library does not have")
    add("doctor", cmd_doctor, "is everything installed?")
    a = ap.parse_args(argv)
    try:
        return a.fn(a)
    except (build.Stop, DesignError) as e:
        print(f"stopped: {e}", file=sys.stderr)
        return 1
    except (GateError, library.LibraryError) as e:
        print(f"could not run: {e}", file=sys.stderr)
        return 2
