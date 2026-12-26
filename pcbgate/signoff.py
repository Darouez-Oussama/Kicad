"""Checks only a person can make, tied to the exact design they looked at.

A signature stores a hash of what was signed. Change the design and it lapses.
"""
import datetime
import hashlib
import json
import sys

from .kicad import GateError
from .contract import is_connector

BOARD = {
    "schematic": "I read every schematic sheet, not just the reports.",
    "footprints": "I printed the board 1:1 and held the real parts on it, or compared each new footprint with its datasheet drawing.",
    "connectors": "I checked pin 1, mating side and cable order of every connector against the real cable or module.",
    "layout": "I looked at every copper layer and the 3D view: polarity marks, mounting holes, height, antenna keep-outs.",
    "bringup": "bringup.md says how the first board is powered, measured and flashed, and the test points for that exist.",
}


def _hash(*parts):
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()[:16]


def required(project, contract, netlist):
    """name -> (question, hash of what is being signed)"""
    design = [f.read_bytes().hex() for f in sorted(project.root.rglob("*.kicad_sch")) if "-backups" not in str(f)]
    whole = _hash(project.file("pcb").read_bytes().hex(), *design)
    items = {name: (question, whole) for name, question in BOARD.items()}
    for p in contract.get("part", []):
        for ref in [p["ref"]] if isinstance(p["ref"], str) else p["ref"]:
            pins = sorted((pin, name) for pin, name in netlist.functions.items() if pin.rsplit(".", 1)[0] == ref)
            if len(pins) > 2 and not is_connector(ref, netlist):
                items[f"pinout:{ref}"] = (
                    f"I opened {p.get('datasheet', '(no datasheet)')}, {p.get('pinout', '(no page)')}, and compared every pin "
                    f"number of {ref} for the package {p['footprint']}.",
                    _hash(json.dumps(pins), json.dumps(p, sort_keys=True, default=str)))
    return items


def _read(project):
    path = project.root / "signoff.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def pending(project, contract, netlist):
    have = _read(project)
    return {name: q + (" (signed before, but the design has changed)" if name in have else "")
            for name, (q, h) in required(project, contract, netlist).items() if have.get(name, {}).get("hash") != h}


def sign(project, contract, netlist, item):
    items = required(project, contract, netlist)
    if item not in items:
        raise GateError(f"no sign-off called {item!r}. Choose from: {', '.join(items)}")
    if not sys.stdin.isatty():
        raise GateError("sign-offs are made by a person at a terminal, not by a script or an AI agent")
    question, digest = items[item]
    print(question)
    name = input("If that is true, type your name (or just Enter to stop): ").strip()
    if not name:
        raise GateError("not signed")
    record = _read(project)
    record[item] = {"by": name, "on": datetime.date.today().isoformat(), "hash": digest}
    (project.root / "signoff.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
