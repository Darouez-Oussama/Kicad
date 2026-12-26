#!/usr/bin/env python3
"""Which broken projects does kicad-cli pass with exit code 0?

Plants one fault at a time in a copy of the example board and runs KiCad's own
ERC and DRC at the strictest settings the command line offers. Rerun it when
KiCad is upgraded: a row may have been fixed, and then docs/silent-failures.md
should say so.

Needs a Python that can import pcbnew. Takes well under a minute.
"""
import json
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "i2c-sensor"
N = "i2c-sensor"
STRICT = ("--severity-all", "--exit-code-violations", "--format", "json")

# J1 pins 3 and 4 really exchanged, in the schematic and in copper.
CROSSED = [('"3": "SDA", "4": "SCL", "5"', '"3": "SCL", "4": "SDA", "5"'),
           ('("SDA", "F.Cu", .25, (105, 100.08), (121', '("SDA", "F.Cu", .25, (105, 102.62), (107.54, 100.08), (121'),
           ('("SCL", "F.Cu", .25, (105, 102.62), (120.5', '("SCL", "B.Cu", .25, (105, 100.08), (107, 102.08), (107, 102.62)),\n    ("SCL", "F.Cu", .25, (107, 102.62), (120.5'),
           ('VIAS = [', 'VIAS = [("SCL", 107, 102.62), ')]


def regenerate(folder, edits):
    path = folder / "generate.py"
    text = path.read_text()
    for old, new in edits:
        assert old in text, old
        text = text.replace(old, new)
    path.write_text(text)
    subprocess.run([sys.executable, str(path)], check=True, capture_output=True)


def rules(text):
    return lambda d: (d / f"{N}.kicad_dru").write_text("(version 1)\n" + text)


def project(change):
    def apply(d):
        path = d / f"{N}.kicad_pro"
        data = json.loads(path.read_text())
        change(data["board"]["design_settings"])
        path.write_text(json.dumps(data))
    return apply


def wide(d):
    d["rules"]["min_track_width"] = 0.4


def silenced(d):
    wide(d)
    d["rule_severities"] = {"track_width": "ignore"}


HV = '(rule hv (constraint clearance (min 50mm)))\n'
FAULTS = [
    ("nothing (must pass)", lambda d: None),
    ("control: impossible 50 mm clearance rule (must fail)", rules(HV)),
    ("control: 0.4 mm minimum track (must fail)", project(wide)),
    ("SDA and SCL crossed at the connector, drawn and routed", lambda d: regenerate(d, CROSSED)),
    ("47 ohm I2C pull-up", lambda d: regenerate(d, [('"R1": ("Device:R", "4.7k"', '"R1": ("Device:R", "47"')])),
    ("50 mm rule, plus a typo in another rule", rules("(rule other (constraint clearence (min 1mm)))\n" + HV)),
    ("50 mm rule with an unknown property in its condition", rules(HV.replace("(rule hv", "(rule hv (condition \"A.NetClas == 'X'\")"))),
    ("50 mm rule with a missing bracket", rules(HV.rstrip()[:-1])),
    ("0.4 mm minimum track, project file missing", lambda d: (project(wide)(d), (d / f"{N}.kicad_pro").unlink())),
    ("0.4 mm minimum track, check set to ignore", project(silenced)),
    ("schematic file missing (parity requested)", lambda d: (d / f"{N}.kicad_sch").unlink()),
]


def attempt(fault):
    name, plant = fault
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp, "board")
        shutil.copytree(EXAMPLE, folder, ignore=shutil.ignore_patterns("fab", "__pycache__"))
        plant(folder)
        codes = []
        sch, pcb = folder / f"{N}.kicad_sch", folder / f"{N}.kicad_pcb"
        for cmd in (["sch", "erc", *STRICT, "-o", f"{tmp}/e", sch],
                    ["pcb", "drc", "--schematic-parity", "--refill-zones", *STRICT, "-o", f"{tmp}/d", pcb]):
            codes.append("-" if not Path(cmd[-1]).exists() else
                         subprocess.run(["kicad-cli", *map(str, cmd)], capture_output=True).returncode)
        return name, codes


def main():
    print("kicad-cli", subprocess.run(["kicad-cli", "version"], capture_output=True, text=True).stdout.strip())
    print(f"{'planted fault':<58}{'ERC':>4}{'DRC+parity':>12}")
    with ThreadPoolExecutor(3) as pool:
        for name, (erc, drc) in pool.map(attempt, FAULTS):
            print(f"{name:<58}{erc:>4}{drc:>12}")


if __name__ == "__main__":
    main()
