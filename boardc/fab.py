"""The order folder for JLCPCB: Gerbers, drill, BOM, CPL and a page that says what to click and what to look at."""
import csv
import hashlib
import json
import math
import shutil
import time
import zipfile
from collections import OrderedDict

from pcbgate import kicad

from . import __version__, bench, jlcpart, needs
from .place import turn

# Turn of JLCPCB's part against KiCad's footprint, by package family. A guess for parts that were never measured.
FAMILY = [("SOT-223", 180), ("SOT-23-6", 270), ("SOT-23", 270), ("TSOT-23", 270), ("LQFP", 270), ("TQFP", 270), ("SOIC", 270), ("TSSOP", 270), ("SSOP", 270), ("QFN", 270), ("DFN", 270), ("CP_Elec", 180)]


def positions(board, lock):
    """{ref: (x, y, rotation, evidence)} in JLCPCB's terms: millimetres from the lower left corner, y up."""
    out = {}
    H = board.size[1]
    for p in board.parts.values():
        if p.assemble == "none":
            continue
        m = lock.get(jlcpart.key(p)) if p.lcsc else None
        under = p.side == "bottom"
        as_seen = 180 - p.rot if under else p.rot                    # JLCPCB turns a part as one sees it from above the part
        if m:
            dx, dy = turn(m["dx"], -m["dy"] if under else m["dy"], p.rot)
            out[p.ref] = (p.x + dx, H - (p.y + dy), (as_seen + m["rot"]) % 360, "measured" if m["ok"] else "doubtful")
        else:
            th = next((r for k, r in FAMILY if p.footprint.split(":")[1].startswith(k)), 0)
            pads = [(q.x, q.y) for q in p.fp.pads if q.number]
            cx, cy = (min(a for a, _ in pads) + max(a for a, _ in pads)) / 2, (min(b for _, b in pads) + max(b for _, b in pads)) / 2
            dx, dy = turn(cx, cy, p.rot)
            out[p.ref] = (p.x + dx, H - (p.y + dy), (as_seen + th) % 360, "guessed")
    return out


def replay(board, pos, lock):
    """JLCPCB's preview, offline: put their pads where the CPL says and see which of our pads they hit. Needs the cached records."""
    bad, n = [], 0
    H = board.size[1]
    for ref, (x, y, rot, how) in pos.items():
        p = board.parts[ref]
        if how != "measured" or not (jlcpart.CACHE / f"{p.lcsc}.json").exists():
            continue
        pads, names, _ = jlcpart.read(jlcpart.fetch(p.lcsc))
        ours = []
        for q in p.fp.pads:
            if q.kind != "np_thru_hole" and jlcpart.is_copper(q):
                a, b_ = turn(q.x, q.y, p.rot)
                w, h = (q.w, q.h) if round((p.rot + q.angle) / 90) % 2 == 0 else (q.h, q.w)
                ours.append((q.number, p.x + a, p.y + b_, w / 2, h / 2))
        off = lambda at, o: math.hypot(max(0, abs(at[0] - o[1]) - o[3]), max(0, abs(at[1] - o[2]) - o[4]))      # 0 on the pad
        n += 1
        mine, theirs = {o[0] for o in ours if o[0]}, {a[0] for a in pads}
        loose = [o for o in ours if not o[0]] if mine < theirs and len(mine) >= 3 else []        # a shell without a number in KiCad
        ours = [o for o in ours if o[0]] + loose
        same_numbers = mine == theirs or bool(loose)
        one = jlcpart._merged(mine, theirs, {q.number: q.name for q in p.sym.pins}, names)            # several of their pads are one of ours
        same_numbers = same_numbers or bool(one)
        for num, px, py in pads:
            num = one.get(num, num)
            u, v = jlcpart.spin(px, py, rot)
            at = (x - u if p.side == "bottom" else x + u, H - y + v)
            hit = min(loose if loose and num not in mine else ours, key=lambda o: (off(at, o), math.dist(at, o[1:3])))
            # two-pin parts with a polarity may be numbered the other way round on purpose: measure() mapped them by pin name
            if off(at, hit) > 0.15 or (same_numbers and num in mine and hit[0] != num and not jlcpart.is_polar(p) and len(ours) > 2):
                bad.append(f"{ref} pad {num} lands on pad {hit[0]}, {off(at, hit):.2f} mm outside it")
                break
    return n, bad


