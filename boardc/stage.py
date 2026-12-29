"""Where a board stands, and what comes next: the method as a command.

Every stage looks at the files themselves, never at a list that somebody ticked, so it is right after a break, after an edit in KiCad, and for an agent that has never seen this board.
The first stage that is not finished is the one to work on: what comes later would be built on it."""
import json
import tomllib
from pathlib import Path

from . import bench, build, catalogue, circuit, hand, learn, pen, review, sketch
from .model import DesignError

ORDER = ["Request", "Circuit", "Blind spots", "First stranger", "Layout", "Judge", "Second stranger", "Order"]


def _drafts(folder):
    path = Path(folder) / "cards.toml"
    return [k for k, v in tomllib.loads(path.read_text(encoding="utf-8")).items() if isinstance(v, dict) and v.get("draft")] if path.exists() else []


def _sorted(lines):
    """What is wrong with the circuit, by what cures it: (command, lines)."""
    piles = {}
    for t in lines:
        if "has an order code" in t:
            piles.setdefault("stock", []).append(t)
        elif t.startswith("no card for"):
            piles.setdefault("learn", []).append(t)
        elif t.startswith("the request"):
            piles.setdefault("request", []).append(t)
        else:
            piles.setdefault("circuit", []).append(t)
    return piles


def look(folder):
    """(stage, what is missing [lines], what to do next [lines], what is finished [lines])"""
    folder, done = Path(folder), []
    d = str(folder)
    if not (folder / "board.py").exists():
        return "Request", ["there is no board.py"], [f"boardc new {d}", "then expect.toml from the request, before board.py: what plugs in, in numbers, and which signal goes where"], done
    told, blank = folder / "expect.toml", Path(__file__).parent / "template" / "expect.toml"
    if not told.exists() or told.read_text(encoding="utf-8") == blank.read_text(encoding="utf-8"):
        return "Request", ["expect.toml does not say what this board is for" + (": it is still the one of the example" if told.exists() else "")], [
            "ask what plugs into every connector, in numbers, and what must never happen, each question with your assumption", "write expect.toml from the answer, before board.py: one [[path]] for every signal, one [[outside]] for every connector"], done
    try:
        b = build.load(folder)
    except DesignError as e:
        return "Circuit", [str(e)], ["correct board.py. The message names the line of thought that does not work"], done
    if drafts := _drafts(folder):
        return "Circuit", [f"{x} still has the card that a machine drafted" for x in drafts], ["compare every line of cards.toml with the page that it names, add what the maker demands, then remove draft = true"], done
    r = bench.run(b)
    paper = b.problems() + build.on_paper(b, offline=True)
    lines = paper + ([] if r.ok else r.lines())
    if lines:
        piles = _sorted(lines)
        way = {"request": "write expect.toml from what the user said, or change the design until it does what was asked", "learn": f"boardc learn <part> {d}", "stock": f"boardc stock {d}",
               "circuit": "change the design, never the limit. `boardc calc` shows the arithmetic. What the board honestly cannot do goes into b.limit()"}
        first = next(k for k in ("request", "learn", "circuit", "stock") if k in piles)
        return "Request" if first == "request" and len(piles) == 1 else "Circuit", lines[:12] + ([f"and {len(lines) - 12} more"] if len(lines) > 12 else []), [*(way[k] for k in ("request", "learn", "circuit", "stock") if k in piles), f"boardc bench {d}"], done
    done.append(f"circuit: {len(r.cases)} situations and {len(r.asks)} demands of datasheets, all met")
    more = []
    if same := learn.untested(b):
        more.append(f"taken from the library and compared with nothing: {', '.join(same)}. `boardc find`, then b.chose()")
    seen = folder / "blind.json"
    if not seen.exists():
        return "Blind spots", ["nobody has tried yet which mistakes in this circuit would go unnoticed"], [f"boardc blind {d}", "compare what it lists with the datasheets, or write a [[measure]] into expect.toml", *more], done
    was = json.loads(seen.read_text())
    done.append(f"blind spots: {was['noticed']} of {was['made']} mistakes noticed" + ("" if was["design"] == b.key else ". The design has changed since, so look again when it is more than a value"))
    good, line = circuit.state(b)
    if not good:
        return "First stranger", [line], [f"boardc review {d} --circuit" if "--ask" not in line else f"boardc review {d} --ask", "give the pack to one new agent, answer every finding, repair what is real", *more], done
    done.append("first stranger: " + line)
    made = folder / "kicad" / f"{b.name}.kicad_pcb"
    man = folder / "fab" / "manifest.json"
    old = json.loads(man.read_text()) if man.exists() else {}
    same = made.exists() and bool(old) and old.get("copper") == review.copper(b)
    if pen.exists(b):
        try:
            p = pen.draw(b, lambda s: None)
            faults = p.faults()
        except DesignError as e:
            return "Layout", [str(e)], ["correct layout.py", f"boardc draw {d}"], done
        if faults:
            return "Layout", [f"{k}: {t}" + (f" at ({x:.1f}, {y:.1f})" if x is not None else "") for k, t, x, y in faults[:12]] + ([f"and {len(faults) - 12} more"] if len(faults) > 12 else []), [
                "cure each fault where it is. Three times at the same spot: turn or move the part", f"boardc draw {d}"], done
        if text := (folder / "layout.py").read_text(encoding="utf-8").count(sketch.TODO.split(".")[0]):
            more.append(f"{text} steps of layout.py still have no reason: found by the placer. The weakest spots of `boardc draw` say where to begin")
        if made.exists():
            tracks, vias, _, _ = hand.read(b)
            if hand.differences(b, tracks, vias, *hand._drawing(b)):
                if old and not same:
                    return "Layout", ["the board in KiCad differs from layout.py, and it was changed after the last build"], [f"boardc adopt {d}, if the change was meant. The next build would lose it", *more], done
                return "Judge", ["layout.py has changed since the last build"], [f"boardc build {d}", *more], done
        done.append("layout: drawn, nothing collides and nothing is open")
    spot = folder / "placement.json"
    if not same or not spot.exists() or json.loads(spot.read_text()).get("design") != b.key:
        if made.exists() and old and not same:
            return "Judge", ["the board in KiCad was changed after the last build"], [f"boardc check {d} judges it as it is", f"boardc adopt {d} --copper writes it into layout.py, so that later builds keep it"], done
        why = sketch.too_big(b) if not pen.exists(b) else ""
        steps = [f"boardc sketch {d}, then draw the delicate parts yourself: {why} deserve better than an automatic layout", f"boardc build {d} --auto, if a first sample may be plain"] if why else [f"boardc build {d}"]
        return "Judge" if pen.exists(b) else "Layout", ["no finished build of this design"], [*steps, *more], done
    done.append(f"judge: {old['verdict']['pass']} checks passed, {old['verdict']['warn']} warnings, {old['verdict'].get('aside', 0)} set aside with a reason")
    good, line = review.status(b)
    if not good:
        way = next((w for w in ("--copper", "--ask", "--judge", "--circuit") if w in line), "")
        return "Second stranger", [line], [f"boardc review {d} {way}".strip(), *more], done
    done.append("second stranger: " + line)
    closed = [what for what, released in b.hazards if len(released.split()) < 3]
    if closed:
        return "Order", [f"can hurt somebody and nobody has released it: {x}" for x in closed], ["ask the user who is qualified and has checked it, and quote their words in b.hazard()"], done
    return "Order", [], ["read fab/ORDER.md to the user, with every risk and assumption. Only the user orders", "when the boards arrive: fab/BRINGUP.md, and the pcb-bringup skill", *more], done


def lines(folder):
    stage, missing, todo, done = look(folder)
    out = [f"  done    {x}" for x in done]
    out.append(f"{stage.upper()}, stage {ORDER.index(stage) + 1} of {len(ORDER)}" + (":" if missing else ": everything is ready"))
    out += [f"  missing {x}" for x in missing]
    out += [f"  next    {x}" for x in todo]
    return out
