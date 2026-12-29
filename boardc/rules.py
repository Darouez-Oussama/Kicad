"""The constraint compiler: from what a net carries to how it must be drawn, with the reason for each number."""
import math
from dataclasses import dataclass, field

from . import calc, field as fields
from .draw import tree
from .place import pad_xy

STEPS = (0.15, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.2, 1.5, 2.0, 2.5)


@dataclass
class NetClass:
    name: str
    width: float
    neck: float
    clearance: float
    via: float
    drill: float
    gap: float = 0.0
    zdiff: float = 0.0
    z0: float = 0.0
    why: list = field(default_factory=list)
    nets: list = field(default_factory=list)


def estimate(board, net):
    """Track length to expect, from the placement."""
    pts = [pad_xy(p, n)[0] for p, n in board.on(net)]
    return 1.2 * sum(math.dist(pts[i], pts[j]) for i, j in tree(pts)) if len(pts) > 1 else 0.0


def step_up(w):
    return next((s for s in STEPS if s >= w - 1e-6), STEPS[-1])


def compile_rules(board, planes=()):
    """Give every net a class. planes: nets that live on an inner layer, whose tracks are only short taps."""
    lim, stack = board.stack.limits, board.stack
    thin = max(0.15, lim["track"])
    clr = max(0.15, lim["clearance"])
    classes = {}
    h, er = stack.reference("F.Cu")
    controlled = len(stack.layers) > 2 and stack.oz == 1

    def put(net, name, why, **kw):
        base = dict(width=thin, neck=min(kw.get("width", thin), max(0.2, thin)), clearance=clr, via=lim["via"], drill=lim["drill"])
        base.update(kw)
        c = classes.setdefault(name, NetClass(name, **base))
        if why not in c.why:
            c.why.append(why)
        c.nets.append(net.name)
        net.cls = name

    for net in board.nets.values():
        if not board.on(net.name):
            continue
        length = estimate(board, net.name)
        if net.kind == "ground":
            put(net, "GND", "Short taps into the plane.", width=0.3)
        elif net.amps and net.kind in ("power", "switch"):
            t = stack.copper[0].um / 1000
            heat = calc.track_width(net.amps, net.dT, t)
            drop = calc.RHO * 1.2 * length * net.amps / (t * net.drop) if net.drop and net.name not in planes else 0
            blow = calc.track_width(1.5 * net.fuse, 100, t) if net.fuse else 0       # the fuse must open before the copper does
            want = max(heat, drop, blow, 0.3)
            w = step_up(want)
            why = (f"{net.name}: {net.amps:g} A needs {heat:.2f} mm for a {net.dT:g} K rise (IPC-2221)"
                   + (f", {drop:.2f} mm for {net.drop * 1000:.0f} mV over {length:.0f} mm" if drop else "") + (f", {blow:.2f} mm to outlast the {net.fuse:g} A fuse" if blow else "") + f" -> {w:g} mm")
            if want > STEPS[-1]:
                why += " plus a pour"
            put(net, f"Power_{w:g}mm", why, width=w)
        elif net.zdiff and net.mate:
            geo = fields.pair_for(net.zdiff, h, stack.copper[0].um / 1000, er, track=lim["track"], space=lim["clearance"], mask=stack.mask_mm,
                                  mask_er=stack.mask_er) if controlled else None
            reach = calc.critical_mm(net.edge_ns or 4)
            if geo and net.zdiff <= 105:
                put(net, f"Pair_{net.zdiff:g}R", f"{net.zdiff:g} ohm differential over {h:g} mm of {stack.copper[0].material} (field solver)", width=geo[0], neck=thin, gap=geo[1], zdiff=net.zdiff)
            else:
                put(net, "Pair_short", f"{net.name}: edges of {net.edge_ns:g} ns tolerate {reach:.0f} mm without impedance control; {length:.0f} mm expected. Kept together, not controlled.",
                    width=0.2, gap=0.2)
        elif net.z0 and controlled and net.edge_ns and length > calc.critical_mm(net.edge_ns):
            w = round(fields.width_for(net.z0, h, stack.copper[0].um / 1000, er, mask=stack.mask_mm, mask_er=stack.mask_er) or 0.2, 2)
            put(net, f"Z{net.z0:g}", f"{net.name}: {length:.0f} mm is longer than {calc.critical_mm(net.edge_ns):.0f} mm for {net.edge_ns:g} ns edges, so {net.z0:g} ohm", width=w, neck=thin, z0=net.z0)
        elif net.kind in ("power", "switch"):
            put(net, "Power_0.3mm", f"{net.name}: small current", width=0.3)
        elif net.kind == "analog":
            put(net, "Analog", "Quiet signals, ordinary width.", width=0.2)
        else:
            put(net, "Signal", f"Logic signals. {thin:g} mm carries {calc.track_amps(thin):.1f} A and passes between 0.5 mm pins.", width=thin)
    return classes
