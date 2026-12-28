"""A cell plugged in the wrong way round while the capacitors of the board are still charged: what the battery MOSFET goes through in the first microseconds.

    python3 experiments/reversed_cell.py            # needs KiCad's ngspice

The MOSFET is on, held by the charge behind it, and nothing can know better before the current flows. So it has to survive the pulse, and the kick of the wires when it
opens. The table compares a small MOSFET with the one that the block `cell` uses, at the corners of their datasheets."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from boardc import spice  # noqa: E402

VOLTS, HENRY = 4.2, 0.15e-6                       # full cells, before and after; 20 cm of wire
OHM = 0.10 + 0.02                                 # cell, its protection circuit, wires and contacts at their lowest; the fuse, cold (Littelfuse 466 p. 1)
PARTS = {                                         # threshold and resistance corners, input and reverse capacitance, breakdown, pulsed amps, avalanche amps
    "AO3401A": dict(corners=((-0.9, 0.060), (-0.5, 0.045), (-1.3, 0.060)), cin=645e-12, crss=55e-12, bv=30, idm=27, ias=0),
    "AON7421": dict(corners=((-0.8, 0.007), (-0.5, 0.004), (-1.2, 0.009)), cin=4550e-12, crss=563e-12, bv=20, idm=200, ias=50)}


def deck(part, corner, usb):
    k, (vth, rds) = PARTS[part], corner
    rest = ["Vc c 0 4.2", "Rch c bat 10"] if usb else ["Csys sys 0 34u", "Rq2 bat sys 0.06"]                  # USB feeds the charger, or the charger joins BAT with the supply of the board
    return ["* reversed cell", f"Vb x 0 -{VOLTS}", "S1 x y s 0 SW", "Vs s 0 PWL(0 0 200u 0 200.05u 5)", ".model SW SW(RON=0.02 ROFF=1e8 VT=2.5)", f"L1 y z {HENRY:g}", f"R1 z j {OHM}", "Vi j f 0",
            "M1 f g bat bat MP", f".model MP PMOS(LEVEL=1 VTO={vth} KP={600 if rds < 0.02 else 60} RD={rds / 2} RS={rds / 2})", f"Cgs bat g {k['cin'] - k['crss']:g}", f"Cgd f g {k['crss']:g}",
            "D1 f bat DB", f".model DB D(IS=1e-9 N=1.05 RS=0.01 BV={k['bv'] * 1.15} IBV=1e-3)",                                  # body diode, breaks down a little above the rating
            "M2 g h 0 0 MN", ".model MN NMOS(LEVEL=1 VTO=1.05 KP=60)", "D2 0 g DB", "Rg g bat 1meg", "Rn f h 10k", "Cn h 0 0.6n", "Rw bat f 22k",
            "Cb bat q 4.7u", "Rc q 0 0.005", *rest, "Dc 0 bat DS", ".model DS D(IS=1e-7 N=1.05 RS=0.6)",
            f"Vp p 0 {VOLTS}", "S2 p bat s2 0 SW", "Vs2 s2 0 PWL(0 5 190u 5 190.05u 0)",                                     # the good cell, until 10 us before
            "Bi amps 0 V=-I(Vi)", "Ri amps 0 1k", "Bv volts 0 V=V(bat)-V(f)", "Rv volts 0 1k", "Bn low 0 V=-V(bat)", "Rl low 0 1k", ".tran 10n 1000u 0 20n"]


def worst(part):
    """The highest current and voltage of a part over both situations and all corners."""
    rows = [(usb, c) for usb in (True, False) for c in PARTS[part]["corners"]]
    out = spice.solve([deck(part, c, usb) for usb, c in rows])
    bad = [r["error"] for r in out if "error" in r]
    if bad:
        raise RuntimeError(bad[0])
    return max(r["amps"] for r in out), max(r["volts"] for r in out), -max(r["low"] for r in out)


if __name__ == "__main__":
    print("| MOSFET | Peak | Rated, pulsed | Kick | Rated | Avalanche rating | BAT stays above |\n|---|---|---|---|---|---|---|")
    for name, q in PARTS.items():
        a, v, low = worst(name)
        print(f"| {name} | {a:.1f} A | {q['idm']} A | {v:.0f} V | {q['bv']} V | {str(q['ias']) + ' A' if q['ias'] else 'none'} | {low:.2f} V |")
