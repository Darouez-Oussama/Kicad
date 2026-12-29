"""The verdict. Every check says pass, warn or fail with a number. A check that could not run is a failure."""
from dataclasses import dataclass

from pcbgate import kicad

from . import bench, calc, expect, islands, jlcpart, physics, place, route


@dataclass
class Check:
    area: str
    name: str
    verdict: str              # pass, warn, fail, info, or aside: a rule of thumb that the designer set aside
    detail: str
    limit: str = ""
    rule: bool = False        # good practice. Without it: KiCad, a datasheet or the request, which nobody can set aside


def _accepted(board, kind, violations):
    left, used = [], set()
    for v in violations:
        text = kicad.describe(v)
        hit = next((i for i, a in enumerate(board.accepted) if a["check"] == kind and a["type"] == v["type"] and a["match"] in text + " "), None)
        if hit is None:
            left.append(text)
        else:
            used.add(hit)
    stale = [f"accepted finding no longer exists: {a['type']} / {a['match']}" for i, a in enumerate(board.accepted) if a["check"] == kind and i not in used and not a["optional"]]
    return left + stale, len(violations) - len(left)


def _paper(board, netlist, add, out):
    """What the layout cannot change: the request, walked through the netlist, and the calculations."""
    data = expect.load(board.folder / "expect.toml")
    if data is None:
        add("Request", "expect.toml", False, "missing. Write the end-to-end wiring tests from the request, before trusting the design")
    else:
        for name, good, detail in expect.check(board, netlist, data):
            add("Request", name, good, detail)
    for row in bench.run(board).checks():                  # again, now that every signal has its pin
        add(*row)
    # --- the paper calculations
    for c in board.calcs:
        if c.verdict != "info":
            lim = " to ".join(f"{v:.4g}" for v in (c.lo, c.hi) if v is not None)
            out.append(Check(c.group, c.title, c.verdict, f"{c.value:.4g} {c.unit}", ("at least " if c.hi is None else "at most " if c.lo is None else "") + lim + f" {c.unit}", c.rule))


