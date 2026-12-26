"""The contract: what the board must be, stated apart from the drawing.

check() compares a Netlist (and optionally pad positions) with contract.toml and
returns a list of problems. It is pure, so mutate.py can call it thousands of times.
"""
import ast
import itertools
import math
import operator
import re
import tomllib
from pathlib import Path

from .kicad import GateError

SCHEMA = {
    "board": {"name", "derate", "ground"},
    "part": {"ref", "value", "footprint", "mpn", "datasheet", "pinout", "pins", "supply", "why"},
    "net": {"name", "pins", "why"},
    "nc": {"pins", "why"},
    "rail": {"net", "volts", "source_ma", "loads"},
    "decouple": {"pin", "cap", "max_mm"},
    "i2c": {"sda", "scl", "rail", "khz", "bus_pf", "devices"},
    "calc": {"name", "expr", "min", "max", "tol", "why"},
    "accept": {"check", "type", "match", "why"},
}
REQUIRED = {
    "part": {"ref", "value", "footprint"}, "net": {"name", "pins"}, "nc": {"pins", "why"},
    "rail": {"net", "volts", "source_ma", "loads"}, "decouple": {"pin", "cap", "max_mm"},
    "i2c": {"sda", "scl", "rail", "khz", "bus_pf", "devices"}, "calc": {"name", "expr", "min", "max"},
    "accept": {"check", "type", "match", "why"},
}


def load(path):
    path = Path(path)
    if not path.exists():
        raise GateError(f"no {path.name}. Write it from the datasheets, before the schematic: see docs/contract.md")
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise GateError(f"{path.name}: {e}") from None
    # A misspelt key would be a check that silently never runs.
    for table, entries in data.items():
        if table not in SCHEMA:
            raise GateError(f"{path.name}: unknown table [{table}]")
        for entry in [entries] if isinstance(entries, dict) else entries:
            if bad := set(entry) - SCHEMA[table]:
                raise GateError(f"{path.name}: unknown key {sorted(bad)} in [[{table}]]")
            if missing := REQUIRED.get(table, set()) - set(entry):
                raise GateError(f"{path.name}: [[{table}]] {entry} lacks {sorted(missing)}")
            if table in ("nc", "accept") and not entry["why"].strip():
                raise GateError(f"{path.name}: [[{table}]] needs a reason in 'why'")
    return data


# --- values -----------------------------------------------------------------

SI = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "m": 1e-3, "": 1.0, "R": 1.0, "r": 1.0,
      "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9}


def quantity(text):
    """'4k7', '4.7 kΩ', '100nF 50V', '0R1' -> float, or None if it does not start with a quantity."""
    s = re.sub(r"(\d)\s+(?=[pnuµμmkKMGRΩΩ])", r"\1", text.strip())
    s = re.sub(r"(?<=.)(ohms?|Ω|Ω|[FH])$", "", re.split(r"[\s/,]", s)[0])
    if m := re.fullmatch(r"(\d*\.?\d+)([pnuµμmRrkKMG]?)", s):
        return float(m[1]) * SI[m[2]]
    if m := re.fullmatch(r"(\d+)([pnuµμmRrkKMG])(\d+)", s):
        return float(f"{m[1]}.{m[3]}") * SI[m[2]]
    return None


def same_value(a, b):
    x, y = quantity(a), quantity(b)
    if x is None or y is None:
        return a.strip() == b.strip()
    # "100nF 50V" and "100nF 10V" are different parts.
    rating = lambda t: re.split(r"[\s/,]+", re.sub(r"(\d)\s+(?=[pnuµμmkKMGRΩΩ])", r"\1", t.strip()))[1:]
    return math.isclose(x, y, rel_tol=1e-6) and rating(a) == rating(b)


# --- arithmetic on component values ------------------------------------------

OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
       ast.Pow: operator.pow, ast.USub: operator.neg}


