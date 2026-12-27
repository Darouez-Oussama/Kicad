"""Command line. Exit codes: 0 good, 1 the design failed, 2 the tool could not run."""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from pcbgate.kicad import GateError

from . import __version__, bench, build, circuit, fab, gates, jlcpart, library
from .model import DesignError


def quiet(line):
    if "still overlap" not in line:
        print(line, flush=True)


def git_state(folder):
    r = subprocess.run(["git", "-C", str(folder), "rev-parse", "HEAD"], capture_output=True, text=True)
    d = subprocess.run(["git", "-C", str(folder), "status", "--porcelain", "--", "."], capture_output=True, text=True)
    return ("" if r.returncode else r.stdout.strip()), d.returncode != 0 or bool(d.stdout.strip())


def cmd_build(a):
    b, pro = build.build(a.board, seconds=a.seconds, again=a.replace, log=quiet, easyeda=a.easyeda_models)
    if not a.offline:
        lock = jlcpart.survey(b, log=lambda s: None)
    else:
        lock = jlcpart.lock(b.folder)
    checks, extra = gates.run(b, pro, rules=not a.fast)
    known(b, lock, checks)
    drawn(b, pro, checks, a.offline)
    good = gates.show(checks)
    from . import report
    report.write(b, pro, checks, extra, b.folder / "report.html", lock)
    print(f"report: {b.folder / 'report.html'}")
    if good or a.force_fab:
        bad, _ = fab.export(b, pro, checks, lock, commit="" if git_state(b.folder)[1] else git_state(b.folder)[0], extra=extra)
        good = good and not bad
        from . import review
        print("review: " + review.status(b)[1])
    else:
        print("no fab/ folder was written: a board that fails its checks is not ordered")
    return 0 if good else 1


def drawn(b, pro, checks, offline):
    """A connector that faces inwards is seen in the picture, if it is in the picture."""
    from pcbgate import kicad

    from . import shapes
    version = re.match(r"[\d.]+", kicad.run("version"))
    _, lost = shapes.gather(pro.file("pcb"), version[0] if version else "master", offline)
    names = {Path(x).stem for x in lost}
    bare = [p.ref for p in b.parts.values() if p.footprint.split(":")[1] in names or p.assemble != "none" and p.footprint not in shapes.DRAWN and "model" not in [n[0] for n in p.fp.raw if isinstance(n, list)]]
    checks.append(gates.Check("Layout", "Every part can be seen in the pictures", "warn" if bare else "pass",
                              f"no 3D body for {', '.join(bare)}. Go online once, use --easyeda-models, or put <footprint name>.step in the board's 3d/ folder" if bare else "a body for every part"))


def known(b, lock, checks):
    """Order codes: exist, fit the footprint, and are what we think they are."""
    miss = sorted({f"{p.value} ({p.ref})" for p in b.parts.values() if p.assemble == "jlc" and not p.lcsc})
    unread = sorted({f"{p.lcsc} {p.value}" for p in b.parts.values() if p.assemble == "jlc" and p.lcsc and jlcpart.key(p) not in lock})
    wrong = sorted({f"{p.lcsc} {p.value}: {lock[jlcpart.key(p)]['note'] or 'pads do not fit'}" for p in b.parts.values() if p.lcsc and jlcpart.key(p) in lock and not lock[jlcpart.key(p)]["ok"] and p.assemble == "jlc"})
    alien = sorted({f"{p.ref} {p.lcsc}: {why}" for p in b.parts.values() if p.lcsc and jlcpart.key(p) in lock for why in [jlcpart.same_part(p, lock[jlcpart.key(p)]["mpn"])] if why})
    c = gates.Check
    checks.append(c("Parts", "Each order code is the part it should be", "fail" if alien else "pass", "; ".join(alien[:10]) or "maker's name or coded value read from every record"))
    checks.append(c("Parts", "Every machine-placed part has an order code", "fail" if miss else "pass", "; ".join(miss[:12]) or "yes"))
    checks.append(c("Parts", "JLCPCB's own record was read for every order code", "warn" if unread else "pass", f"{len(unread)} not read: " + "; ".join(unread[:14]) if unread else "package, pin names and pads compared"))
    checks.append(c("Parts", "JLCPCB's footprint lands on ours", "fail" if wrong else "pass", "; ".join(wrong[:8]) or "for every record read"))


def cmd_check(a):
    """Judge the KiCad files as they are now, for example after routing by hand."""
    b = build.load(a.board)
    _, moved = build.from_kicad(b)
    if moved:
        print(f"{moved} parts were moved in KiCad since the last build")
    from pcbgate import kicad

    from . import planes, rules, sch
    pro = kicad.Project(b.folder / "kicad", b.name)
    rails = planes.choose(b)
    masks, w, _ = planes.share(b, rails)
    b.routing = dict(classes=rules.compile_rules(b, masks), masks=masks)
    b.net_names, _ = sch.verify(b, kicad.read_netlist(pro))
    checks, _ = gates.run(b, pro, rules=not a.fast)
    known(b, jlcpart.lock(b.folder), checks)
    return 0 if gates.show(checks) else 1