def run(board, pro, log=print, rules=True, layout_only=False):
    """All checks on the written project. Returns (checks, extras for the report). layout_only: those that another placement could change."""
    out = []
    add = lambda area, name, ok, detail, limit="", soft=False, rule=False: out.append(Check(area, name, "pass" if ok else "warn" if soft else "fail", detail, limit, rule or soft))
    # --- KiCad's own
    netlist = None if layout_only else kicad.read_netlist(pro)
    if not layout_only:
        found, _ = kicad.erc(pro)
        left, ok = _accepted(board, "erc", found)
        add("KiCad", "Electrical rules", not left, "; ".join(left[:6]) or f"clean, {ok} accepted with a reason")
    found, _ = kicad.drc(pro, save=True)
    left, ok = _accepted(board, "drc", found)
    add("KiCad", "Design rules, zones refilled, schematic parity", not left, "; ".join(left[:8]) or f"clean, {ok} accepted with a reason")
    ignored, excluded = kicad.disabled_checks(pro)
    hidden = sorted(ignored - kicad.DEFAULT_OFF)
    add("KiCad", "No silenced checks", not hidden and not excluded, f"{len(hidden)} ignored, {excluded} excluded")
    if rules and not layout_only:
        dead, unproven = kicad.dead_rules(pro)
        add("KiCad", "Custom rules proven to fire", not dead and not unproven, "dead: " + ", ".join(dead + unproven) if dead or unproven else "each rule was made impossible once, and KiCad objected")
    if not layout_only:
        _paper(board, netlist, add, out)
    # --- placement
    rows = place.near_report(board)
    bad = [r for r in rows if r[2] > r[3] * 1.35]
    add("Layout", "Parts beside the pins they serve", not bad, "; ".join(f"{a} is {d:.1f} mm from {z}, wanted {m:g}" for a, z, d, m, _ in bad[:6]) or f"{len(rows)} distances, worst {max((d / m for _, _, d, m, _ in rows), default=0):.0%} of its limit", "limit + 35 %", rule=True)
    if board.homes:
        out_ = {r: max(x0 - p.x, p.x - x1, y0 - p.y, p.y - y1) for r, (x0, y0, x1, y1) in board.homes.items() for p in [board.parts[r]]}
        far = sorted((r for r, d in out_.items() if d > 3), key=lambda r: -out_[r])
        add("Layout", "The floor plan is followed", not far, "; ".join(f"{r} is {out_[r]:.0f} mm outside" for r in far[:6]) or f"{len(out_)} parts in their areas", "3 mm", soft=True)
    if hasattr(board, "unprinted"):
        add("Layout", "Every connector is named and labelled on the board", not board.unprinted, "no room for: " + "; ".join(board.unprinted) if board.unprinted else "names and pins printed", soft=True)
    if board.islands:
        wrong = islands.astray(board)
        add("Layout", "Every pad stands on its side of the gap", not wrong, "; ".join(wrong[:6]) or f"{len(board.islands)} island{'s' * (len(board.islands) > 1)}, each with its own parts")
    # --- the copper
    cu = physics.Copper(pro.file("pcb"), origin=(50, 50))
    for q, mm, layer, x, y in islands.measured(board, cu, board.net_names) if board.islands else ():
        add("Copper", f"Gap round {q.name}", mm >= q.gap - 0.11, f"{mm:.1f} mm on {layer} at ({x:.0f}, {y:.0f}) is the narrowest place", f"{q.gap:g} mm: {q.why}")
    want = list(board.layers)
    add("Layout", "The file really has the ordered layers", cu.layers == want, f"{len(cu.layers)} copper layers: {', '.join(cu.layers)}", f"{len(want)}")
    if least := board.stack.limits.get("pad_ring"):
        thin = sorted({f"{p.ref} ({(min(q.w, q.h) - q.drill) / 2:.2f} mm)" for p in board.parts.values() if p.assemble != "none" for q in p.fp.pads if q.kind == "thru_hole" and q.number and q.drill >= 0.45 and (min(q.w, q.h) - q.drill_h) / 2 < least - 1e-6})
        add("Layout", "Rings round the holes of parts for thick copper", not thin, ", ".join(thin[:8]) or "all wide enough", f"{least:g} mm, JLCPCB for {board.stack.oz} oz")
    tall = sum(cu.t.values()) + sum(c.below_mm for c in board.stack.copper)
    add("Layout", "Board thickness", 1.4 < tall < 1.75, f"{tall:.2f} mm from the stackup in the file", "1.6 mm nominal")
    supply = physics.supplies(board, cu, board.net_names)
    for r in supply:
        if "error" in r:
            add("Copper", f"{r['net']} supply path", False, r["error"])
            continue
        lim = r["budget"] or 0.05
        add("Copper", f"{r['net']} voltage drop", r["drop"] <= lim, f"{r['drop'] * 1000:.1f} mV at {r['where']} with {r['amps']:.2g} A", f"{lim * 1000:.0f} mV", rule=True)
        if r["track"]:
            rise, i, s = r["track"]
            add("Copper", f"{r['net']} hottest track", rise <= max(20, r["dT"]) * 1.0, f"{rise:.1f} K in {s[6]:.2f} mm carrying {i:.2f} A near ({s[2]:.0f}, {s[3]:.0f})", f"{max(20, r['dT']):.0f} K", rule=True)
        if r["area"]:
            rise, i, w, l, x, y = r["area"]
            add("Copper", f"{r['net']} hottest neck of an area", rise <= max(20, r["dT"]), f"{rise:.1f} K in {w:.2f} mm on {l} carrying {i:.2f} A near ({x:.0f}, {y:.0f})", f"{max(20, r['dT']):.0f} K", rule=True)
        if r["via"]:
            i, v = r["via"]
            top = calc.via_amps(v[3], 20)
            add("Copper", f"{r['net']} busiest via", i <= top, f"{i:.2f} A at ({v[0]:.0f}, {v[1]:.0f})", f"{top:.2f} A for 20 K", rule=True)
    fast, pairs = physics.signals(board, cu, board.net_names)
    for r in fast:
        lim = max(1.6, r["critical"] / 12)
        # A hop over a supply area returns through capacitors. That is harmless while the hop is electrically short.
        hop = r["below"] if r["over"] and r["over"] != ["GND"] else 0.0
        good = r["gap"] <= lim and not r["splits"] and hop <= r["critical"] / 2 and (not r["vias"] or r["via_gnd"] <= 3.0)
        add("Signals", f"{r['net']} return path", good, f"longest stretch without a plane {r['gap']:.1f} mm" + (f", {r['below']:.0f} mm on the bottom over {' and '.join(r['over'])}" if r["below"] else "")
            + (f", {r['vias']} vias, ground via {r['via_gnd']:.1f} mm away" if r["vias"] else ""), f"{lim:.1f} mm gap, one plane, {r['critical'] / 2:.0f} mm over a supply", rule=True)
        if r["max_mm"]:
            add("Signals", f"{r['net']} length", r["length"] <= r["max_mm"], f"{r['length']:.0f} mm", f"{r['max_mm']:g} mm" + (f", {board.nets[r['net']].timing}" if board.nets[r['net']].timing else ""), rule=not board.nets[r['net']].timing)
    for p in pairs:
        lim = calc.critical_mm(p["edge"] or 4) / 10                  # under 2 % of the edge: the halves still switch together
        add("Signals", f"{p['pair']} skew, {p['where']}", p["skew"] <= lim, f"{p['a']:.1f} / {p['b']:.1f} mm, {p['skew']:.2f} mm = {p['ps']:.0f} ps", f"{lim:.1f} mm", rule=True)
        far = p["critical"] / 2
        add("Signals", f"{p['pair']} side by side, {p['where']}", p["apart"] <= far, f"{p['apart']:.0f} mm run apart" + (f", where the {p['z']:g} ohm do not hold" if p["apart"] >= 1 and p["z"] else ""),
            f"{far:.0f} mm, which is too short to matter at {p['edge'] or 4:g} ns", rule=True)
    for c in physics.clamps(board, cu, board.net_names):
        add("Signals", f"{c['ref']} in the way of a surge on {c['net']}", c["stub"] <= 6, f"hangs {c['stub']:.1f} mm beside the way from the connector to the chip", "6 mm, about 6 nH. Beyond that the chip needs an ESD rating of its own", soft=True)
    for p in board.parts.values():
        for q in (q for q in p.fp.pads if p.watts > 0.2 and q.number and q.kind == "smd" and route.cooling_pad(p, q)):
            if not any(o.number == q.number and o.kind == "thru_hole" for o in p.fp.pads):       # else the footprint brings its own holes
                n = physics.vias_in(cu, p, q)
                add("Heat", f"Vias in the cooling pad of {p.ref}", n >= 4, f"{n} vias lead the heat of {p.value} to the planes", "4. Without them the thermal resistance of the datasheet does not hold")
    maps = {s: physics.heat(board, cu, state=s) for s in board.warm or [None]}
    for s, (T, g) in maps.items():
        hot = max(((physics.local_rise(T, g, p), p) for p in board.parts.values()), key=lambda q: q[0])
        ends = s and board.warm[s][1]
        most = hottest_allowed(board, s)
        add("Heat", "Board temperature above ambient" + (f", {s}" if s else ""), T.max() <= most, f"{T.max():.0f} K at the hottest spot, {hot[1].ref} sits on {hot[0]:.0f} K, average {T.mean():.0f} K" + (f". {ends}" if ends else ""), f"{most:g} K", rule=not ends)
    usual = {s: m for s, m in maps.items() if not (s and board.warm[s][1])} or maps
    state = max(usual, key=lambda s: usual[s][0].max())
    if not board.stack.filled and (open_ := vias_in_pads(board, cu)):
        add("Layout", "No via in a pad that is soldered", False, f"{len(open_)}: " + ", ".join(open_[:10]) + ". The solder runs down the hole. Move them out, or order six layers, where JLCPCB fills and caps every via", rule=True)
    T, g = usual[state]
    mean = max(m.mean() for m, _ in usual.values())
    add("Heat", "The board rise assumed in the junction estimates", mean <= board.board_rise, f"average {mean:.1f} K; set board_rise= in board.py if this is higher", f"{board.board_rise:g} K")
    aside(board, out, layout_only)
    return out, dict(cu=cu, supply=supply, fast=fast, pairs=pairs, heat=(T, g), state=state, netlist=netlist)


