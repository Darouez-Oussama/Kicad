"""Contract logic. No KiCad needed: python3 -m unittest tests.test_contract"""
import copy
import tempfile
import unittest
from pathlib import Path

from pcbgate import contract, kicad
from pcbgate.kicad import GateError, Netlist, Part


def board():
    pin_nets = {"VIN": "U1.1 C1.1 R1.1 R2.1", "GND": "U1.2 C1.2", "SDA": "U1.3 R1.2", "SCL": "U1.4 R2.2", "x": "U1.5"}
    net = Netlist({"U1": Part("U1", "CHIP", "QFN"), "C1": Part("C1", "100nF", "0603"),
                   "R1": Part("R1", "4k7", "0603"), "R2": Part("R2", "4.7k", "0603")},
                  {n: set(p.split()) for n, p in pin_nets.items()},
                  {"U1.1": "VDD", "U1.2": "GND", "U1.3": "SDA", "U1.4": "SCL", "U1.5": "NC"})
    c = {"part": [{"ref": "U1", "value": "CHIP", "footprint": "QFN", "datasheet": "d", "pinout": "p. 4",
                   "pins": {"1": "VCC=VDD", "2": "GND", "3": "SDA", "4": "SCL", "5": "NC"},
                   "supply": {"pins": ["1"], "min": 3, "max": 3.6}},
                  {"ref": "C1", "value": "0.1uF", "footprint": "0603"},
                  {"ref": ["R1", "R2"], "value": "4.7 kΩ", "footprint": "0603"}],
         "net": [{"name": n, "pins": p.split()} for n, p in pin_nets.items() if n != "x"],
         "nc": [{"pins": ["U1.5"], "why": "datasheet says leave open"}],
         "rail": [{"net": "VIN", "volts": 3.3, "source_ma": 100, "loads": {"U1": 10}}],
         "decouple": [{"pin": "U1.1", "cap": "C1", "max_mm": 3}],
         "i2c": [{"sda": "SDA", "scl": "SCL", "rail": "VIN", "khz": 100, "bus_pf": 100, "devices": {"U1": 0x48}}],
         "calc": [{"name": "tau", "expr": "R1*C1*1e3", "min": 0.3, "max": 0.6, "tol": 0.1}]}
    return c, net


class Contract(unittest.TestCase):
    def fails(self, change, expected, pads=None):
        c, n = board()
        change(c, n)
        found = contract.check(c, n, pads)
        self.assertTrue(any(expected in p for p in found), found)

    def test_good_board_is_clean(self):
        self.assertEqual(contract.check(*board(), {"U1.1": [(0, 0)], "C1.1": [(0, 2)]}), [])

    def test_wiring(self):
        self.fails(lambda c, n: n.nets["GND"].add("R9.1"), "also connected")
        self.fails(lambda c, n: (n.nets["SDA"].remove("R1.2"), n.nets.update(y={"R1.2"})), "SPLIT")
        self.fails(lambda c, n: n.nets.update(z={"U1.6"}), "unclaimed")
        self.fails(lambda c, n: n.nets.update(x={"U1.5", "U1.6"}), "should be unconnected")
        self.fails(lambda c, n: n.parts.update(R9=Part("R9", "1k", "0603")), "not in the contract")

    def test_pinout_against_datasheet(self):
        self.fails(lambda c, n: n.functions.update({"U1.3": "SCL", "U1.4": "SDA"}), "datasheet says 'SDA'")
        self.fails(lambda c, n: c["part"][0].pop("pinout"), "no evidence")
        self.fails(lambda c, n: c["part"][0]["pins"].pop("5"), "only in the symbol")

    def test_engineering_rules(self):
        def both(ref, value):
            def change(c, n):
                n.parts[ref].value = value
                c["part"] = [p for p in c["part"] if ref not in p["ref"]] + [
                    {"ref": r, "value": n.parts[r].value, "footprint": "0603"} for r in ("R1", "R2") if ref in ("R1", "R2")]
            return change
        self.fails(both("R1", "47"), "pull-up 47")
        self.fails(both("R1", "100k"), "pull-up 100000")
        self.fails(lambda c, n: c["rail"][0].update(volts=5), "outside 3 to 3.6")
        self.fails(lambda c, n: c["rail"][0]["loads"].update(U1=90), "more than 80%")
        self.fails(lambda c, n: c["i2c"][0]["devices"].update(U2=0x48), "both at 0x48")
        self.fails(lambda c, n: c["calc"][0].update(max=0.5), "calc tau")
        self.fails(lambda c, n: None, "4.0 mm away", {"U1.1": [(0, 0)], "C1.1": [(0, 4)]})
        self.fails(lambda c, n: None, "no pad on the board", {"C1.1": [(0, 4)]})

    def test_calc_is_arithmetic_only(self):
        self.fails(lambda c, n: c["calc"][0].update(expr="__import__('os').getpid()"), "cannot evaluate")

    def test_quantities(self):
        for text, value in {"4k7": 4700, "4.7 kΩ": 4700, "0R1": 0.1, "100nF 50V": 1e-7, "22uH": 22e-6, "0": 0,
                            "10": 10, "LM75B": None, "DNP": None, "2N7002": None}.items():
            got = contract.quantity(text)
            self.assertTrue(got is None if value is None else abs(got - value) <= value * 1e-9, (text, got))
        self.assertFalse(contract.same_value("100nF 50V", "100nF 10V"))

    def test_misspelt_contract_is_refused(self):
        for text in ('[[nett]]\nname="a"', '[[net]]\nname="a"\npin=["U1.1"]', '[[nc]]\npins=["U1.1"]\nwhy=" "', "[[net]\n"):
            with tempfile.TemporaryDirectory() as d, self.assertRaises(GateError):
                path = Path(d, "contract.toml")
                path.write_text(text)
                contract.load(path)

    def test_unbalanced_rules_file(self):
        with self.assertRaises(GateError):
            kicad.sexpr("(version 1)(rule a (constraint clearance (min 1mm))")


if __name__ == "__main__":
    unittest.main()