def bom(board):
    """One line per order code. JLCPCB leaves a code that appears twice unconfirmed."""
    rows = OrderedDict()
    for p in sorted(board.parts.values(), key=lambda p: (p.ref.rstrip("0123456789"), p.ref)):
        if p.assemble == "jlc":
            k = p.lcsc or f"?{p.value}|{p.footprint}"
            rows.setdefault(k, []).append(p)
    return rows


def export(board, pro, checks, lock, commit="", extra=None, log=print):
    """Writes fab/. The caller decides whether the board has earned it."""
    out = board.folder / "fab"
    if out.exists():
        shutil.rmtree(out)
    g = out / "gerbers"
    g.mkdir(parents=True)
    pcb, sch = pro.file("pcb"), pro.file("sch")
    layers = [*board.layers, "F.Mask", "B.Mask", "F.Paste", "B.Paste", "F.SilkS", "B.SilkS", "Edge.Cuts"]
    kicad.run("pcb", "export", "gerbers", "--layers", ",".join(layers), "--subtract-soldermask", "--use-drill-file-origin", "--precision", "6", "-o", f"{g}/", pcb)
    kicad.run("pcb", "export", "drill", "--format", "excellon", "--drill-origin", "plot", "--excellon-separate-th", "--excellon-units", "mm", "--generate-map", "--map-format", "gerberx2", "-o", f"{g}/", pcb)
    made = [f for f in g.iterdir() if f.suffix != ".gbrjob"]
    plotted = [f for f in made if f.suffix[:2] == ".g" and "drl" not in f.name]
    if len(plotted) < len(layers):
        raise kicad.GateError(f"{len(plotted)} Gerber files for {len(layers)} layers")
    archive = out / f"{board.name}-rev{board.rev}-gerbers.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(made):
            if "drl_map" not in f.name:
                z.write(f, f.name)
    rows = bom(board)
    with open(out / f"{board.name}-bom-jlc.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "JLCPCB Part #"])
        for code, ps in rows.items():
            w.writerow([ps[0].value if ps[0].ref[0] in "RCL" else ps[0].mpn or ps[0].value, ",".join(p.ref for p in ps), ps[0].footprint.split(":")[1], ps[0].lcsc])
    pos = positions(board, lock)
    with open(out / f"{board.name}-cpl-jlc.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for ref, (x, y, r, _) in pos.items():
            if board.parts[ref].assemble == "jlc":
                w.writerow([ref, f"{x:.4f}mm", f"{y:.4f}mm", board.parts[ref].side.capitalize(), f"{r:g}"])
    with open(out / f"{board.name}-solder-by-hand.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Part", "Order code", "Maker", "Footprint"])
        for p in board.parts.values():
            if p.assemble == "hand":
                w.writerow([p.ref, p.mpn, p.lcsc, p.maker, p.footprint.split(":")[1]])
    kicad.run("sch", "export", "pdf", "-o", out / f"{board.name}-schematic.pdf", sch)
    n, bad = replay(board, pos, lock)
    guessed = sorted(r for r, q in pos.items() if q[3] != "measured" and board.parts[r].assemble == "jlc")
    order_page(board, out, rows, lock, n, bad, guessed, checks, commit)
    if extra:
        bringup_page(board, out, extra["supply"], extra["heat"], [(c.name, c.verdict == "pass", c.detail) for c in checks if c.area == "Request"])
    files = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(out.iterdir()) if f.is_file()}
    (out / "manifest.json").write_text(json.dumps(dict(board=board.name, revision=board.rev, commit=commit, made=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), kicad=kicad.run("version"),
                                                       boardc=__version__, verdict={v: sum(c.verdict == v for c in checks) for v in ("pass", "warn", "fail", "aside")}, copper=_copper(board), sha256=files), indent=2) + "\n")
    log(f"fab/: {len(plotted)} Gerbers, {len(rows)} BOM lines, {sum(len(r) for r in rows.values())} placements; {n} replayed on JLCPCB's own footprints, {len(bad)} wrong, {len(guessed)} rotations guessed")
    return bad, guessed


def needs_page(board):
    """What the board was designed for, who said so, and what the reviewers would have asked."""
    from . import review
    if not board.outside:
        return []
    t = ["## What it was designed for", "", "Read this before the money goes out. Whatever is assumed, nobody has confirmed: compare it with what you will really connect, and say so if it differs.", "",
         "| Connector | What | In numbers | Who said so |", "|---|---|---|---|",
         *[f"| {at} | {what}{'. ' + why[0].upper() + why[1:] if why else ''} | {nums} | {'**assumed**' if said == 'assumed' else said} |" for at, what, nums, said, why in needs.table(board)], ""]
    if asked := review.asked(board):
        t += ["The last reviewer would have asked you:", "", *[f"- [ ] {q}" for q in asked], ""]
    return t