def vias_in_pads(board, cu):
    """Vias whose hole lies in a pad that needs its solder: small ones, and not the cooling pad under a chip."""
    out = []
    for net, pads in cu.pads.items():
        for q in pads:
            if q["drill"] or min(q["w"], q["h"]) >= 2.0 or not q["num"]:
                continue
            p = board.parts.get(q["ref"])
            if not p or any(route.cooling_pad(p, f) and f.number == q["num"] for f in p.fp.pads):
                continue
            if any(cu.inside(q, v[0], v[1]) for v in cu.vias.get(net, [])):
                out.append(f"{q['ref']}.{q['num']}")
    return sorted(set(out))


def aside(board, checks, partial=False):
    """Rules of thumb that the designer set aside no longer stop the board, but stay visible. What nobody may set aside stays a failure, and says so."""
    for r in board.ruled:
        hits = [c for c in checks if c.name.startswith(r["check"])]
        for c in hits:
            if c.verdict in ("fail", "warn"):
                if c.rule:
                    c.verdict, c.detail = "aside", f"{c.detail}. Set aside by the designer: {r['why']}"
                    r["used"] = True
                else:
                    c.detail += ". This cannot be set aside: it is a limit of a datasheet, a finding of KiCad, or part of the request"
        if not partial and not r["used"]:
            checks.append(Check("Layout", f"Overruled: {r['check']}", "fail", "nothing was set aside by this: " + ("the check passes without it, so remove it" if hits else "no check has a name that begins like this")))


