"""The circuit simulator that KiCad brings along (ngspice, as a shared library).

    solve(["* title", "V1 a 0 5", "R1 a b 1k", ...]) -> {"a": 5.0, "b": ..., "v1#branch": ...}

A circuit with a ".tran" line is followed through time instead, and every answer is the highest value reached.

It runs in a process of its own, because the library keeps one circuit at a time and leaves the process when it gives up."""
import ctypes
import ctypes.util
import json
import os
import subprocess
import sys
from pathlib import Path

NAMES = ("libngspice.so.0", "libngspice.so", "libngspice.0.dylib", "libngspice.dylib", "ngspice.dll", "libngspice-0.dll")


def find():
    """Path of the library: beside KiCad, or wherever the system keeps it."""
    from . import library
    told = os.environ.get("BOARDC_NGSPICE")
    if told:
        return told
    root = Path(library.share()).resolve()                       # .../share/kicad, or SharedSupport on a Mac
    for base in (root.parents[1], root.parents[0]):
        for sub in ("lib", "lib/x86_64-linux-gnu", "lib/aarch64-linux-gnu", "shared/lib", "bin", "PlugIns/sim", "Contents/PlugIns/sim"):
            for n in NAMES:
                if (base / sub / n).exists():
                    return str(base / sub / n)
    return ctypes.util.find_library("ngspice")


def solve(circuits, timeout=120):
    """Operating points of many circuits. Each answer is {node: volts, source#branch: amps}, or {"error": text}."""
    lib = find()
    if not lib:
        raise RuntimeError("ngspice was not found beside KiCad. Set BOARDC_NGSPICE to libngspice, or install KiCad with its simulator")
    p = subprocess.run([sys.executable, __file__, lib], input=json.dumps(circuits), capture_output=True, text=True, timeout=timeout)
    out = [json.loads(l) for l in p.stdout.splitlines() if l.startswith("{")]
    if len(out) != len(circuits):
        raise RuntimeError(f"ngspice stopped after {len(out)} of {len(circuits)} circuits: {(p.stderr or p.stdout)[-300:]}")
    return out


class _Vec(ctypes.Structure):
    _fields_ = [("name", ctypes.c_char_p), ("type", ctypes.c_int), ("flags", ctypes.c_short), ("real", ctypes.POINTER(ctypes.c_double)), ("comp", ctypes.c_void_p), ("length", ctypes.c_int)]


def _serve(path):
    """The inner process: circuits come in as JSON, one line of JSON goes out for each."""
    lib = ctypes.CDLL(path)
    said = []
    I, P, B = ctypes.c_int, ctypes.c_void_p, ctypes.c_bool
    kinds = [ctypes.CFUNCTYPE(I, ctypes.c_char_p, I, P), ctypes.CFUNCTYPE(I, ctypes.c_char_p, I, P), ctypes.CFUNCTYPE(I, I, B, B, I, P), ctypes.CFUNCTYPE(I, P, I, I, P),
             ctypes.CFUNCTYPE(I, P, I, P), ctypes.CFUNCTYPE(I, B, I, P)]
    hold = [kinds[0](lambda s, i, u: said.append(s.decode(errors="replace")) or 0), kinds[1](lambda s, i, u: 0), kinds[2](lambda s, now, quit_, i, u: 0), kinds[3](lambda *a: 0), kinds[4](lambda *a: 0), kinds[5](lambda *a: 0)]
    lib.ngSpice_Init(*hold, None)
    lib.ngSpice_AllVecs.restype = ctypes.POINTER(ctypes.c_char_p)
    lib.ngSpice_CurPlot.restype = ctypes.c_char_p
    lib.ngGet_Vec_Info.restype = ctypes.POINTER(_Vec)
    run = lambda text: lib.ngSpice_Command(text.encode())
    for lines in json.load(sys.stdin):
        said.clear()
        text = [*lines, ".end"]
        lib.ngSpice_Circ((ctypes.c_char_p * (len(text) + 1))(*[t.encode() for t in text], None))
        moving = any(t.lower().startswith(".tran") for t in lines)
        run("run" if moving else "op")
        plot, out = lib.ngSpice_CurPlot().decode(), {}
        if plot.startswith("tran" if moving else "op"):
            names, i = lib.ngSpice_AllVecs(plot.encode()), 0
            while names[i]:
                n = names[i].decode()
                v = lib.ngGet_Vec_Info(f"{plot}.{n}".encode())
                if v and v.contents.length:
                    out[n.lower()] = max(v.contents.real[k] for k in range(v.contents.length)) if moving else v.contents.real[0]
                i += 1
            run(f"destroy {plot}")
        bad = [s for s in said if any(w in s.lower() for w in ("error", "singular", "no convergence", "failed", "aborted"))]
        if not out or any("simulation(s) aborted" in s.lower() or "no convergence" in s.lower() for s in said):
            out = {"error": " ".join(bad)[-300:] or "no operating point"}
        run("remcirc")
        print(json.dumps(out), flush=True)


if __name__ == "__main__":
    _serve(sys.argv[1])
