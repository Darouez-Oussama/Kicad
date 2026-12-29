"""One self-contained page per board: verdict, pictures, heat and voltage maps, and every number with its formula and source."""
import base64
import html
import io
import os
import re
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from pcbgate import kicad

from . import draw, jlcpart

RAMP = np.array([(13, 8, 135), (84, 2, 163), (139, 10, 165), (185, 50, 137), (219, 92, 104), (244, 136, 73), (254, 188, 43), (240, 249, 33)], float)


def ramp(v):
    """Values 0..1 to colours that also read in grey."""
    v = np.clip(np.nan_to_num(v), 0, 1) * (len(RAMP) - 1)
    i = np.minimum(v.astype(int), len(RAMP) - 2)
    f = (v - i)[..., None]
    return (RAMP[i] * (1 - f) + RAMP[i + 1] * f).astype(np.uint8)


def b64(im, kind="PNG"):
    f = io.BytesIO()
    im.save(f, kind, **({"quality": 84} if kind == "JPEG" else {"optimize": True}))
    return f"data:image/{kind.lower()};base64," + base64.b64encode(f.getvalue()).decode()


def render(pro, side):
    """KiCad's own 3D view, cropped to the board, on white. side: top, bottom, or angle."""
    from . import shapes
    os.environ.update({k: str(v) for k, v in shapes.gather(pro.file("pcb"), offline=True)[0].items()})
    with tempfile.TemporaryDirectory() as t:
        path = Path(t) / f"{side}.png"
        kicad.run("pcb", "render", "--side", side.replace("angle", "top"), *(["--rotate", "-45,0,30"] if side == "angle" else []), "--zoom", "0.85" if side == "angle" else "0.95", "-w", "1600", "--height", "1300", "--background", "transparent", "-o", path, pro.file("pcb"))
        im = Image.open(path).convert("RGBA")
    im = im.crop(im.getchannel("A").getbbox() or (0, 0, *im.size))
    page = Image.new("RGB", (im.width + 24, im.height + 24), (255, 255, 255))
    page.paste(im, (12, 12), im)
    return page


def outlines(d, board, s, color):
    from .place import world_rects
    for p in board.parts.values():
        x0, y0, x1, y1 = world_rects(p)[0]
        if p.ref[0] in "UJQL" or p.watts > 0.05:            # chips, connectors, and whatever makes heat
            d.rectangle([x0 * s, y0 * s, x1 * s, y1 * s], outline=color)
            size = min(1.5, 1.4 * (x1 - x0) / len(p.ref))
            d.text(((x0 + x1) / 2 * s, (y0 + y1) / 2 * s), p.ref, fill=color, font=draw.font(max(8, int(size * s))), anchor="mm")


def heat_map(board, T, g, s=8):
    im = Image.fromarray(ramp(T / max(T.max(), 1e-6))).resize((int(board.size[0] * s), int(board.size[1] * s)), Image.BICUBIC)
    outlines(ImageDraw.Draw(im), board, s, (255, 255, 255))
    return im


def drop_map(board, cu, row, s=8):
    """Voltage lost on the way, for every piece of one supply net."""
    r = row["result"]
    top = max(row["drop"], 1e-9)
    W, H = int(board.size[0] * s), int(board.size[1] * s)
    im = Image.new("RGB", (W, H), (244, 245, 247))
    for l, idx in r["grids"].items():
        v = np.where(idx >= 0, -r["V"][np.maximum(idx, 0)] / top, np.nan)
        lay = Image.fromarray(ramp(v)).resize((W, H), Image.NEAREST)
        mask = Image.fromarray(((idx >= 0) * 150).astype(np.uint8)).resize((W, H), Image.NEAREST)
        im.paste(lay, (0, 0), mask)
    d = ImageDraw.Draw(im)
    for _, l, x0, y0, x1, y1, w, a, b in r["segs"]:
        c = tuple(int(q) for q in ramp(np.array([-(r["V"][a] + r["V"][b]) / 2 / top]))[0])
        d.line([(x0 * s, y0 * s), (x1 * s, y1 * s)], fill=c, width=max(2, int(w * s)))
    outlines(d, board, s, (100, 116, 139))
    return im


