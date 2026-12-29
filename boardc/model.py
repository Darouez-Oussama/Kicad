"""The board as data: parts, nets, currents, and every calculation that justified them."""
import re
import sys
from collections import OrderedDict
from dataclasses import dataclass, field

from . import library


class DesignError(Exception):
    """The description contradicts itself, or leaves something undecided."""


@dataclass
class Net:
    name: str
    kind: str = "signal"        # signal, power, ground, switch, clock, analog
    v: tuple = (0.0, 3.3)       # lowest and highest voltage in normal use or surge
    amps: float = 0.0           # worst continuous current through the trunk
    dT: float = 10.0            # allowed copper temperature rise, K
    drop: float = 0.0           # allowed voltage drop, V (0 = not budgeted)
    z0: float = 0.0
    zdiff: float = 0.0
    mate: str = ""              # the other half of a differential pair
    edge_ns: float = 0.0        # fastest edge, 0 = slow
    max_mm: float = 0.0
    layers: tuple = ()          # restrict routing, for example ("F.Cu",)
    source: tuple = ()          # (ref, pin name) that feeds a rail
    weight: float = 1.0         # placement importance
    cls: str = ""               # net class, filled by rules.py
    work: tuple = ()            # voltage range in normal use, when v includes surges
    fuse: float = 0.0           # rating of the fuse that protects this copper, A
    timing: str = ""            # the datasheet that max_mm comes from. Without one it is a rule of thumb, which the designer may set aside
    area: bool = False          # a short, heavy supply whose pins a wide track cannot reach: give it copper on the inner power layer

    def __str__(self):
        return self.name


@dataclass
class Near:
    """'my pin must sit within mm of that pin'. weight is relative to one millimetre of ordinary track.

    other may be "@NET": whichever pin of that part ends up carrying the net."""
    pin: str
    ref: str
    other: str
    mm: float = 2.5
    weight: float = 8.0
    why: str = ""


@dataclass
class Part:
    ref: str
    symbol: str
    value: str
    footprint: str
    pins: dict                       # pad number -> net name
    group: str = ""
    lcsc: str = ""
    mpn: str = ""
    maker: str = ""
    datasheet: str = ""
    assemble: str = "jlc"            # jlc, hand, none
    nc: dict = field(default_factory=dict)       # pad number -> reason
    draws: dict = field(default_factory=dict)    # net -> amps drawn from it
    watts: float = 0.0
    heatsink: bool = False           # its heat leaves through a bolted heatsink, not through the board
    near: list = field(default_factory=list)
    fixed: tuple = ()                # x, y, rotation
    edge: str = ""                   # N, E, S, W
    slide: tuple = ()                # wanted range along that edge, mm
    face: str = ""                   # footprint side where the cable enters: N, E, S, W
    side: str = "top"                # or "bottom"
    overhang: float = 0.0            # mm the body sticks out of the board
    gap: float = 0.0                 # extra clear ring for escape routing
    metal: tuple = ()                # x0, y0, x1, y1 of a grounded shell that rests on the board, footprint coordinates
    rots: tuple = (0, 90, 180, 270)
    labels: dict = field(default_factory=dict)   # pad number -> silkscreen text
    tol: float = 0.0
    note: str = ""                   # "Needs a ..." puts it on the shopping list of the order sheet
    says: str = ""                   # words printed beside it, for the hands that finish the board
    x: float = 0.0
    y: float = 0.0
    rot: float = 0.0
    seen: str = "memory"             # evidence for the order code, see parts.toml
    volts: float = 0.0               # capacitor rating
    isolates: tuple = ()             # [[pins], [pins]]: no current goes from one group to the other
    spare: tuple = ()                # pads of JLCPCB's footprint that ours leaves out, because the maker allows it

    @property
    def sym(self):
        return library.symbol(self.symbol, library_paths())

    @property
    def fp(self):
        return (library.flipped if self.side == "bottom" else library.footprint)(self.footprint, library_paths())

    @property
    def sides(self):
        """1 top, 2 bottom, 3 both: what goes through the board needs its place on either side."""
        return 3 if any(q.kind != "smd" and q.drill for q in self.fp.pads) else 2 if self.side == "bottom" else 1


