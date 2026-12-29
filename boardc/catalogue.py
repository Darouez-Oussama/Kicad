"""The parts blocks may use, with their evidence. See parts.toml."""
import functools
import re
import tomllib
from pathlib import Path

from .model import DesignError

_FILES = [Path(__file__).with_name("parts.toml")]


@functools.lru_cache(None)
def table():
    out = {}
    for f in (f for f in _FILES if f.exists()):           # the folder of a board that was read earlier may be gone
        for k, v in tomllib.loads(f.read_text(encoding="utf-8")).items():
            if re.fullmatch(r"[RC]\d{4}", k) and k in out:         # more values of a size, not a new shelf
                old = out[k]
                v = {**old, **v, **{t: {**old.get(t, {}), **v.get(t, {})} for t in ("volts", "seen") if t in old or t in v}}
            out[k] = v
    return out


@functools.lru_cache(None)
def shipped():
    """The parts that come with this tool."""
    return set(tomllib.loads(_FILES[0].read_text(encoding="utf-8")))


def add_file(path):
    """A project may bring its own parts.toml; later files win."""
    if Path(path) not in _FILES:
        _FILES.append(Path(path))
    table.cache_clear()


def part(key):
    t = table()
    if key not in t or "symbol" not in t[key]:
        raise DesignError(f"no part {key!r} in the catalogue. Add it to parts.toml beside board.py, with its evidence")
    return {"mpn": key, **t[key]}


def chip(kind, size, value):
    """(order code, rated volts, evidence) of a chip resistor or capacitor."""
    t = table().get(kind + size, {})
    code = t.get(value, "")
    said = t.get("seen", {}).get("jlc", [])
    return code, t.get("volts", {}).get(value, 0), "jlc" if value in said else "memory" if code else "none"
