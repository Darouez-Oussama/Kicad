#!/usr/bin/env python3
"""How many wiring and value mistakes does KiCad's own ERC notice?

Draws every mutant of the example schematic as a real .kicad_sch and runs
kicad-cli ERC on it at full severity. The PCB is left out: a board updated from
a wrong schematic matches it, so parity and DRC have nothing to object to.

    python3 experiments/erc_catch_rate.py      (two to three minutes on 4 cores)
"""
import importlib.util
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pcbgate import contract, kicad, mutate  # noqa: E402

EXAMPLE = ROOT / "examples" / "i2c-sensor"
WRONG = "Resistor_SMD:R_2512_6332Metric"


def generator(folder):
    spec = importlib.util.spec_from_file_location("gen", EXAMPLE / "generate.py")
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    gen.HERE = Path(folder)
    return gen


def erc_objects(mutant):
    """True if ERC reports anything at all, None for a mutant this script cannot draw."""
    with tempfile.TemporaryDirectory() as tmp:
        gen = generator(tmp)
        nets = mutant.pin_net
        parts = {}
        for ref, (lib, value, fp, x, y, pins) in gen.PARTS.items():
            if ref.startswith("#"):
                parts[ref] = (lib, value, fp, x, y, pins)
            elif ref in mutant.parts:
                p = mutant.parts[ref]
                # Mutants carry a made-up name. Use a real footprint that is wrong, or ERC has it easy.
                fp = WRONG if p.footprint != fp else fp
                parts[ref] = (lib, p.value, fp, x, y, {n: nets[f"{ref}.{n}"].lstrip("/") for n in pins})
        merged = {n.lstrip("/") for n in mutant.nets}
        for ref in ("#FLG01", "#FLG02"):   # a flag follows its net into a short
            net = next(iter(parts[ref][5].values()))
            if net not in merged:
                target = next(n for n, pins in mutant.nets.items() if ("J1.1" if net == "+3V3" else "J1.2") in pins)
                parts[ref] = (*parts[ref][:5], {"1": target.lstrip("/")})
        gen.PARTS = parts
        gen.write_project()
        gen.write_schematic(upgrade=False)
        found, _ = kicad.erc(kicad.Project(Path(tmp), gen.NAME))
        return bool(found)


def main():
    project = kicad.Project.find(EXAMPLE)
    with project.scratch() as copy:
        netlist = kicad.read_netlist(copy)
    intent = contract.load(EXAMPLE / "contract.toml")
    assert not erc_objects(netlist), "the unbroken schematic must be clean, or the numbers mean nothing"
    cases = list(mutate.mutants(netlist))
    with ThreadPoolExecutor(4) as pool:
        by_erc = list(pool.map(lambda c: erc_objects(c[2]), cases))
    total, erc, ours = Counter(), Counter(), Counter()
    for (kind, _, mutant), hit in zip(cases, by_erc):
        for key in (kind, "all"):
            total[key] += 1
            erc[key] += hit
            ours[key] += bool(contract.check(intent, mutant))
    print(f"{'mistake':<18}{'KiCad ERC':>12}{'contract':>12}")
    for kind in [k for k in total if k != "all"] + ["all"]:
        print(f"{kind:<18}{erc[kind]:>6}/{total[kind]:<5}{ours[kind]:>6}/{total[kind]:<5}")


if __name__ == "__main__":
    main()
