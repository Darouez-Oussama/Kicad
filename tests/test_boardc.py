"""The compiler's own promises, on a small board and on synthetic copper with a known answer."""
import contextlib
import io
import json
import math
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

from boardc import calc, expect, jlcpart, physics, place, planes, route, rules
from boardc.blocks import C, R, add, at
from boardc.mcu import Mcu
from boardc.model import Board, DesignError, Near
from boardc.sexp import Q, dump, parse


def small(**kw):
    b = Board("t", size=(40, 30), stackup=kw.pop("stackup", "JLC2-1.6"), holes=None, **kw)
    b.group("g")
    return b


class Sexp(unittest.TestCase):
    def test_round_trip(self):
        t = '(a "x \\"y\\" \\\\ z" (b 1 -2.5 yes) "")'
        self.assertEqual(parse(dump(parse(t))), parse(t))
        self.assertIsInstance(parse(t)[1], Q)


class Model(unittest.TestCase):
    def test_every_pin_needs_a_decision(self):
        b = small()
        b.part("U1", "Interface_CAN_LIN:SN65HVD230", "x", pins={"VCC": "+3V3", "GND": "GND"})
        self.assertTrue(any("undecided pins" in p for p in b.problems()))

    def test_failed_calculation_stops_the_board(self):
        b = small()
        b.calc("too hot", 143, "C", None, 125)
        self.assertTrue(any("too hot" in p for p in b.problems()))

    def test_wrong_pin_name_is_refused(self):
        b = small()
        with self.assertRaises(DesignError):
            b.part("U1", "Interface_CAN_LIN:SN65HVD230", "x", pins={"VDD": "+3V3"})

    def test_overloaded_rail(self):
        b = small()
        b.rail("+5V", (4.9, 5.1), 0.1)
        b.part("U1", "Interface_CAN_LIN:SN65HVD230", "x", pins={"VCC": "+5V", "GND": "GND"}, draws={"+5V": 0.2})
        self.assertTrue(any("sized for" in p for p in b.problems()))

    def test_capacitor_rating(self):
        b = small()
        b.rail("V", (9, 60), 0.1)
        with self.assertRaises(DesignError):
            C(b, "22u", "V")


class PinPlan(unittest.TestCase):
    def board(self):
        b = small()
        u = b.part("U1", "MCU_ST_STM32G4:STM32G431CBTx", "x", pins={"VDD": "+3V3", "VSS": "GND", "VBAT": "+3V3", "VDDA": "+3V3", "VSSA": "GND", "VREF+": "+3V3"}, fixed=(20, 15, 0))
        return b, Mcu(b, u)

    def test_encoder_needs_one_timer_with_an_encoder_interface(self):
        b, m = self.board()
        m.encoder("e", "A", "B")
        for pads, res, labels in b.choices[0].options:
            timers = {f.split("_")[0] for f in labels}
            self.assertEqual(len(timers), 1)
            self.assertIn(int(timers.pop()[3:]), (1, 2, 3, 4, 5, 8, 20))
            self.assertEqual({f.split("_")[1] for f in labels}, {"CH1", "CH2"})

    def test_two_functions_never_share_a_pin_or_timer(self):
        b, m = self.board()
        for i in range(3):
            m.encoder(f"e{i}", f"A{i}", f"B{i}")
            for s in "AB":
                R(b, "1k", f"{s}{i}", "GND")
        m.pwm("pwm", ["P1", "P2"])
        R(b, "1k", "P1", "GND"), R(b, "1k", "P2", "GND")
        place.solve(b, seconds=1, seeds=2, log=lambda s: None)
        pads = [p for c in b.choices for p in c.options[c.picked][0]]
        timers = [r for c in b.choices for r in c.options[c.picked][1]]
        self.assertEqual(len(pads), len(set(pads)))
        self.assertEqual(len(timers), len(set(timers)))

    def test_impossible_request_is_refused(self):
        b, m = self.board()
        with self.assertRaises(DesignError):
            m.need("RMII", {"X": "ETH_REF_CLK"})