def hottest_allowed(board, state=None):
    """K above ambient. Nobody stays in an accident, so there the question is what the board itself stands: FR-4 130 C, and most parts lose their rating above 105 C."""
    return 105.0 - board.ambient[1] if state and board.warm[state][1] else board.rise_limit


def too_hot(board, sure=2.5):
    """How far a board that is only placed misses its heat limit, K, and in which state. The estimate came out 0.4 to 2.5 K too high on five routed boards, so what misses by more is lost."""
    over = [(float(physics.heat(board, state=s)[0].max()) - hottest_allowed(board, s), s or "") for s in board.warm or [None]]
    return max((x, s) for x, s in over if x > sure) if any(x > sure for x, _ in over) else None


def known(b, lock, checks):
    """Order codes: exist, fit the footprint, and are what we think they are."""
    miss = sorted({f"{p.value} ({p.ref})" for p in b.parts.values() if p.assemble == "jlc" and not p.lcsc})
    unread = sorted({f"{p.lcsc} {p.value}" for p in b.parts.values() if p.assemble == "jlc" and p.lcsc and jlcpart.key(p) not in lock})
    wrong = sorted({f"{p.lcsc} {p.value}: {lock[jlcpart.key(p)]['note'] or 'pads do not fit'}" for p in b.parts.values() if p.lcsc and jlcpart.key(p) in lock and not lock[jlcpart.key(p)]["ok"] and p.assemble == "jlc"})
    alien = sorted({f"{p.ref} {p.lcsc}: {why}" for p in b.parts.values() if p.lcsc and jlcpart.key(p) in lock for why in [jlcpart.same_part(p, lock[jlcpart.key(p)]["mpn"], lock[jlcpart.key(p)].get("says"))] if why})
    c = Check
    checks.append(c("Parts", "Each order code is the part it should be", "fail" if alien else "pass", "; ".join(alien[:10]) or "maker's name or coded value read from every record"))
    checks.append(c("Parts", "Every machine-placed part has an order code", "fail" if miss else "pass", "; ".join(miss[:12]) + ". `boardc stock` finds resistors and capacitors, `boardc learn` everything else" if miss else "yes"))
    checks.append(c("Parts", "JLCPCB's own record was read for every order code", "warn" if unread else "pass", f"{len(unread)} not read: " + "; ".join(unread[:14]) if unread else "package, pin names and pads compared"))
    checks.append(c("Parts", "JLCPCB's footprint lands on ours", "fail" if wrong else "pass", "; ".join(wrong[:8]) or "for every record read"))


def summary(checks):
    n = {v: sum(c.verdict == v for c in checks) for v in ("pass", "warn", "fail", "aside")}
    return n


def show(checks, log=print):
    for c in checks:
        if c.verdict in ("fail", "warn", "aside"):
            log(f"  {c.verdict.upper():4}  {c.area}: {c.name}: {c.detail}" + (f"  [limit {c.limit}]" if c.limit else ""))
    n = summary(checks)
    log(f"{n['pass']} passed, {n['warn']} warnings, {n['fail']} failed" + (f", {n['aside']} rules of thumb set aside" if n["aside"] else ""))
    return n["fail"] == 0