@dataclass
class Calc:
    group: str
    title: str
    value: float
    unit: str
    lo: float
    hi: float
    formula: str
    source: str
    why: str = ""
    level: str = "fail"              # what a miss means: fail or warn
    rule: bool = False               # a rule of thumb, not a limit of a datasheet: b.overrule() may set it aside

    @property
    def ok(self):
        e = 1e-9 * max(1, abs(self.value))
        return (self.lo is None or self.value >= self.lo - e) and (self.hi is None or self.value <= self.hi + e)

    @property
    def verdict(self):
        return "info" if self.lo is None and self.hi is None else "pass" if self.ok else self.level


@dataclass
class Choice:
    """A wiring decision left to the placer: which pins carry these nets.

    options is a list of (pins, resources, label). Two choices may not use the same pin or resource."""
    ref: str
    nets: list
    options: list
    name: str
    picked: int = -1


_EXTRA = []


def library_paths():
    return tuple(_EXTRA)


def add_library(path):
    if str(path) not in _EXTRA:
        _EXTRA.append(str(path))


SI = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "M": 1e6}


def eng(x, unit=""):
    """4700 -> '4.7k'"""
    if x == 0:
        return f"0{unit}"
    for p, m in (("M", 1e6), ("k", 1e3), ("", 1), ("m", 1e-3), ("u", 1e-6), ("n", 1e-9), ("p", 1e-12)):
        if abs(x) >= m * 0.9999:
            return f"{x / m:.4g}{p}{unit}"
    return f"{x:.3g}{unit}"


def _block():
    """The function in boardc.blocks that is at work, so that a fault found in it can be traced to other boards."""
    f, name = sys._getframe(2), ""
    while f:
        if f.f_globals.get("__name__", "").startswith("boardc.blocks"):
            name = f.f_code.co_name
        f = f.f_back
    return name


STACK = ""                       # another stackup than board.py names, while a second quote is made
STILL_AIR = 11.0                 # W/m2K, convection and radiation of a level board