class Placement(unittest.TestCase):
    def test_pins_leave_on_the_side_of_their_connector(self):
        """Two headers left and right of a chip with free pins: every signal must come from the near side."""
        b = small()
        u = b.part("U1", "MCU_ST_STM32G4:STM32G431CBTx", "x", pins={"VDD": "+3V3", "VSS": "GND", "VBAT": "+3V3", "VDDA": "+3V3", "VSSA": "GND", "VREF+": "+3V3"}, fixed=(20, 15, 0))
        m = Mcu(b, u)
        for ref, x in (("J1", 3), ("J2", 37)):
            b.part(ref, "Connector_Generic:Conn_01x06", "h", "Connector_PinHeader_2.54mm:PinHeader_1x06_P2.54mm_Vertical", {str(i): f"{ref}_{i}" for i in range(1, 7)}, fixed=(x, 9, 0))
            m.io(*[f"{ref}_{i}" for i in range(1, 7)])
        info = place.solve(b, seconds=2, seeds=4, log=lambda s: None)[0]["info"]
        for c in b.choices:
            x, _ = place.pad_xy(u, c.options[c.picked][0][0])[0]
            self.assertLess(x, 20.1) if c.nets[0].startswith("J1") else self.assertGreater(x, 19.9)
        self.assertEqual(info["crossings"], 0)

    def test_capacitor_lands_beside_its_pin(self):
        b = small()
        u = b.part("U1", "Interface_CAN_LIN:SN65HVD230", "x", pins={"VCC": "+3V3", "GND": "GND"}, fixed=(20, 15, 0))
        C(b, "100n", "+3V3", near=at(u, "3", 2.5))
        place.solve(b, seconds=1, seeds=2, log=lambda s: None)
        self.assertLess(place.near_report(b)[0][2], 3.0)
        self.assertEqual(place.overlaps(b), [])

    def test_too_small_a_board_is_refused(self):
        b = Board("t", size=(12, 10), stackup="JLC2-1.6", holes=None)
        b.group("g")
        for i in range(12):
            R(b, "1k", f"N{i}", "GND", size="2512")
            R(b, "1k", f"N{i}", "GND", size="2512")
        with self.assertRaises(DesignError):
            place.solve(b, seconds=1, seeds=1, log=lambda s: None)


class Routing(unittest.TestCase):
    def test_crossed_signals_are_routed_without_conflict(self):
        b = small()
        for ref, x, order in (("J1", 5, range(1, 7)), ("J2", 35, range(6, 0, -1))):      # mirrored on purpose
            b.part(ref, "Connector_Generic:Conn_01x06", "h", "Connector_PinHeader_2.54mm:PinHeader_1x06_P2.54mm_Vertical", {str(p): f"N{n}" for p, n in zip(range(1, 7), order)}, fixed=(x, 9, 0))
        for p in b.parts.values():
            p.x, p.y, p.rot = p.fixed
        classes = rules.compile_rules(b)
        r = route.Router(b, classes, {})
        self.assertEqual(r.run_all(log=lambda s: None), 0)
        tracks, vias = r.result()
        for i, a in enumerate(tracks):                        # independent clearance check
            for c in tracks[i + 1:]:
                if a.net != c.net and a.layer == c.layer:
                    self.assertGreaterEqual(route._seg_gap(a.x0, a.y0, a.x1, a.y1, c.x0, c.y0, c.x1, c.y1) - (a.w + c.w) / 2, 0.127)

    def test_width_follows_current(self):
        b = small()
        b.net("HOT", kind="power", v=(0, 12), amps=3, dT=10)
        R(b, "1k", "HOT", "GND"), R(b, "1k", "HOT", "GND")
        c = rules.compile_rules(b)[b.nets["HOT"].cls]
        self.assertGreaterEqual(c.width, calc.track_width(3, 10))


