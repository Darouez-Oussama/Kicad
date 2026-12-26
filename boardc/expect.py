"""End-to-end tests of the wiring, written from the request and not from the design.

expect.toml says things like "pin A of the left encoder connector reaches a timer channel 1 of the MCU". The check walks KiCad's
netlist from pin to pin, through resistors, fuses, buffers and ESD arrays, so a crossed wire anywhere on the way is found."""
import re
import tomllib

from .library import symbol
from .model import DesignError, library_paths

SCHEMA = {"path": {"name", "from", "to", "why"}, "same": {"name", "of", "pattern", "why"}, "volts": {"name", "pin", "net", "why"}, "never": {"name", "from", "to", "why"}}


def load(path):
    if not path.exists():
        return None
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    for table, rows in data.items():
        if table not in SCHEMA:
            raise DesignError(f"{path.name}: unknown table [[{table}]]")
        for r in rows:
            bad = set(r) - SCHEMA[table]
            if bad:
                raise DesignError(f"{path.name}: unknown key {sorted(bad)} in [[{table}]]")
    return data


def matches(want, name):
    """want may use * for any text, ? for a number, and [12] for a choice. Everything else is literal, also the + of D+."""
    pattern = "".join(r"\w+" if t == "*" else r"\d+" if t == "?" else t if t.startswith("[") else re.escape(t) for t in re.findall(r"\[[^\]]+\]|.", want))
    return re.fullmatch(pattern, name)


def _through(ref, sym, pins):
    """Pin pairs a signal passes: {pin: [pins]}."""
    out = {}

    def join(a, b, both=True):
        out.setdefault(a, []).append(b)
        if both:
            out.setdefault(b, []).append(a)
    kind = re.match(r"[A-Z]+", ref)[0]
    live = [q for q in sym.pins if q.number in pins]
    if kind in ("R", "L", "F", "FB") and len(live) == 2:
        join(live[0].number, live[1].number)
    if "USBLC6" in sym.lib_id:
        join("1", "6"), join("3", "4")
    if re.search(r"74\w*(14|04|125|17)$", sym.lib_id):
        for u in range(1, sym.units + 1):
            i = [q for q in sym.pins if q.unit == u and q.etype == "input"]
            o = [q for q in sym.pins if q.unit == u and q.etype in ("output", "tri_state")]
            if i and o:
                join(i[0].number, o[0].number, both=False), join(o[0].number, i[0].number, both=False)
    return out


class Wiring:
    def __init__(self, board, netlist):
        """Symbols come from the schematic KiCad exported, function names from the libraries and from the pin plan."""
        self.nl, self.pin_net, self.b = netlist, netlist.pin_net, board
        self.syms = {r: symbol(p.symbol, library_paths()) for r, p in board.parts.items()}
        self.by_value = {}
        for r, p in board.parts.items():
            self.by_value.setdefault(p.value, []).append(r)
        self.chosen = {}                                  # what the pin plan uses a pin for, out of all it could do
        for c in board.choices:
            if getattr(c, "picked", None) is not None:
                pads, _, labels = c.options[c.picked]
                self.chosen.update({f"{c.ref}.{q}": f for q, f in zip(pads, labels)})

    def find(self, spec):
        """'LEFT ENC:A' -> ['J1801.2']: a part by reference or value, a pin by number, printed label, or name."""
        who, _, pin = spec.rpartition(":")
        refs = [who] if who in self.b.parts else self.by_value.get(who, [])
        if len(refs) != 1:
            raise DesignError(f"expect.toml: {who!r} names {len(refs)} parts")
        p = self.b.parts[refs[0]]
        hit = [n for n, t in p.labels.items() if t == pin] or [q.number for q in self.syms[p.ref].pins if pin in (q.number, q.name)]
        if not hit:
            raise DesignError(f"expect.toml: {p.ref} has no pin {pin!r}")
        return [f"{p.ref}.{h}" for h in hit]

    def reach(self, start, limit=8):
        """Every pin a signal can get to, with the number of parts it passed. Rails end the walk."""
        seen, todo = {start: 0}, [(start, 0)]
        while todo:
            pin, d = todo.pop(0)
            net = self.pin_net.get(pin)
            if net is None or d > limit:
                continue
            members = self.nl.nets[net]
            if len(members) > 9:                      # a rail
                continue
            for q in members:
                if q in seen:
                    continue
                seen[q] = d
                ref, num = q.rsplit(".", 1)
                for m in _through(ref, self.syms[ref], self.b.parts[ref].pins).get(num, []):
                    k = f"{ref}.{m}"
                    if k not in seen:
                        seen[k] = d + 1
                        todo.append((k, d + 1))
        return seen

    def functions(self, pin):
        from .mcu import functions
        ref, num = pin.rsplit(".", 1)
        s = self.syms[ref]
        q = next(q for q in s.pins if q.number == num)
        can = functions(s.lib_id, q)
        return [q.name, self.chosen[pin]] if self.chosen.get(pin) in can else [q.name, *can]


def check(board, netlist, data):
    """A list of (name, ok, detail)."""
    w, out, found = Wiring(board, netlist), [], {}
    for r in data.get("path", []) + [{**n, "never": True} for n in data.get("never", [])]:
        ends = [q for s in w.find(r["from"]) for q in w.reach(s)]
        who, _, want = r["to"].partition(":")
        refs = [who] if who in board.parts else w.by_value.get(who, [])
        hit = []
        for q in ends:
            ref = q.rsplit(".", 1)[0]
            if ref in refs:
                for f in w.functions(q):
                    if matches(want, f):
                        hit.append((q, f))
        ok = bool(hit) != bool(r.get("never"))
        found[r["name"]] = hit
        out.append((r["name"], ok, f"{r['from']} -> " + (", ".join(list(dict.fromkeys(f"{q} ({f})" for q, f in hit))[:3]) or f"nothing on {who} that can be {want}")))
    for r in data.get("same", []):                    # several paths must end on one peripheral
        keys = [{re.match(r["pattern"], f)[1] for _, f in found.get(n, []) if re.match(r["pattern"], f)} for n in r["of"]]
        common = set.intersection(*keys) if keys else set()
        out.append((r["name"], bool(common), " and ".join(r["of"]) + f" share {', '.join(sorted(common)) or 'nothing'}"))
    for r in data.get("volts", []):
        pins = w.find(r["pin"])
        ok = all(w.pin_net.get(p) == r["net"] for p in pins)
        out.append((r["name"], ok, f"{r['pin']} is on {', '.join(sorted({str(w.pin_net.get(p)) for p in pins}))}"))
    return out