class Board:
    def __init__(self, name, size, stackup="JLC04161H-7628", title="", rev="A", ambient=(0, 40), corner=2.0,
                 holes="M3", company="", rise_limit=45.0, board_rise=15.0):
        from . import jlc
        self.name, self.size, self.title, self.rev = name, tuple(map(float, size)), title or name, rev
        self.stack = jlc.STACKUPS.get(STACK or stackup)
        if self.stack is None:
            raise DesignError(f"no stackup {stackup!r}. There are: " + ", ".join(jlc.STACKUPS))
        self.ambient, self.corner, self.company, self.rise_limit, self.board_rise = ambient, corner, company, rise_limit, board_rise
        self.parts, self.nets, self.groups = OrderedDict(), OrderedDict(), OrderedDict()
        self.calcs, self.choices, self.apart, self.silk, self.keepouts = [], [], [], [], []
        self.pours = []                  # extra copper areas: dict(net, layer, points)
        self.after_placement = []        # called once the pins are known
        self.accepted = []               # KiCad findings that are right to ignore, each with a reason
        self.plain = []                  # footprints whose body in the pictures is only a box
        self.homes = {}                  # part -> area of the floor plan
        self.guards = []                 # nets that end a short in time: dict(net, level, seconds)
        self.islands = []                # circuits that no wire joins to GND, each with its place: see islands.py
        self.hazards = []                # (what can hurt somebody, who released it, in their own words)
        self.warm = OrderedDict()        # state -> (watts per part where it differs from the part's worst case, why nobody stays in it)
        self.outside = []                # what the user will connect, from expect.toml: see needs.py
        self.bare = {}                   # net -> why it leaves the board without protection
        self.shares = []                 # (output nets, amps that they get together, why)
        self.sure = {}                   # output net -> (amps that it is sure to give, why)
        self.compared = []               # (job, part taken, {other part: why not}): see chose()
        self.measures = []               # what the designer expects to read, and with which levels: see habits.measured()
        self.excused = []                # situations that this board does not have to master, each with a reason for the user
        self.story = []                  # how a layout was drawn by hand, step by step: see pen.py
        self.ruled = []                  # rules of thumb that the designer set aside, each with a reason
        self.answers = {}                # (part, demand) -> how it is met, where only words can say it
        self._group, self._count = "", {}
        self.net("GND", kind="ground", v=(0, 0))
        self.accept("drc", "silk_over_copper", "", "ink on a pad: the Gerber export removes ink over every solder mask opening", optional=True)
        self.accept("erc", "pin_to_pin", "Open emitter and Power output", "the emitter of an optical sensor or an optocoupler on a supply or on ground, where it belongs", optional=True)
        if holes:
            self._mounting(holes)

    @property
    def layers(self):
        return self.stack.layers

    @property
    def grounds(self):
        """GND, and the ground of every part of the board that is kept apart from it."""
        return {n.name for n in self.nets.values() if n.kind == "ground"}

    # --- groups, nets ------------------------------------------------------
    def group(self, title, sheet=None):
        """Parts that follow belong to this functional block."""
        if title not in self.groups:
            self.groups[title] = {"sheet": sheet or title, "notes": [], "index": len(self.groups) + 1, "block": _block()}
        self._group = title
        return title

    def note(self, text):
        self.groups[self._group]["notes"].append(text)

    def net(self, name, **kw):
        name = str(name)
        n = self.nets.get(name)
        if n is None:
            n = self.nets[name] = Net(name)
            if name == "GND":
                n.kind = "ground"
        for k, v in kw.items():
            if not hasattr(n, k):
                raise DesignError(f"net {name}: no property {k!r}")
            setattr(n, k, v)
        return n

    def rail(self, name, v, amps, source=(), drop=None, dT=10.0):
        """A supply. v is (min, max). drop defaults to 2 % of the lowest voltage."""
        return self.net(name, kind="power", v=tuple(v), amps=amps, source=tuple(source), dT=dT,
                        drop=drop if drop is not None else 0.02 * v[0])

    def pair(self, p, n, zdiff=0.0, **kw):
        a, b = self.net(p, zdiff=zdiff, mate=str(n), **kw), self.net(n, zdiff=zdiff, mate=str(p), **kw)
        return a, b

    # --- the floor plan ---
    def floor(self, plan):
        """Where each part of the circuit lives: {"Power entry": (x0, y0, x1, y1)}, in mm from the top left corner. The name is the beginning of a block's title, or a reference.

        The designer decides the flow of the board: power in here, motors there, the processor between them. The placer works out the details inside."""
        for name, box in plan.items():
            hit = [p.ref for p in self.parts.values() if p.ref == name] or [p.ref for p in self.parts.values() if p.group.startswith(name) or name in p.group]
            if not hit:
                raise DesignError(f"floor plan: no block or part {name!r}. Blocks: " + ", ".join(self.groups))
            x0, y0, x1, y1 = box
            if not (0 <= x0 < x1 <= self.size[0] and 0 <= y0 < y1 <= self.size[1]):
                raise DesignError(f"floor plan: {name} {box} is not on the board")
            for ref in hit:
                self.homes[ref] = tuple(map(float, box))

    # --- parts -------------------------------------------------------------
    def _ref(self, prefix):
        if re.search(r"\d", prefix):
            return prefix
        g = self.groups[self._group]["index"] if self._group else 0
        k = (prefix, g)
        self._count[k] = self._count.get(k, 0) + 1
        return f"{prefix}{g * 100 + self._count[k]}"

    def part(self, ref, symbol, value, footprint=None, pins=None, nc=(), near=(), draws=None, labels=None, **kw):
        ref = self._ref(ref)
        if ref in self.parts:
            raise DesignError(f"{ref} is defined twice")
        sym = library.symbol(symbol, library_paths())
        fp = footprint or sym.props.get("Footprint")
        if not fp:
            raise DesignError(f"{ref}: {symbol} names no footprint, so give one")
        p = Part(ref, symbol, str(value), fp, {}, self._group, **kw)
        if p.side not in ("top", "bottom"):
            raise DesignError(f"{ref}: side is top or bottom, not {p.side!r}")
        if p.side == "bottom":                                       # seen from above, north and south of the footprint change places
            p.face = {"N": "S", "S": "N"}.get(p.face or "S", p.face)
            p.metal = (p.metal[0], -p.metal[3], p.metal[2], -p.metal[1]) if p.metal else ()
        # a symbol that is borrowed from another part with the same pins brings that part's datasheet: worse than none
        own = not p.mpn or p.mpn.upper().startswith(symbol.split(":")[1].upper().rstrip("X"))
        p.datasheet = p.datasheet or (sym.props.get("Datasheet", "") if own else f"https://www.lcsc.com/datasheet/{p.lcsc}.pdf" if p.lcsc else "")
        for key, net in (pins or {}).items():
            self.connect(p, key, net)
        for key in nc:
            why = nc[key] if isinstance(nc, dict) else "not used"
            for n in self.pin_numbers(p, key):
                if n in p.pins:
                    raise DesignError(f"{ref}.{n} is both connected and marked unused")
                p.nc[n] = why
        for net, amps in (draws or {}).items():
            p.draws[str(net)] = amps
        for item in ([near] if isinstance(near, Near) else near):
            p.near.append(item if isinstance(item, Near) else Near(*item))
        for key, text in (labels or {}).items():
            p.labels[self.pin_numbers(p, key)[0]] = text
        pads = {q.number for q in p.fp.pads if q.number}
        missing = {q.number for q in sym.pins} - pads
        if missing:
            raise DesignError(f"{ref}: footprint {fp} has no pad {sorted(missing)[:6]} that {symbol} needs")
        if p.edge and p.overhang >= 0:
            self.accept("drc", "silk_edge_clearance", f" of {ref} on", "printed outline of a connector that overhangs the edge: the fab cuts the ink, nothing else", optional=True)
        self.parts[ref] = p
        return p

    def choose(self, ref, nets, options, name):
        """Leave a wiring decision to the placer. options: (pads, resources, labels)."""
        nets = [self.net(n).name for n in nets]
        self.choices.append(Choice(ref, nets, options, name))

    @staticmethod
    def pin_numbers(p, key):
        key = str(key)
        hit = [q.number for q in p.sym.pins if q.name == key] or [q.number for q in p.sym.pins if q.number == key]
        if not hit:
            names = ", ".join(f"{q.number}={q.name}" for q in p.sym.pins)
            raise DesignError(f"{p.ref}: no pin {key!r} on {p.symbol}. It has {names[:900]}")
        return list(dict.fromkeys(hit))

    def connect(self, p, key, net):
        name = self.net(net).name
        for n in self.pin_numbers(p, key):
            if p.pins.get(n, name) != name:
                raise DesignError(f"{p.ref}.{n} is on both {p.pins[n]} and {name}")
            p.pins[n] = name

    def pin(self, p, key):
        return self.pin_numbers(p, key)[0]

    def on(self, net):
        """Every (part, pad number) of a net."""
        net = str(net)
        return [(p, n) for p in self.parts.values() for n, m in p.pins.items() if m == net]

    def _mounting(self, kind):
        d = {"M3": 3.2, "M2.5": 2.7, "M2": 2.2}[kind]
        lib = f"MountingHole:MountingHole_{d}mm_{kind}_Pad_Via" if kind != "M2" else "MountingHole:MountingHole_2.2mm_M2_Pad_Via"
        self.group("Mechanical")
        inset = {"M3": 4.0, "M2.5": 3.6, "M2": 3.0}[kind]
        w, h = self.size
        for x, y in ((inset, inset), (w - inset, inset), (inset, h - inset), (w - inset, h - inset)):
            self.part("H", "Mechanical:MountingHole_Pad", kind, lib, {"1": "GND"}, fixed=(x, y, 0), assemble="none")

    def accept(self, check, kind, match, why, optional=False):
        """Let one KiCad finding through. check: erc or drc. It must match something, or the gate complains (unless optional)."""
        if not why.strip():
            raise DesignError("an accepted finding needs a reason")
        self.accepted.append(dict(check=check, type=kind, match=match, why=why, optional=optional))

    # --- calculations --------------------------------------------------------
    def calc(self, title, value, unit="", lo=None, hi=None, formula="", source="", why="", level="fail", rule=False):
        """Record a number, what it may be, and where that limit comes from. Returns the number.

        rule=True: the limit is good practice and not a figure that a maker guarantees, so b.overrule() may set it aside."""
        self.calcs.append(Calc(self._group, title, float(value), unit, lo, hi, formula, source, why, level, rule))
        return value

    def guard(self, net, level, seconds, falls=False):
        """This net rises above level (or falls below it) when something is shorted, and switches it off within so many seconds. The bench watches it."""
        self.guards.append(dict(net=str(net), level=level, seconds=seconds, falls=falls))

    def together(self, nets, amps, why):
        """These outputs share a limit: whatever hangs on them may start at the same moment."""
        self.shares.append(([str(n) for n in nets], amps, why))

    def island(self, name, nets, box, gap, why):
        """A part of the board that is kept apart from the rest: its nets (one of each separate circuit), its place (left, top, right, bottom) up to the edge of the board, and how far
        everything else stays away. why: what the distance is for and who says that it is enough."""
        from . import islands
        islands.make(self, name, nets, box, gap, why)

    def hazard(self, what, released=""):
        """A part of the board that can hurt somebody. The order sheet stays closed until a qualified person has released it. released: their name and words, given by the user."""
        self.hazards.append((what, released))

    def heat(self, state, watts, ends=""):
        """A state in which the board stays long enough to get warm. watts: {part number or reference: W} where a part does not burn its worst case in it, because the worst
        cases of two parts may exclude each other. ends: why nobody stays in it. Then nothing may break, but the board may get warmer than in use."""
        known = {p.ref for p in self.parts.values()} | {p.mpn for p in self.parts.values()}
        strange = [k for k in watts if k not in known]
        if strange:
            raise DesignError(f"heat({state!r}): no part {', '.join(strange)}")
        self.warm[state] = (watts, ends)

    def burning(self, state=None):
        """{reference: watts into the board}, in this state, or every part at its worst."""
        w = self.warm[state][0] if state else {}
        return {p.ref: w.get(p.ref, w.get(p.mpn, p.watts)) * (0.05 if p.heatsink else 1.0) for p in self.parts.values()}

    def gives(self, net, amps, why):
        """The current that a limited output is sure to give, at the lowest corner of its datasheet. What starts there must not need more."""
        self.sure[str(net)] = (amps, why)

    def chose(self, job, part, over):
        """Which part does this job, and which others were looked at: b.chose("motor bridge", "DRV8871DDAR", {"L298N": "loses 2 V at 1 A", "DRV8833PWPR": "stands 10.8 V, the battery has 12.6"}).

        The library is small, so what is in it is seldom the best by chance. The comparison goes to the reviewer and onto the order sheet."""
        if not over or any(len(str(why).split()) < 3 for why in over.values()):
            raise DesignError(f"{job}: name at least one other part (`boardc find`), and say in a few words why not")
        if not any(part in (p.mpn, p.value) for p in self.parts.values()):
            raise DesignError(f"{job}: there is no {part} on this board")
        self.compared.append((job, part, dict(over)))

    def measure(self, name, at, between, when=None, through=False):
        """What a meter should show. at: a net, in volts, or with through=True a part, in mA. when: {"+12V": 12.6, "PUMP_ON": "high", "SOIL 1:OUT": 3.0}; every supply that is not
        named is at its lowest. The bench reads it, and a value that somebody mistyped shows."""
        if not name or not at or len(between) != 2 or not between[0] < between[1]:
            raise DesignError(f"measure {name!r}: it needs a name, a net or a part, and between = [lowest, highest]")
        self.measures.append(dict(name=name, **{"through" if through else "net": str(at)}, between=tuple(map(float, between)), when={str(k): v for k, v in (when or {}).items()}))

    def stands(self, net, how):
        """Why a wire that leaves the board may go straight to a processor pin, without a resistor or a clamp."""
        if len(how.split()) < 5:
            raise DesignError(f"say why {net} needs no protection, so that someone else can check it")
        self.bare[str(net)] = how

    def limit(self, case, why, what=""):
        """Say openly what the board cannot do: the situation (part of its name on the bench) and why. It is printed for the reviewer and for the user."""
        if len(why.split()) < 6:
            raise DesignError("a known limit needs a sentence that a user understands")
        self.excused.append(dict(case=case, what=what, why=why))

    def overrule(self, check, why):
        """Set a rule of thumb aside, for a reason. check: the beginning of its name, as the build prints it. The reason goes on the order sheet and to the reviewer.

        A finding of KiCad, a limit of a datasheet and a wish of the user cannot be set aside: there the build says so and stays closed."""
        if len(why.split()) < 6:
            raise DesignError(f"say in a sentence why {check!r} does not matter here, so that someone else can check it")
        self.ruled.append(dict(check=check, why=why, used=False))

    def set_aside(self, name, rule):
        """The reason why this check does not count, if the designer gave one and may give one."""
        hit = next((r for r in self.ruled if name.startswith(r["check"])), None)
        if hit and rule:
            hit["used"] = True
            return hit["why"]
        return ""

    def answer(self, part, demand, how):
        """Meet a demand of a part's card (cards.toml) that no check can see."""
        if len(how.split()) < 4:
            raise DesignError("say how the demand is met, so that someone else can check it")
        self.answers[part, demand] = how

    # --- consistency -----------------------------------------------------------
    def problems(self):
        out = []
        waiting = {c.ref for c in self.choices if c.picked < 0}      # pins still to be chosen by the placer
        for p in self.parts.values():
            if p.ref in waiting:
                continue
            open_ = [q for q in p.sym.pins if q.number not in p.pins and q.number not in p.nc and q.etype != "no_connect"]
            if open_:
                out.append(f"{p.ref} ({p.value}): undecided pins " + ", ".join(f"{q.number}={q.name}" for q in open_[:12]))
            for n in p.near:
                if n.ref not in self.parts:
                    out.append(f"{p.ref}: near unknown part {n.ref}")
        count = {}
        for p in self.parts.values():
            for n in set(p.pins.items()):
                count.setdefault(n[1], []).append(f"{p.ref}.{n[0]}")
        for c in self.choices:
            if c.picked < 0:
                for n in c.nets:
                    count.setdefault(n, []).append(c.ref)
        out += [f"net {n}: only one pin, {v[0]}" for n, v in count.items() if len(v) == 1]
        out += [f"net {n}: declared but nothing is connected" for n in self.nets if n not in count and n != "GND"]
        used = {}
        for p in self.parts.values():
            for net, a in p.draws.items():
                used[net] = used.get(net, 0) + a
        for net, a in used.items():
            n = self.nets.get(net)
            if n and n.kind == "power" and n.amps and a > n.amps * 1.0001:
                out.append(f"rail {net}: parts draw {a:.3g} A but it is sized for {n.amps:.3g} A")
        for s in self.warm or [None]:                            # what the copper cannot change: watts over area
            watts = sum(self.burning(s).values())
            rise = watts / (2 * STILL_AIR * self.size[0] * self.size[1] * 1e-6)
            if rise > self.board_rise and not (s and self.warm[s][1]):
                out.append(f"heat{', ' + s if s else ''}: {watts:.2f} W on {self.size[0]:g} x {self.size[1]:g} mm warm the board by {rise:.0f} K on average, and the calculations assume {self.board_rise:g} K. "
                           "Less loss, a larger board, or a higher board_rise= if every junction stands it. b.heat() says which worst cases exclude each other")
        out += [f"calculation failed: {c.title} = {c.value:.4g} {c.unit}, allowed {c.lo} to {c.hi}. {c.why}"
                for c in self.calcs if c.verdict == "fail" and not self.set_aside(c.title, c.rule)]
        return out
