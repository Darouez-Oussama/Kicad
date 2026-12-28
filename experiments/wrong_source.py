"""A source of 25 V pushed into an input that is made for 12 V: what the cut-off lets through before it acts, and what its transistor goes through.

    python3 experiments/wrong_source.py             # needs KiCad's ngspice

The gate of the first MOSFET is still empty at that moment, and the step pulls it with it. For about a microsecond the MOSFET may conduct, until the small transistor holds it off.
The table gives the worst of all corners: threshold, cable, capacitors behind it, with a live plug."""
import itertools
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from boardc import spice  # noqa: E402

CISS, CRSS, COSS, BREAK = 2060e-12, 295e-12, 370e-12, 30.0          # AOS AO4407A p. 1 and 2: 30 V, avalanche 26 A
ZENER = {"13 V": (12.35, 13.65, 6800), "15 V": (14.25, 15.75, 10000)}     # MDD BZT52 p. 3, and the resistor in series


def deck(volts, vth, henry, farad, vz, rs):
    fet = lambda n, d, g, s: [f"M{n} {d} {g} {s} {s} MP", f"Cgs{n} {s} {g} {CISS - CRSS:g}", f"Cgd{n} {d} {g} {CRSS:g}", f"Cds{n} {d} {s} {COSS - CRSS:g}", f"Db{n} {d} {s} DB"]
    return ["* wrong source", "Vs a 0 PWL(0 0 1u 0 1.05u 1)", f"Bs x 0 V=V(a)*{volts}", "R1 x y 0.1", f"L1 y f {henry:g}", "Cj f 0 20p",
            *fet(1, "m", "g", "f"), *fet(2, "m", "h", "o"), f".model MP PMOS(LEVEL=1 VTO={vth} KP=60 RD=0.007 RS=0.007)", f".model DB D(IS=1e-9 N=1.05 RS=0.01 BV={BREAK * 1.15} IBV=1e-3 TT=20n)",
            "Q1 g b f MQ", ".model MQ PNP(BF=100 IS=1.4e-14 VAF=20 TF=0.3n TR=30n CJE=10p CJC=8p)", "Rp f g 47k", "Rg g 0 22k", "Rb f b 4.7k", "Db b f DB", f"Rz b z {rs}", "Dz 0 z DZ",
            f".model DZ D(IS=1e-12 BV={vz} IBV=5m RS=10 CJO=120p)", "Rh h 0 10k", "Dh h o DH", ".model DH D(IS=1e-12 BV=12 IBV=5m)", f"Co o 0 {farad:g}", "Ro o 0 9.4k",
            "Bv volts 0 V=V(o)", "Rv volts 0 1k", "Bd drop 0 V=V(f)-V(m)", "Rd drop 0 1k", "Bi amps 0 V=-I(Vs2)", "Ri amps 0 1k", "Vs2 q 0 0", "Rq q 0 1k", ".tran 5n 60u 0 5n"]


def worst(volts, zener):
    """(highest voltage behind the MOSFETs, highest voltage across the first one)."""
    low, high, rs = ZENER[zener]
    out = spice.solve([deck(volts, vth, h, c, vz, rs) for vth, h, c, vz in itertools.product((-1.7, -3.0), (0.3e-6, 2e-6), (8e-6, 100e-6), (low, high))])
    bad = [r["error"] for r in out if "error" in r]
    if bad:
        raise RuntimeError(bad[0])
    return max(r["volts"] for r in out), max(r["drop"] for r in out)


if __name__ == "__main__":
    print("| Source | Zener | Behind the cut-off | Across the MOSFET |\n|---|---|---|---|")
    for volts, z in itertools.product((19.0, 25.2), ZENER):
        v, d = worst(volts, z)
        print(f"| {volts:g} V | {z} | {v:.1f} V | {d:.0f} V of {BREAK:g} V, avalanche 26 A |")