def _unconfirmed(board):
    """What is only assumed and has no margin: see needs.tight()."""
    from .build import load
    if not board.folder or not (board.folder / "board.py").exists() or not board.outside:
        return []
    b = load(board.folder)
    return needs.tight(b, bench.run(b).rows)


def _reviewed(board):
    from . import review
    good, line = review.status(board)
    gone, _ = review.unchecked(board)
    danger = [w for w, released in board.hazards if len(released.split()) < 3]
    ask = _unconfirmed(board)
    first = (["A qualified person has to release this: " + " ".join(danger)] if danger else []) + (
        ["The user has to confirm what this board stands or falls with: " + " ".join(f"{at}: {what}. {text}." for at, what, text in ask)] if ask else [])
    if first:
        return "> **Do not order yet.** " + " ".join(first) + " " + line + "."
    return ("> " if good else "> **Do not order yet.** ") + line + "." + (f" No reviewer could check {', '.join(gone)}: compare these with a datasheet or the part itself." if gone else "")


def _copper(board):
    from . import review
    return review.copper(board)


def differs(board, p):
    """True when the .kicad_pcb has other tracks or vias than the drawing in layout.py."""
    from . import physics
    cu = physics.Copper(board.folder / "kicad" / f"{board.name}.kicad_pcb")
    key = lambda x0, y0, x1, y1: tuple(sorted(((round(x0, 2), round(y0, 2)), (round(x1, 2), round(y1, 2)))))
    there = sorted(key(*t[1:5]) for ts in cu.tracks.values() for t in ts) + sorted((round(v[0], 2), round(v[1], 2)) for vs in cu.vias.values() for v in vs)
    return there != sorted(key(t.x0, t.y0, t.x1, t.y1) for t in p.tracks) + sorted((round(v.x, 2), round(v.y, 2)) for v in p.vias)


def stale(board):
    """True when fab/ was made from other copper than the .kicad_pcb has now. Then the Gerbers in it belong to another board."""
    man = board.folder / "fab" / "manifest.json"
    was = json.loads(man.read_text()).get("copper") if man.exists() else None
    return bool(was) and was != _copper(board)


def stamp(board):
    """Bring the first line of an existing ORDER.md up to date: the review, and whether the files still belong to this board. The files to upload do not change."""
    path = board.folder / "fab" / "ORDER.md"
    if path.exists():
        t = path.read_text(encoding="utf-8").split("\n")
        at = next((i for i, l in enumerate(t) if i < 6 and l.startswith("> ")), None)
        if at is not None:
            t[at] = "> **Do not order.** These files were made before the copper of the board was changed. `boardc check` or `boardc build` writes new ones when the board passes." if stale(board) else _reviewed(board)
            path.write_text("\n".join(t), encoding="utf-8")
            man = path.with_name("manifest.json")
            m = json.loads(man.read_text())
            m["sha256"]["ORDER.md"] = hashlib.sha256(path.read_bytes()).hexdigest()
            man.write_text(json.dumps(m, indent=2) + "\n")