class Areas(unittest.TestCase):
    def test_outline_of_a_raster(self):
        m = np.zeros((20, 20), bool)
        m[5:10, 5:15] = True
        rings = planes.outlines(m)
        self.assertEqual(len(rings), 1)
        self.assertAlmostEqual(planes.area(rings[0]), 5 * 10 * planes.G ** 2)


class Copper:
    """Hand-made copper with an exact answer."""

    def __init__(self, tracks=(), vias=(), pads=(), fills=()):
        self.layers, self.t, self.z, self.size = ["F.Cu", "B.Cu"], {"F.Cu": 0.035, "B.Cu": 0.035}, {"F.Cu": 0, "B.Cu": 1.6}, (60, 40)
        self.tracks, self.vias, self.fills = {"N": list(tracks)}, {"N": list(vias)}, {"N": list(fills)}
        self.pads = {"N": [dict(ref=r, num="1", x=x, y=y, w=1, h=1, a=0, layers=[l], drill=False) for r, x, y, l in pads]}
    raster, inside = physics.Copper.raster, staticmethod(physics.Copper.inside)


class Physics(unittest.TestCase):
    def test_straight_track(self):
        cu = Copper(tracks=[("F.Cu", 5, 5, 45, 5, 0.5)], pads=[("A", 5, 5, "F.Cu"), ("B", 45, 5, "F.Cu")])
        r = physics.solve_net(cu, "N", ("A", {"1"}), {("B", "1"): 2.0}, temp=20)
        self.assertAlmostEqual(r["drops"]["B", "1"], 2.0 * calc.track_ohm(40, 0.5, temp=20), places=5)

    def test_two_paths_share_the_current(self):
        cu = Copper(tracks=[("F.Cu", 5, 5, 45, 5, 0.5), ("F.Cu", 5, 5, 5, 15, 0.5), ("F.Cu", 5, 15, 45, 15, 0.5), ("F.Cu", 45, 15, 45, 5, 0.5)], pads=[("A", 5, 5, "F.Cu"), ("B", 45, 5, "F.Cu")])
        r = physics.solve_net(cu, "N", ("A", {"1"}), {("B", "1"): 1.0}, temp=20)
        a, b = calc.track_ohm(40, .5, temp=20), calc.track_ohm(60, .5, temp=20)
        self.assertAlmostEqual(r["drops"]["B", "1"], a * b / (a + b), places=5)

    def test_via_in_series(self):
        cu = Copper(tracks=[("F.Cu", 5, 5, 25, 5, 0.5), ("B.Cu", 25, 5, 45, 5, 0.5)], vias=[(25, 5, 0.6, 0.3)], pads=[("A", 5, 5, "F.Cu"), ("B", 45, 5, "B.Cu")])
        r = physics.solve_net(cu, "N", ("A", {"1"}), {("B", "1"): 1.0}, temp=20)
        self.assertAlmostEqual(r["drops"]["B", "1"], calc.track_ohm(40, .5, temp=20) + calc.via_ohm(0.3, 1.6, 20), places=5)
        self.assertAlmostEqual(r["vias"][0][0], 1.0, places=5)

    def test_pour_is_half_a_milliohm_per_square(self):
        cu = Copper(pads=[("A", 6, 20, "F.Cu"), ("B", 44, 20, "F.Cu")], fills=[("F.Cu", [(5, 15), (45, 15), (45, 25), (5, 25)])])
        r = physics.solve_net(cu, "N", ("A", {"1"}), {("B", "1"): 1.0}, temp=20)
        squares = r["drops"]["B", "1"] / (calc.RHO / 0.035)
        self.assertTrue(3.8 < squares < 6.0, squares)            # 38 mm x 10 mm plus the crowding at two small pads

    def test_open_circuit_is_an_error_not_a_pass(self):
        cu = Copper(tracks=[("F.Cu", 5, 5, 20, 5, 0.5)], pads=[("A", 5, 5, "F.Cu"), ("B", 45, 5, "F.Cu")])
        self.assertIn("error", physics.solve_net(cu, "N", ("A", {"1"}), {("B", "1"): 1.0}))

    def test_cooling_fin(self):
        """Uniform copper and heat everywhere: the average rise is P / (2 h A), whatever the spreading."""
        b = small()
        p = R(b, "1k", "A", "B")
        p.x, p.y, p.watts = 20, 15, 1.0
        cu = Copper()
        cu.size = (40, 30)
        T, _ = physics.heat(b, cu)
        self.assertAlmostEqual(T.mean(), 1 / (2 * 11 * 0.04 * 0.03), delta=0.5)