CSS = """
:root{--ink:#14213d;--soft:#5b6475;--line:#d9dee7;--card:#fff;--bg:#f6f7f9;--ok:#0f766e;--warn:#b45309;--bad:#b91c1c;--accent:#1d4ed8}
@media(prefers-color-scheme:dark){:root{--ink:#e6e9ef;--soft:#9aa4b5;--line:#2b3342;--card:#171c26;--bg:#0f131a;--ok:#2dd4bf;--warn:#fbbf24;--bad:#f87171;--accent:#93b4ff}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,Segoe UI,Roboto,sans-serif}
main{max-width:1120px;margin:auto;padding:28px 20px 80px}h1{font-size:30px;margin:0 0 4px;text-wrap:balance}h2{font-size:20px;margin:44px 0 12px}
p{max-width:75ch}.soft{color:var(--soft)}.verdict{display:flex;gap:26px;flex-wrap:wrap;border-top:3px solid var(--v);background:var(--card);padding:18px 20px;margin:20px 0}
.verdict b{font-size:26px;display:block;font-variant-numeric:tabular-nums}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(330px,100%),530px));gap:18px}
figure{margin:0;background:var(--card);border:1px solid var(--line);padding:10px}figure img{width:100%;display:block}figcaption{font-size:13px;color:var(--soft);padding-top:8px}
.wrap{overflow-x:auto;background:var(--card);border:1px solid var(--line)}table{border-collapse:collapse;width:100%;font-size:13.5px}th,td{text-align:left;padding:7px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-weight:600;color:var(--soft);white-space:nowrap}td.n{font-variant-numeric:tabular-nums;white-space:nowrap}.pass{color:var(--ok)}.warn,.aside{color:var(--warn);font-weight:600}.fail{color:var(--bad);font-weight:700}
details{margin:10px 0}summary{cursor:pointer;font-weight:600;padding:6px 0}code{font:13px ui-monospace,Consolas,monospace}.bar{height:12px;background:linear-gradient(90deg,rgb(13,8,135),rgb(185,50,137),rgb(244,136,73),rgb(240,249,33));margin:4px 0}
"""