def order_page(board, out, rows, lock, n, bad, guessed, checks, commit):
    lim, s = board.stack.limits, board.stack
    extended = [ps[0] for c, ps in rows.items() if lock.get(jlcpart.key(ps[0]), {}).get("kind", "").startswith("Ext")]
    basic = [ps[0] for c, ps in rows.items() if lock.get(jlcpart.key(ps[0]), {}).get("kind", "").startswith("Basic")]
    hand = [p for p in board.parts.values() if p.assemble == "hand"]
    unknown = [ps[0] for ps in rows.values() if jlcpart.key(ps[0]) not in lock]
    fails = [c for c in checks if c.verdict == "fail"]
    W, H = board.size
    hole, ring = min([(lim["drill"], lim["via"])] + [(q.drill, min(q.w, q.h)) for p in board.parts.values() for q in p.fp.pads if q.drill and q.kind == "thru_hole"])
    t = [f"# Ordering {board.title}, rev {board.rev}", "", _reviewed(board), ""]
    t += needs_page(board)
    if board.compared:
        t += ["## Why these parts", "", "| For | Taken | Looked at, and why not |", "|---|---|---|", *[f"| {job} | {part} | {'; '.join(f'{k}: {w}' for k, w in over.items())} |" for job, part, over in board.compared], ""]
    if out_ := [c for c in checks if c.verdict == "aside"]:
        t += ["## Rules of thumb that the designer set aside", "", "None of them is a limit of a datasheet. Read the reason, and object if it does not convince you.", "", *[f"- {c.name}: {c.detail}" for c in out_], ""]
    if (board.folder / "quote").is_dir() and board.folder.name != "quote" and (other := sorted(q.name for q in (board.folder / "quote").iterdir() if q.is_dir())):
        t += [f"The same board is in `quote/{other[0]}` with another number of layers. Ask for both prices and order the cheaper one: both are complete and passed the same checks.", ""]
    if fails:
        t += ["> **Do not order.** These checks failed:", *[f"> - {c.area}: {c.name}: {c.detail}" for c in fails], ""]
    t += [f"Upload `{board.name}-rev{board.rev}-gerbers.zip` at jlcpcb.com, then set:", "", "| Field | Value | Why |", "|---|---|---|",
          f"| Layers | {len(board.layers)} | |", f"| Dimensions | {W:g} x {H:g} mm | the page should read the same from the Gerbers |", "| PCB thickness | 1.6 mm | the stackup was calculated for it |",
          f"| Outer copper | {s.oz} oz | track widths were calculated for it |",
          *([f"| Specify stackup | {s.name} | impedances were solved on this one: another prepreg changes them |"] if len(board.layers) > 2 and s.oz == 1 else ["| Specify stackup | No | nothing on this board needs a controlled impedance |"] if len(board.layers) > 2 else []),
          f"| Min via hole / pad | {hole:g} / {ring:g} mm | {'free of charge at this size' if hole >= 0.3 or ring >= 0.45 else 'this size costs extra'} |",
          f"| Surface finish | {'ENIG' if len(board.layers) > 2 else 'HASL lead-free'} | {'flat pads for the 0.5 mm pitch parts' if len(board.layers) > 2 else 'cheapest that solders well at this pitch'} |",
          "| Via covering | Epoxy Filled & Capped | JLCPCB fills vias at no extra cost from six layers up |" if s.filled else "| Via covering | Tented | no via stands in a small pad, so filling them would only cost money |", "| Confirm production file | Yes | a person looks before it is etched |", "", "Limits used in this design, to compare with JLCPCB's capability page today:", "", f"> {lim['jlc']}", "",
          "## Assembly", "", ("**Both sides**, so choose Standard PCBA: the economic one places parts on one side only. Compare the parts on the bottom in their preview, turned as you see them from below. "
                             if any(p.side == "bottom" and p.assemble == "jlc" for p in board.parts.values()) else "Top side. ") + f"Upload `{board.name}-bom-jlc.csv` and `{board.name}-cpl-jlc.csv`.", "",
          f"- {len(rows)} order codes, {sum(len(r) for r in rows.values())} placements: {len(basic)} basic, {len(extended)} extended" + (f", {len(unknown)} not looked up" if unknown else "") + ". Extended parts add a loading fee each.",
          "- " + (f"{n} placements were replayed on JLCPCB's own footprints: " + ("all land on the right pads." if not bad else "**these do not: " + "; ".join(bad[:8]) + "**") if n else
                  "**No placement was replayed on JLCPCB's footprints**, because their records could not be read during this build. The rotations are those measured earlier. Build once with a connection before you order."), "",
          "In their preview, check pin 1 and polarity of these. " + ("Nothing to add: all were measured." if not guessed else "Their rotation is a guess by package family, because JLCPCB's record was not available when this was built:"), ""]
    t += [f"- [ ] {r} ({board.parts[r].value})" for r in guessed]
    look = [p for p in board.parts.values() if p.assemble == "jlc" and p.ref not in guessed and (jlcpart.is_polar(p) or len(p.pins) > 2)]
    t += ["", "Measured, but still worth one look because a mistake here is expensive:", "", "- [ ] " + ", ".join(p.ref for p in look)]
    if hand:
        t += ["", "## Solder by hand", "", "Through-hole parts, left out of the assembly files to save the manual-soldering fee. Buy them separately (`" + f"{board.name}-solder-by-hand.csv`).", "",
              *[f"- {p.ref}: {p.mpn} {f'({p.lcsc})' if p.lcsc else ''}{'. ' + p.note if p.note and not p.note.startswith("Needs") else ''}" for p in hand]]
    if extras := [p for p in board.parts.values() if p.note.startswith("Needs")]:
        t += ["", "## Buy as well", "", "Not soldered, so in none of the files.", "", *[f"- [ ] {p.ref} ({p.value}): {p.note[0].lower() + p.note[1:]}." for p in extras]]
    t += ["", "Order five boards and assemble two. The first batch is a test: `BRINGUP.md` has the readings to expect.", "", f"Built by boardc {__version__}" + (f" from commit {commit[:12]}." if commit else " from uncommitted files.")]
    (out / "ORDER.md").write_text("\n".join(t) + "\n", encoding="utf-8")