def cmd_review(a):
    """The packs for the next reviewers, what they found, the designer's answers, and the judge."""
    from pcbgate import kicad

    from . import physics, review, sch
    b = build.load(a.board)
    if (b.folder / "placement.json").exists() and json.loads((b.folder / "placement.json").read_text())["design"] == b.key:
        build.from_kicad(b)
    elif not (a.circuit or a.findings or a.answer or a.status):
        raise build.Stop("there is no layout of this design yet. The circuit comes first: `boardc review --circuit`")
    if a.circuit:
        path, n, new = circuit.pack(build.load(a.board))
        print(f"To be checked: {', '.join(new)}\n\nStart one new agent, without this conversation, with only this:\n\n  Check the circuit in {path}. Start with BRIEF.md and do what it says. Do not open files outside this folder, except datasheets.\n\n"
              f"then: boardc review {a.board} --findings {path / 'findings.json'}")
        return 0
    if a.answer:
        f = review.answer(b, *a.answer, user=a.user_said or "")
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
        ask = "{} the circuit board in {}. Start with BRIEF.md and do what it says. Do not open files outside this folder, except datasheets."
        if a.judge:
            path = review.pack_disputes(b, pro, supply)
            print("Start one new agent, without this conversation, with only this:\n\n  " + ask.format("Rule on a dispute about", path) + f"\n\nthen: boardc review {a.board} --verdict {path / 'verdict.json'}")
            return 0
        if a.ask:
            path = review.pack_questions(b, pro, supply)
            print("Start one new agent, without this conversation, with only this:\n\n  " + ask.format("Answer the questions about", path) + f"\n\nthen: boardc review {a.board} --answers {path / 'answers.json'}")
            return 0
        packs = review.pack(b, pro, supply, 1 if a.again and good else None)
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
    """The circuit alone, plugged in and mistreated in a simulator. Seconds, no placement."""
    b = build.load(a.board)
    r = bench.run(b)
    for area, name, ok, how, _ in r.checks():
        if a.all or not ok or area == "Bench":
            print(f"  {'PASS' if ok else 'FAIL'} {name}: {how}")
    print(f"\n{len(r.cases)} situations, {len(r.asks)} demands. " + ("All met." if r.ok else "Not finished:\n  - " + "\n  - ".join(r.lines())))
    return 0 if r.ok else 1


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


def cmd_adopt(a):
    """Take part positions from the KiCad board after moving things by hand, so that the next build keeps them."""
    b = build.load(a.board)
    data, n = build.from_kicad(b)
    build.save_placement(b, {k: v for k, v in data.items() if k != "design"})
    print(f"{n} parts moved. Run `boardc build {a.board}` to route again.")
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
        if name != "doctor":
            p.add_argument("board", help="folder with board.py")
        for names, kw in opts:
            p.add_argument(*names, **kw)
        p.set_defaults(fn=fn)
    flag = dict(action="store_true")
    add("new", cmd_new, "start a board from the template")
    add("bench", cmd_bench, "try the circuit in a simulator before it is placed: every supply, every wrong wire", (["--all"], dict(action="store_true", help="show the demands that are met, too")))
    add("calc", cmd_calc, "run the calculations only, in seconds")
    add("build", cmd_build, "calculate, place, route, check, solve the copper, write report and fab/",
        (["--seconds"], dict(type=float, default=60, help="time for the placement search, roughly")), (["--replace"], dict(**flag, help="search a new placement even if the design is unchanged")),
        (["--fast"], dict(**flag, help="skip proving the custom rules")), (["--offline"], dict(**flag, help="do not ask EasyEDA for part records, or KiCad's server for 3D models")),
        (["--easyeda-models"], dict(**flag, help="detailed 3D models from JLCPCB through easyeda2kicad, where KiCad has none. For your own use: EasyEDA owns them")),
        (["--force-fab"], dict(**flag, help="write fab/ although checks failed, marked as such")))
    add("check", cmd_check, "judge the KiCad files as they are, for example after hand routing", (["--fast"], flag))
    add("review", cmd_review, "independent review: packs for two new reviewers, their findings, your answers",
        (["--findings"], dict(metavar="FILE", help="read a reviewer's findings.json")), (["--answer"], dict(nargs=3, metavar=("ID", "fixed|wrong|accepted", "WHY"), help="answer one finding")),
        (["--user-said"], dict(metavar="WORDS", help="with accepted: the user's own words. Only the user may accept a serious fault")), (["--judge"], dict(**flag, help="pack what the designer calls wrong for a neutral agent")),
        (["--ask"], dict(**flag, help="pack only the questions that faults of other boards raise, for one new agent")), (["--answers"], dict(metavar="FILE", help="read its answers.json")),
        (["--verdict"], dict(metavar="FILE", help="read the judge's verdict.json")),
        (["--circuit"], dict(**flag, help="before the layout: pack what is new in the circuit for one independent reviewer")), (["--status"], dict(**flag, help="may this board be ordered?")), (["--again"], dict(**flag, help="one more review although the board is through")))
    add("parts", cmd_parts, "compare every order code with JLCPCB's record", (["--shared"], dict(**flag, help=argparse.SUPPRESS)))
    add("pins", cmd_pins, "C header of the pin plan")
    add("adopt", cmd_adopt, "keep part positions you changed in KiCad")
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