class Witness(unittest.TestCase):
    """JLCPCB's record against KiCad's footprint. The records here are drawn by hand, not copied."""

    def record(self, pads, names=()):
        shape = [f"PAD~RECT~{x / .254}~{y / .254}~2~2~1~~{n}~0" for n, x, y in pads]
        sym = [f"P~show~0~{n}~0~0~0~g^^0~0^^M^^1~0~0~0~{name}~start" for n, name in names]
        return {"packageDetail": {"title": "x", "dataStr": {"head": {"x": 0, "y": 0}, "shape": shape}}, "dataStr": {"head": {"c_para": {}}, "shape": sym}}

    def test_rotation_is_measured(self):
        fp = "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm"
        from boardc import library
        own = [(p.number, p.x, p.y) for p in library.footprint(fp).pads]
        turned = [(n, *jlcpart.spin(x, y, 90)) for n, x, y in own]
        m = jlcpart.measure(self.record(turned), fp, {}, False)
        self.assertEqual((m["rot"], m["ok"]), (270, True))

    def test_wrong_package_is_found(self):
        pads = [(str(i), i * 0.65, 0) for i in range(1, 9)]
        self.assertFalse(jlcpart.measure(self.record(pads), "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", {}, False)["ok"])

    def test_led_with_reversed_numbers(self):
        """JLCPCB often numbers the anode 1. Position alone would mount the LED backwards."""
        rec = self.record([("1", -0.8, 0), ("2", 0.8, 0)], [("1", "A"), ("2", "K")])
        m = jlcpart.measure(rec, "LED_SMD:LED_0603_1608Metric", {"1": "K", "2": "A"}, True)
        self.assertEqual(m["rot"], 180)


class Expect(unittest.TestCase):
    class Netlist:
        def __init__(self, nets):
            self.nets = nets
            self.pin_net = {p: n for n, ps in nets.items() for p in ps}

    def setUp(self):
        self.b = small()
        self.b.part("J1", "Connector_Generic:Conn_01x02", "ENC", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical", {"1": "A_IN", "2": "B_IN"}, labels={"1": "A", "2": "B"})
        R(self.b, "1k", "A_IN", "A"), R(self.b, "1k", "B_IN", "B")
        u = self.b.part("U1", "MCU_ST_STM32G4:STM32G431CBTx", "MCU", pins={"PA0": "A", "PA1": "B"})
        self.good = {n: {f"{p.ref}.{k}" for p, k in self.b.on(n)} for n in ("A_IN", "B_IN", "A", "B")}
        self.data = {"path": [{"name": "a", "from": "ENC:A", "to": "MCU:TIM2_CH1"}]}

    def test_walks_through_resistors(self):
        self.assertTrue(expect.check(self.b, self.Netlist(self.good), self.data)[0][1])

    def test_crossed_wires_are_found(self):
        bad = {**self.good, "A": {"R102.2", "U1." + self.b.pin(self.b.parts["U1"], "PA0")}, "B": {"R101.2", "U1." + self.b.pin(self.b.parts["U1"], "PA1")}}
        self.assertFalse(expect.check(self.b, self.Netlist(bad), self.data)[0][1])


if __name__ == "__main__":
    unittest.main()