def bringup_page(board, out, supply, heat, wiring):
    """The first power-up, with the readings this board should give. Written now, while a missing test point is still free."""
    from .physics import local_rise
    T, g = heat
    rails = [n for n in board.nets.values() if n.kind == "power" and n.amps and n.v[1] >= 1 and not n.name.endswith("_SENSE")]      # a shunt to ground reads as a short, and should
    fed = [n for n in rails if n.source and n.source[0][0] == "J"]                       # supplies that come in through a connector

    def point(n):
        """Where a probe reaches this net: a test point, else a capacitor, else a connector, else any pin."""
        order = lambda q: next((i for i, k in enumerate(("TP", "C", "J", "F", "L")) if q[0].ref.startswith(k)), 9)
        p, k = min(board.on(n.name), key=order)
        return p.ref if p.ref.startswith("TP") else f"{p.ref} pin {k}"
    drop = {r["net"]: r for r in supply if "error" not in r}
    t = [f"# First power-up of {board.title}, rev {board.rev}", "", "One step at a time. A reading that surprises you is information: write it down before you change anything.", "",
         "| Step | Do | Expect | Measured |", "|---|---|---|---|"]
    n = 0

    def step(do, expect):
        nonlocal n
        n += 1
        t.append(f"| {n} | {do} | {expect} | |")
    step("Look at " + ", ".join(p.ref for p in board.parts.values() if jlcpart.is_polar(p) or p.ref[0] in "UQ")[:400], "pin 1 and polarity as in `report.html`, no bridges")
    for r in rails:
        step(f"Unpowered: resistance from {r.name} ({point(r)}) to ground", "not a short: above 50 Ω, rising while the capacitors charge")
    typical = lambda r: next((m for m in rails if m.name == r.name.removesuffix("_IN")), r)
    volts = lambda r: sum(typical(r).work or typical(r).v) / 2
    for i, r in enumerate(fed):
        where = f"{r.source[0]} ({board.parts[r.source[0]].value})"
        if i:
            step(f"Switch off and unplug the first supply. Feed only {where}: {volts(r):.1f} V, current limit 100 mA", "limit not reached, and the supplies that this input feeds read the same as before")
            continue
        step(f"Bench supply on {where}: {volts(r):.1f} V, current limit 100 mA, nothing else plugged in", "limit not reached. If it is, switch off and look for what is warm")
        for m in rails:
            if m in fed or m.name.endswith(("_IN", "_F")):
                continue
            lo, hi = m.work or m.v
            step(f"Voltage of {m.name} at {point(m)}", f"{lo:.2f} to {hi:.2f} V")
    step("Back to normal supply. Raise the current limit to the design value and connect the loads", "; ".join(f"{r.name}: up to {drop[r.name]['amps']:.2g} A, {drop[r.name]['drop'] * 1000:.0f} mV lost on the way to {drop[r.name]['where']}" for r in rails if r.name in drop and drop[r.name]["amps"] >= 0.1))
    warm = sorted(((local_rise(T, g, p), p) for p in board.parts.values() if p.watts > 0.05 and not p.heatsink), key=lambda q: -q[0])[:4]
    if warm:
        step("After ten minutes at full load, temperature by camera or touch", "; ".join(f"board under {p.ref} about {r:.0f} K above the room" for r, p in warm))
    step("Connect the debugger, or the bootloader over USB", "the chip answers")
    t += ["", "Then one function at a time. These are the paths the wiring tests proved, so a fault here is in assembly or firmware:", "", "| Function | Path | Works |", "|---|---|---|"]
    t += [f"| {name} | {detail} | |" for name, ok, detail in wiring]
    (out / "BRINGUP.md").write_text("\n".join(t) + "\n", encoding="utf-8")
