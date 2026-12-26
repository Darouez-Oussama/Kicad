"""Numbers checked against exact solutions or published examples, not against our own output."""
import math
import unittest

from boardc import calc, field


class Field(unittest.TestCase):
    def test_stripline_against_exact_solution(self):
        # Cohn's conformal solution for a thin centred strip: Z0 = 30 pi / sqrt(er) * K(k') / K(k), k = tanh(pi w / 2b)
        def K(k):
            a, b = 1.0, math.sqrt(1 - k * k)
            for _ in range(40):
                a, b = (a + b) / 2, math.sqrt(a * b)
            return math.pi / (2 * a)
        w, b, er = 0.3, 0.8, 4.4
        k = 1 / math.cosh(math.pi * w / (2 * b))
        exact = 30 * math.pi / math.sqrt(er) * K(k) / K(math.sqrt(1 - k * k))
        got, eff = field.line(w, b / 2 - 0.0005, t=0.001, er=er, top=b / 2 + 0.0005)
        self.assertAlmostEqual(got / exact, 1, delta=0.03)
        self.assertAlmostEqual(eff, er, delta=0.01)

    def test_microstrip_against_hammerstad_jensen(self):
        def hj(w, h, er):
            u = w / h
            f = 6 + (2 * math.pi - 6) * math.exp(-((30.666 / u) ** 0.7528))
            z = 60 * math.log(f / u + math.sqrt(1 + (2 / u) ** 2))
            a = 1 + math.log((u ** 4 + (u / 52) ** 2) / (u ** 4 + 0.432)) / 49 + math.log(1 + (u / 18.1) ** 3) / 18.7
            b = 0.564 * ((er - 0.9) / (er + 3)) ** 0.053
            e = (er + 1) / 2 + (er - 1) / 2 * (1 + 10 / u) ** (-a * b)
            return z / math.sqrt(e)
        for w in (0.15, 0.35, 0.8):
            got = field.line(w, 0.2104, t=0.002, er=4.4, mask=0)[0]
            self.assertAlmostEqual(got / hj(w, 0.2104, 4.4), 1, delta=0.03)

    def test_known_jlc_geometry(self):
        # JLCPCB's calculator gives about 0.35 mm for 50 ohm on 7628 prepreg.
        self.assertAlmostEqual(field.width_for(50, 0.2104, er=4.4), 0.35, delta=0.03)


class Copper(unittest.TestCase):
    def test_ipc2221(self):
        self.assertAlmostEqual(calc.track_width(1.0, 10), 0.30, delta=0.01)      # the familiar 12 mil per amp
        self.assertAlmostEqual(calc.track_amps(calc.track_width(3.3, 20), 20), 3.3, places=6)
        self.assertAlmostEqual(calc.track_width(1.0, 10, inner=True) / calc.track_width(1.0, 10), 2.6, delta=0.02)

    def test_resistance(self):
        self.assertAlmostEqual(calc.track_ohm(1, 1, temp=20) * 1000, 0.4926, places=3)   # half a milliohm per square

    def test_onderdonk(self):
        # by hand: 10 mil x 1.378 mil = 17.54 circular mils; sqrt(log10(1 + 1058/259) / 33) = 0.1463
        self.assertAlmostEqual(calc.fuse_amps(0.254, 1.0, 0.035, 25), 17.54 * 0.1463, delta=0.01)

    def test_via(self):
        self.assertAlmostEqual(calc.via_ohm(0.3, 1.6, 20) * 1000, 1.53, delta=0.02)
        self.assertEqual(calc.vias_for(0.01, 0.3), 1)


class Parts(unittest.TestCase):
    def test_divider(self):
        top, bot = calc.divider(3.3, 0.8, 100e3)
        self.assertAlmostEqual(3.3 * bot / (top + bot), 0.8, delta=0.004)

    def test_i2c_window(self):
        lo, hi = calc.i2c_pullup(3.3, 200, 400)
        self.assertAlmostEqual(lo, 967, delta=1)
        self.assertAlmostEqual(hi, 1770, delta=1)

    def test_crystal(self):
        self.assertEqual(calc.crystal_caps(20, 5), 30)
        self.assertAlmostEqual(calc.crystal_gm(8e6, 80, 7, 10), 0.23, delta=0.01)   # about ST AN2867's worked example

    def test_critical_length(self):
        self.assertAlmostEqual(calc.critical_mm(1.0, 3.2), 27.9, delta=0.1)


if __name__ == "__main__":
    unittest.main()