def write(board, pro, checks, extra, path, lock):
    e = html.escape
    n = {v: sum(c.verdict == v for c in checks) for v in ("pass", "warn", "fail", "aside")}
    good = n["fail"] == 0
    T, g = extra["heat"]
    pics = [("The board", render(pro, "angle")), ("Top side", render(pro, "top")), ("Bottom side", render(pro, "bottom"))]
    out = [f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>{e(board.title)}, rev {e(board.rev)}</title><style>{CSS}</style><main>",
           f"<h1>{e(board.title)}</h1><p class=soft>Revision {e(board.rev)} · {board.size[0]:g} × {board.size[1]:g} mm · {len(board.layers)} layers, {board.stack.name} · {len(board.parts)} parts · {len(board.nets)} nets</p>",
           f"<div class=verdict style='--v:var(--{'ok' if good else 'bad'})'><div><b class={'pass' if good else 'fail'}>{'Must not be ordered' if not good else 'Passes, with warnings' if any(c.verdict == 'warn' for c in checks) else 'Passes every check'}</b><span class=soft>as built, from the KiCad files</span></div>"
           + "".join(f"<div><b>{n[v]}</b><span class=soft>{t}</span></div>" for v, t in (("pass", "passed"), ("warn", "warnings"), ("fail", "failed"), *([("aside", "rules of thumb set aside")] if n["aside"] else []))) + "</div>"]
    bad = [c for c in checks if c.verdict in ("fail", "warn", "aside")]
    if bad:
        out.append("<div class=wrap><table><tr><th>Finding<th>What was measured<th>Limit</tr>" + "".join(f"<tr><td class={c.verdict}>{e(c.area)}: {e(c.name)}<td>{e(c.detail)}<td>{e(c.limit)}</tr>" for c in bad) + "</table></div>")
    out.append("<h2>The board</h2><div class=grid>" + "".join(f"<figure><img alt='{t}' src='{b64(i, 'JPEG')}'><figcaption>{t}, rendered by KiCad</figcaption></figure>" for t, i in pics) + "</div>")
    out.append("<h2>What the copper does</h2><p>Solved on the finished layout: every track, via and pour as a resistor network, and the whole board as a cooling fin.</p><div class=grid>")
    out.append(f"<figure><img alt='Temperature map' src='{b64(heat_map(board, T, g))}'><figcaption><div class=bar></div>Board temperature, 0 to {T.max():.0f} K above ambient, {sum(board.burning(extra.get('state')).values()):.1f} W into the board in still air{', ' + e(extra['state']) if extra.get('state') else ''}</figcaption></figure>")
    rows = [r for r in extra["supply"] if "error" not in r and r["result"]["grids"] or r.get("amps", 0) >= 0.5 and "error" not in r]
    for r in sorted(rows, key=lambda r: -r["amps"])[:5]:
        out.append(f"<figure><img alt='Voltage drop of {e(r['net'])}' src='{b64(drop_map(board, extra['cu'], r))}'><figcaption><div class=bar></div>{e(r['net'])}: 0 to {r['drop'] * 1000:.1f} mV lost with {r['amps']:.2g} A, worst at {e(r['where'])}</figcaption></figure>")
    out.append("</div><div class=wrap style='margin-top:18px'><table><tr><th>Supply<th>Current<th>Worst drop<th>Allowed<th>Hottest track<th>Busiest via</tr>")
    for r in extra["supply"]:
        if "error" in r:
            out.append(f"<tr><td>{e(r['net'])}<td colspan=5 class=fail>{e(r['error'])}</tr>")
            continue
        t, v = r["track"], r["via"]
        out.append(f"<tr><td>{e(r['net'])}<td class=n>{r['amps']:.2f} A<td class=n>{r['drop'] * 1000:.1f} mV at {e(r['where'])}<td class=n>{(r['budget'] or .05) * 1000:.0f} mV<td class=n>"
                   + (f"{t[0]:.1f} K, {t[1]:.2f} A in {t[2][6]:.2f} mm" if t else "pours only") + "<td class=n>" + (f"{v[0]:.2f} A" if v else "none") + "</tr>")
    out.append("</table></div>")
    if extra["fast"]:
        out.append("<h2>Fast signals</h2><div class=wrap><table><tr><th>Net<th>Edge<th>Length<th>Acts as a line above<th>Longest gap in its plane<th>Vias</tr>" + "".join(
            f"<tr><td>{e(r['net'])}<td class=n>{r['edge']:g} ns<td class=n>{r['length']:.0f} mm<td class=n>{r['critical']:.0f} mm<td class=n>{r['gap']:.1f} mm<td class=n>{r['vias']}</tr>" for r in extra["fast"]) + "</table></div>")
        if extra["pairs"]:
            out.append("<div class=wrap style='margin-top:12px'><table><tr><th>Pair<th>From, to<th>Lengths<th>Skew<th>Not side by side</tr>" + "".join(
                f"<tr><td>{e(p['pair'])}<td>{e(p['where'])}<td class=n>{p['a']:.1f} / {p['b']:.1f} mm<td class=n>{p['skew']:.2f} mm, {p['ps']:.0f} ps<td class=n>{p['apart']:.0f} mm</tr>" for p in extra["pairs"]) + "</table></div>")
    if board.story:
        out.append("<h2>How it was laid out</h2><p>Drawn by the designer in <code>layout.py</code>, in this order.</p><div class=wrap><table><tr><th>Step<th>Why like this<th>Copper</tr>" + "".join(
            f"<tr><td>{e(q['title'])}<td>{e(q['why'])}<td class=n>{q['tracks']} tracks, {q['vias']} vias</tr>" for q in board.story) + "</table></div>")
    mcu = [(p, c) for c in board.choices if c.picked >= 0 for p in [board.parts[c.ref]] if len(p.sym.pins) >= 28]
    if mcu:
        out.append("<h2>Pin plan</h2><p>Chosen so that each interface leaves the chip on the side that faces its connector.</p><div class=wrap><table><tr><th>Signal<th>Pin<th>Function</tr>")
        for p, c in mcu:
            pads, _, labels = c.options[c.picked]
            name = {q.number: q.name for q in p.sym.pins}
            out += [f"<tr><td>{e(net)}<td class=n>{e(name[q])} ({p.ref}.{q})<td>{e(f)}</tr>" for net, q, f in zip(c.nets, pads, labels)]
        out.append("</table></div>")
    out.append("<h2>Why the tracks are this wide</h2><div class=wrap><table><tr><th>Class<th>Width<th>Neck at pads<th>Because</tr>")
    for c in board.routing["classes"].values():
        out.append(f"<tr><td>{e(c.name)}<td class=n>{c.width:g} mm" + (f", gap {c.gap:g} mm" if c.gap else "") + f"<td class=n>{c.neck:g} mm<td>" + "<br>".join(e(w) for w in c.why[:8]) + "</tr>")
    out.append("</table></div><h2>Every calculation</h2>")
    for t in board.groups:
        rows = [c for c in board.calcs if c.group == t]
        if rows:
            out.append(f"<details open><summary>{e(t)}</summary><div class=wrap><table><tr><th>Quantity<th>Result<th>Allowed<th>How<th>Limit from</tr>")
            for c in rows:
                lim = "" if c.verdict == "info" else ("≥ " + f"{c.lo:.4g}" if c.hi is None else "≤ " + f"{c.hi:.4g}" if c.lo is None else f"{c.lo:.4g} to {c.hi:.4g}")
                out.append(f"<tr><td>{e(c.title)}" + (f"<br><span class=soft>{e(c.why)}</span>" if c.why else "") + f"<td class='n {c.verdict}'>{c.value:.4g} {e(c.unit)}<td class=n>{lim}<td><code>{e(c.formula)}</code><td>{e(c.source)}</tr>")
            out.append("</table></div></details>")
    out.append("<h2>All checks</h2><details><summary>Show all " + str(len(checks)) + "</summary><div class=wrap><table><tr><th>Area<th>Check<th>Result<th>Measured<th>Limit</tr>" + "".join(
        f"<tr><td>{e(c.area)}<td>{e(c.name)}<td class={c.verdict}>{c.verdict}<td>{e(c.detail[:400])}<td>{e(c.limit)}</tr>" for c in checks) + "</table></div></details>")
    out.append("<h2>Parts</h2><div class=wrap><table><tr><th>Part<th>References<th>Order code<th>Fit on JLCPCB's footprint</tr>")
    from .fab import bom
    for code, ps in bom(board).items():
        m = lock.get(jlcpart.key(ps[0]))
        fit = f"turn {m['rot']}°, worst pad {m['worst']:.2f} mm, {e(m['kind'])}" + ("" if m["ok"] else " <span class=fail>check</span>") if m else "<span class=warn>not measured</span>"
        out.append(f"<tr><td>{e(ps[0].mpn or ps[0].value)}<td>{e(', '.join(p.ref for p in ps))}<td class=n>{e(ps[0].lcsc) or '<span class=fail>none</span>'}<td>{fit}</tr>")
    out.append("</table></div><p class=soft>Made by boardc. A calculation is only as good as its inputs, and nothing here replaces the first measurement on the bench.</p></main></html>")
    path.write_text(re.sub(r">\s+<", "><", "".join(out)), encoding="utf-8")