def evaluate(expr, values, volts):
    """R5 is the value of R5, V["+3V3"] is a rail voltage. Arithmetic only, no Python eval."""
    def go(n):
        if isinstance(n, ast.Expression):
            return go(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.Name) and n.id in values:
            return values[n.id]
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            return OPS[type(n.op)](go(n.left), go(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in OPS:
            return OPS[type(n.op)](go(n.operand))
        if isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name) and n.value.id == "V":
            if n.slice.value in volts:
                return volts[n.slice.value]
        raise ValueError(f"cannot evaluate {ast.unparse(n)!r}")
    return go(ast.parse(expr, mode="eval"))


def corners(expr, values, volts, tol):
    names = sorted({n.id for n in ast.walk(ast.parse(expr, mode="eval")) if isinstance(n, ast.Name)} & set(values))
    if len(names) > 10:
        raise ValueError("more than 10 components in one calc")
    for signs in itertools.product((1 - tol, 1 + tol) if tol else (1,), repeat=len(names)):
        yield evaluate(expr, {**values, **{n: values[n] * s for n, s in zip(names, signs)}}, volts)


# --- the check --------------------------------------------------------------

def is_connector(ref, netlist):
    """True when the symbol names its pins only Pin_1, Pin_2, ..."""
    names = [n for p, n in netlist.functions.items() if p.rsplit(".", 1)[0] == ref]
    return all(re.fullmatch(r"(Pin_\w+)?", n) for n in names)


def compare_pinout(ref, pins, netlist):
    """Datasheet pin names against the symbol's. 'VCC=+Vs' accepts a known difference in naming."""
    clean = lambda n: re.sub(r"[~{}\s]", "", n).upper()
    symbol = {p.rsplit(".", 1)[1]: n for p, n in netlist.functions.items() if p.rsplit(".", 1)[0] == ref}
    for number in sorted(set(symbol) ^ set(pins)):
        yield f"pinout {ref}.{number}: only in the {'symbol' if number in symbol else 'contract'}"
    for number in sorted(set(symbol) & set(pins)):
        if clean(pins[number].split("=")[-1]) != clean(symbol[number]):
            yield f"pinout {ref}.{number}: datasheet says {pins[number]!r}, symbol says {symbol[number]!r}"


def check(contract, netlist, pads=None):
    problems = []
    fail = problems.append
    pin_net = netlist.pin_net
    pin_count = {}
    for pin in pin_net:
        pin_count[pin.rsplit(".", 1)[0]] = pin_count.get(pin.rsplit(".", 1)[0], 0) + 1

    # Parts: every one on the drawing is expected, every expected one is drawn.
    declared = {}
    for p in contract.get("part", []):
        for ref in [p["ref"]] if isinstance(p["ref"], str) else p["ref"]:
            if ref in declared:
                fail(f"part {ref}: declared twice in the contract")
            declared[ref] = p
    for ref in sorted(set(netlist.parts) - set(declared)):
        fail(f"part {ref}: on the schematic but not in the contract")
    for ref, p in declared.items():
        got = netlist.parts.get(ref)
        if not got:
            fail(f"part {ref}: in the contract but not on the schematic")
            continue
        if not same_value(got.value, p["value"]):
            fail(f"part {ref}: value is {got.value!r}, contract says {p['value']!r}")
        if got.footprint != p["footprint"]:
            fail(f"part {ref}: footprint is {got.footprint!r}, contract says {p['footprint']!r}")
        if "mpn" in p and got.fields.get("MPN", "") != p["mpn"]:
            fail(f"part {ref}: MPN field is {got.fields.get('MPN', '')!r}, contract says {p['mpn']!r}")
        if pin_count.get(ref, 0) > 2 and not is_connector(ref, netlist):
            if not (p.get("datasheet") and p.get("pinout") and p.get("pins")):
                fail(f"part {ref}: no evidence. Give 'datasheet', 'pinout' (page or table) and 'pins' (number = name, "
                     "copied from the datasheet, not from the symbol)")
        if "pins" in p:
            problems += compare_pinout(ref, p["pins"], netlist)

    # Nets: exact membership. Every pin must be claimed once.
    claimed = {}
    for net in contract.get("net", []):
        want = set(net["pins"])
        for pin in want:
            if pin in claimed:
                fail(f"pin {pin}: claimed by both {claimed[pin]} and {net['name']}")
            claimed[pin] = net["name"]
        groups = {}
        for pin in want:
            groups.setdefault(pin_net.get(pin), set()).add(pin)
        if None in groups:
            fail(f"net {net['name']}: no such pin on the schematic: {', '.join(sorted(groups.pop(None)))}")
        if len(groups) > 1:
            fail(f"net {net['name']}: SPLIT into " + " | ".join(",".join(sorted(g)) for g in groups.values()))
        extra = set().union(*(netlist.nets[g] for g in groups)) - want if groups else set()
        if extra:
            fail(f"net {net['name']}: also connected to {', '.join(sorted(extra))}")
    for nc in contract.get("nc", []):
        for pin in nc["pins"]:
            claimed[pin] = "nc"
            if pin not in pin_net:
                fail(f"pin {pin}: listed as nc but not on the schematic")
            elif netlist.nets[pin_net[pin]] != {pin}:
                fail(f"pin {pin}: should be unconnected, is on {pin_net[pin]}")
    for pin in sorted(set(pin_net) - set(claimed)):
        fail(f"pin {pin} ({netlist.functions.get(pin) or '?'}): unclaimed. Put it in a [[net]] or give an [[nc]] reason")

    # A pin the symbol calls ground must be on a ground net.
    grounds = set(contract.get("board", {}).get("ground", ["GND"]))
    for pin, name in netlist.functions.items():
        if re.fullmatch(r"[ADP]?(GND|VSS)[AD]?", name.upper()) and claimed.get(pin) not in grounds:
            fail(f"pin {pin} ({name}): on {claimed.get(pin)}, which is not a ground net")

    # Rails: voltage in range at every declared supply pin, current within budget.
    rails = {r["net"]: r for r in contract.get("rail", [])}
    volts = {name: r["volts"] for name, r in rails.items()}
    derate = contract.get("board", {}).get("derate", 0.8)
    for name, r in rails.items():
        if name not in claimed.values():
            fail(f"rail {name}: no [[net]] of that name")
        total = sum(r["loads"].values())
        if total > r["source_ma"] * derate:
            fail(f"rail {name}: loads need {total:g} mA, more than {derate:.0%} of {r['source_ma']:g} mA")
    for ref, p in declared.items():
        if s := p.get("supply"):
            for pin in s["pins"]:
                net = claimed.get(f"{ref}.{pin}")
                if net not in rails:
                    fail(f"supply {ref}.{pin}: its net {net} is not a [[rail]]")
                elif not s["min"] <= volts[net] <= s["max"]:
                    fail(f"supply {ref}.{pin}: {volts[net]} V is outside {s['min']} to {s['max']} V")
                elif ref not in rails[net]["loads"]:
                    fail(f"rail {net}: {ref} is powered from it but has no current in 'loads'")

    # Decoupling: right net, and physically close.
    for d in contract.get("decouple", []):
        net = claimed.get(d["pin"])
        cap = [f"{d['cap']}.{n}" for n in ("1", "2")]
        near = [c for c in cap if claimed.get(c) == net]
        if not near:
            fail(f"decouple {d['pin']}: {d['cap']} is not on {net}")
        elif pads is not None:
            pairs = [math.dist(a, b) for a in pads.get(d["pin"], []) for b in pads.get(near[0], [])]
            if not pairs:
                fail(f"decouple {d['pin']}: {d['pin']} or {near[0]} has no pad on the board")
            elif min(pairs) > d["max_mm"]:
                fail(f"decouple {d['pin']}: {d['cap']} is {min(pairs):.1f} mm away, limit {d['max_mm']} mm")

    values = {ref: q for ref, p in netlist.parts.items() if (q := quantity(p.value)) is not None}

    # I2C: pull-up window from the I2C specification (NXP UM10204), address clashes.
    for bus in contract.get("i2c", []):
        rail = volts.get(bus["rail"])
        if rail is None:
            fail(f"i2c {bus['sda']}: {bus['rail']} is not a [[rail]]")
            continue
        rise = 1000e-9 if bus["khz"] <= 100 else 300e-9
        low, high = (rail - 0.4) / 3e-3, rise / (0.8473 * bus["bus_pf"] * 1e-12)
        for line in (bus["sda"], bus["scl"]):
            on_line = {p for p, n in claimed.items() if n == line}
            on_rail = {p.rsplit(".", 1)[0] for p, n in claimed.items() if n == bus["rail"]}
            pulls = [r for r in (p.rsplit(".", 1)[0] for p in on_line)
                     if r in on_rail and pin_count.get(r) == 2 and r in values]
            if not pulls or any(values[r] <= 0 for r in pulls):
                fail(f"i2c {line}: no usable pull-up to {bus['rail']}")
                continue
            total = 1 / sum(1 / values[r] for r in pulls)
            if not low <= total <= high:
                fail(f"i2c {line}: pull-up {total:.0f} Ω is outside {low:.0f} to {high:.0f} Ω "
                     f"at {rail} V, {bus['khz']} kHz, {bus['bus_pf']} pF")
        for pin, name in netlist.functions.items():
            if pin.rsplit(".", 1)[0] in bus["devices"]:
                for signal, line in (("SDA", bus["sda"]), ("SCL", bus["scl"])):
                    if signal in name.upper() and claimed.get(pin) != line:
                        fail(f"i2c {pin} ({name}): on {claimed.get(pin)}, expected {line}")
        seen = {}
        for who, address in bus["devices"].items():
            if not 0x08 <= address <= 0x77:
                fail(f"i2c {who}: 0x{address:02X} is not a usable 7-bit address")
            if address in seen:
                fail(f"i2c: {who} and {seen[address]} are both at 0x{address:02X}")
            seen[address] = who

    for c in contract.get("calc", []):
        try:
            got = list(corners(c["expr"], values, volts, c.get("tol", 0)))
        except (ValueError, ZeroDivisionError, SyntaxError) as e:
            fail(f"calc {c['name']}: {e}")
            continue
        if min(got) < c["min"] or max(got) > c["max"]:
            fail(f"calc {c['name']}: {min(got):.4g} to {max(got):.4g}, allowed {c['min']} to {c['max']}")
    return problems
