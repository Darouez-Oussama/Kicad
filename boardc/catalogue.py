"""The parts blocks may use, with their evidence. See parts.toml."""
import functools
import tomllib
from pathlib import Path

from .model import DesignError

_FILES = [Path(__file__).with_name("parts.toml")]


@functools.lru_cache(None)
def table():
    out = {}
    for f in _FILES:
        out.update(tomllib.loads(f.read_text(encoding="utf-8")))
    return out


def add_file(path):
    """A project may bring its own parts.toml; later files win."""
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
    return code, t.get("volts", {}).get(value, 0), "jlc" if value in t.get("seen", {}).get("jlc", []) else "memory" if code else "none"
