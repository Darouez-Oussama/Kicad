"""A supply turned round while the capacitors of the board are still charged: what the input stage of the block `entry` goes through.

    python3 experiments/reversed_supply.py            # needs KiCad's ngspice

The table shows why no stronger MOSFET is needed but a resistor: below its threshold the MOSFET is off, and nothing happens at all."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from boardc import spice  # noqa: E402

BOARDS = {"12.6 V, 100 uF and 20 uF, 5 A fuse": dict(volts=12.6, bulk=100e-6, ceramic=20e-6, ohm=0.12), "14.5 V, 10 uF, 1 A fuse": dict(volts=14.5, bulk=1e-9, ceramic=10e-6, ohm=0.22)}


def deck(charged, volts, bulk, ceramic, ohm, vth=-1.7):
    """AO4407A (p. 1 and 2) with 10k at its gate and a 12 V zener, SMBJ15A behind it, 0.5 uH of leads."""
    return ["* reversed supply", f"Vb x 0 -{volts}", "S1 x y s 0 SW", "Vs s 0 PWL(0 0 200u 0 200.05u 5)", ".model SW SW(RON=0.005 ROFF=1e8 VT=2.5)", "L1 y z 0.5u", f"R1 z j {ohm}", "Vi j f 0",
            "M1 f g out out MP", f".model MP PMOS(LEVEL=1 VTO={vth} KP=60 RD=0.006 RS=0.006)", "Cgs out g 1.77n", "Cgd f g 0.295n", "D1 f out DB", ".model DB D(IS=1e-9 N=1.05 RS=0.01 BV=34 IBV=1e-3)",
            "Rg g 0 10k", "Dz g out DZ", ".model DZ D(IS=1e-14 N=1.1 RS=5 BV=12 IBV=1e-3)", "Dt 0 out DT", ".model DT D(IS=1e-9 N=1.2 RS=0.01 BV=17 IBV=1e-3)",
            f"Cb out q {bulk:g}", "Rq q 0 0.3", f"Cc out q2 {ceramic:g}", "Rq2 q2 0 0.003", f"Vp p 0 {charged}", "S2 p out s2 0 SW", "Vs2 s2 0 PWL(0 5 190u 5 190.05u 0)", "Rl out 0 10k",
            "Bi amps 0 V=-I(Vi)", "Ri amps 0 1k", "Bn low 0 V=-V(out)", "Rn low 0 1k", ".tran 20n 1200u 0 40n"]


def pulse(board, charged, vth=-1.7):
    """(highest current, lowest voltage of the supply behind the MOSFET)"""
    r, = spice.solve([deck(charged, vth=vth, **BOARDS[board])])
    if "error" in r:
        raise RuntimeError(r["error"])
    return max(0.0, r["amps"]), -r["low"]


if __name__ == "__main__":
    print("| Input | Still charged to | Peak, rated 60 A | Supply falls to, chips stand -0.3 V |\n|---|---|---|---|")
    for board, k in BOARDS.items():
        for charged in (k["volts"], 5.0, 3.0, 2.0, 1.2):
            amps, low = pulse(board, charged)
            print(f"| {board} | {charged:g} V | {amps:.0f} A | {low:.1f} V |")
