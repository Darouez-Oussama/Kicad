"""What a board could not be before: two sides, two grounds, a hundred volts, a motor with three phases, and lines drawn by hand in KiCad."""
import math
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from boardc import Board, bench, build, catalogue, fab, hand, islands, jlc, jlcpart, learn, library, pen, physics, place, planes, route, stage
from boardc.blocks import C, R, add, entry, wide
from boardc.model import DesignError

HERE = Path(__file__).resolve().parents[1]
BOARDS = HERE / "tests/boards"


def said(b):
    r = bench.run(b)
    return "\n".join(b.problems() + ([] if r.ok else r.lines()))


def part(b, name, nth=0):
    return [p for p in b.parts.values() if name in (p.mpn, p.value)][nth]


class Bottom(unittest.TestCase):
    def test_a_part_on_the_bottom_is_mirrored(self):
        top, down = library.footprint("Package_TO_SOT_SMD:SOT-23"), library.flipped("Package_TO_SOT_SMD:SOT-23")
        for a, z in zip(top.pads, down.pads):
            self.assertEqual((a.number, a.x, -a.y), (z.number, z.x, z.y))
            if a.kind == "smd":
                self.assertIn("B.Cu", z.layers)
                self.assertNotIn("F.Cu", z.layers)

    def test_two_parts_may_share_a_place_on_two_sides(self):
        for side, clash in (("top", True), ("bottom", False)):
            b = Board("two", size=(40, 30), stackup="JLC04161H-7628", title="t", ambient=(0, 40))
            b.group("g", "s")
            b.rail("+3V3", (3.2, 3.4), 0.1)
            R(b, "10k", "+3V3", "GND")
            b.part("R", "Device:R", "10k", "Resistor_SMD:R_0603_1608Metric", {"1": "+3V3", "2": "GND"}, side=side)
            for p in b.parts.values():
                p.x, p.y, p.rot = 20.0, 15.0, 0.0
            self.assertEqual(any("R" in t.split(" and ")[0] for t in place.overlaps(b)), clash, side)

    def test_the_placement_file_turns_what_is_below(self):
        """JLCPCB looks at the bottom from above, through the board: the angle is mirrored and half a turn further."""
        source = Path(fab.__file__).read_text(encoding="utf-8")
        self.assertIn("180 -", source)
        b = build.load(BOARDS / "line-follower")
        self.assertEqual({p.side for p in b.parts.values() if p.mpn == "QRE1113GR"}, {"bottom"})
        self.assertEqual(said(b), "")


class Islands(unittest.TestCase):
    def setUp(self):
        self.b = build.load(BOARDS / "field-io")

    def test_the_whole_board(self):
        self.assertEqual(said(self.b), "")
        where = islands.where(self.b)
        self.assertEqual((where["GND_F"], where["FA1"], where["OUT1_A"], where.get("GND", 0), where.get("+3V3", 0)), (1, 1, 2, 0, 0))

    def test_a_wire_across_the_gap_is_no_isolation(self):
        for damage, word in ((lambda b: R(b, "10k", "GND_F", "GND"), "GND"), (lambda b: C(b, "100n", "FA1", "+3V3"), "FA1")):
            b = build.load(BOARDS / "field-io")
            b.group("Own", "Inputs")
            damage(b)
            self.assertTrue(islands.problems(b), word)

    def test_each_part_stays_on_its_side(self):
        b = self.b
        d = next(p for p in b.parts.values() if p.mpn == "1N4148W" and "GND_F" in p.pins.values())
        for p in b.parts.values():
            p.x, p.y, p.rot = 60.0, 40.0, 0.0
        d.x = 10.0
        self.assertFalse(any(d.ref in t for t in islands.astray(b)))
        d.x = 60.0
        self.assertTrue(any(d.ref in t for t in islands.astray(b)))

    def test_mistakes_with_optocouplers_and_relays(self):
        def lamp_without_resistor(b): next(p for p in b.parts.values() if p.value == "4.7k" and "FA1" in p.pins.values()).value = "47"
        def no_pull_up(b): del b.parts[next(p.ref for p in b.parts.values() if p.value == "10k" and "IN_A1" in p.pins.values())]
        def coil_straight_on_the_chip(b): b.parts[part(b, "ULN2003ADR").ref].pins["16"] = "GND"
        for damage in (lamp_without_resistor, no_pull_up, coil_straight_on_the_chip):
            b = build.load(BOARDS / "field-io")
            damage(b)
            self.assertNotEqual(said(b), "", damage.__name__)


class HalfBridges(unittest.TestCase):
    def test_a_motor_with_three_phases(self):
        b = build.load(BOARDS / "foc-one")
        self.assertEqual(said(b), "")
        c = bench.Circuit(b)
        self.assertEqual(c.leg("PH_A"), ("INH_A", "INL_A", "VM", part(b, "DRV8300DRGER").ref))
        self.assertIsNone(c.leg("+3V3"))

    def test_mistakes_in_the_power_stage(self):
        def no_bootstrap(b): del b.parts[next(p.ref for p in b.parts.values() if set(p.pins.values()) == {"BST_A", "PH_A"})]
        def gate_of_the_neighbour(b): x, y = (next(p for p in b.parts.values() if p.value == "10" and n in p.pins.values()) for n in ("GL_A", "GL_B")); x.pins, y.pins = {**x.pins, "2": y.pins["2"]}, {**y.pins, "2": x.pins["2"]}
        def nobody_watches_the_current(b): b.guards.clear()
        def slow_gate(b): next(p for p in b.parts.values() if p.value == "10" and "GL_A" in p.pins.values()).value = "100"
        def open_gate(b): del b.parts[next(p.ref for p in b.parts.values() if set(p.pins.values()) == {"GHR_B", "PH_B"})]
        def no_capacitor_at_the_bridge(b): del b.parts[next(p.ref for p in b.parts.values() if p.ref[0] == "C" and p.group == "Phase A")]
        def upper_input_on_the_lower_output(b): u = part(b, "DRV8300DRGER"); u.pins["22"], u.pins["1"] = u.pins["1"], u.pins["22"]
        def driver_measures_from_the_wrong_net(b): u = part(b, "DRV8300DRGER"); u.pins["18"], u.pins["20"] = u.pins["20"], u.pins["18"]
        def a_transistor_forgotten(b): del b.parts[next(p.ref for p in b.parts.values() if p.mpn == "CSD19532Q5B" and "PH_C" in p.pins.values())]
        def shunt_of_a_tenth(b): part(b, "0.01").value = "0.001"
        def trip_that_nobody_sees(b): del b.parts[next(p.ref for p in b.parts.values() if set(p.pins.values()) == {"SHUNT", "TRIP"})]
        for damage in (no_bootstrap, gate_of_the_neighbour, nobody_watches_the_current, slow_gate, open_gate, no_capacitor_at_the_bridge, upper_input_on_the_lower_output,
                       driver_measures_from_the_wrong_net, a_transistor_forgotten, shunt_of_a_tenth, trip_that_nobody_sees):
            b = build.load(BOARDS / "foc-one")
            damage(b)
            self.assertNotEqual(said(b), "", damage.__name__)


class Supplies(unittest.TestCase):
    def board(self, v, amps=0.5, **kw):
        b = Board("s", size=(70, 50), stackup="JLC04161H-7628", title="t", ambient=(0, 40))
        return b, entry(b, "VIN", v=v, amps=amps, edge="W", **kw)

    def used(self, b):
        return {p.mpn for p in b.parts.values()}

    def test_parts_follow_the_voltage_and_the_current(self):
        for v, amps, want in (((9, 12.6), 0.5, {"AO4407A"}), ((19.2, 28.8), 0.5, {"AO4421", "SMBJ30A"}), ((19.2, 25.2), 5.0, {"SQD50P06-15L_GE3"})):
            b, _ = self.board(v, amps)
            self.assertLessEqual(want, self.used(b), v)
        with self.assertRaises(DesignError):                 # turned round, 48 V stand across a transistor for 60 V twice over
            self.board((40, 56))

    def test_the_fuse_survives_its_own_capacitor(self):
        b, _ = self.board((19.2, 28.8))
        self.assertNotIn("1A fast 2410", {p.value for p in b.parts.values()})
        self.assertFalse([p for p in b.problems() if "Fuse" in p])

    def test_five_volts_out_of_a_machine_supply(self):
        b, vin = self.board((19.2, 28.8))
        for volts in (3.3, 5.0, 12.0):
            wide(b, vin, f"+{volts:g}V", volts, 0.3)
        self.assertFalse([p for p in b.problems() if "LMR38010" in p or "Inductor" in p or "Output voltage" in p])
        with self.assertRaises(DesignError):
            wide(b, vin, "+9V", 9.0, 0.3)


class ThickCopper(unittest.TestCase):
    def test_wider_gaps_and_half_the_width(self):
        for name in ("JLC2-1.6-2oz", "JLC4-1.6-2oz"):
            s = jlc.STACKUPS[name]
            self.assertEqual((s.oz, s.limits["clearance"], s.limits["pad_ring"]), (2, 0.16, 0.254))
            self.assertGreaterEqual(s.limits["track"], 0.16)


class Heavy(unittest.TestCase):
    def test_a_wire_whose_load_nobody_states_is_measured(self):
        """4 A on a neck of 0.2 mm: 146 K. The board had 119 checks and no failure."""
        b = build.load(BOARDS / "foc-one")
        self.assertFalse(any(p.draws.get("PH_B") for p in b.parts.values()))
        found = {q.ref for q, _ in physics._carriers(b, b.nets["PH_B"], b.nets["PH_B"].source[0])}
        self.assertIn(part(b, "MOTOR").ref, found)
        self.assertFalse([r for r in found if r[0] in "CRU"])

    def test_areas_that_meet(self):
        box = lambda x, y, w, h: [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
        ell = [(0, 0), (10, 0), (10, 2), (2, 2), (2, 10), (0, 10)]
        for other, want in ((box(5, 1, 3, 3), True), (box(4, 4, 3, 3), False), (box(0.5, 0.5, 1, 1), True), (box(10, 0, 3, 3), True), (box(11, 0, 3, 3), False)):
            self.assertEqual((planes.meet(ell, other), planes.meet(other, ell)), (want, want), other)

    def test_an_area_along_a_wire(self):
        b = Board("w", size=(40, 30), stackup="JLC04161H-7628", title="t", ambient=(0, 40))
        b.group("g", "s")
        b.net("HOT", kind="power", v=(0, 12), amps=4)
        areas = planes.widened(b, "HOT", [route.Track("HOT", "F.Cu", 10, 15, 30, 15, 0.4)], 1.0)
        self.assertEqual([l for l, _ in areas], ["F.Cu"])
        ys = [y for _, y in areas[0][1]]
        self.assertTrue(2.0 < max(ys) - min(ys) < 2.9)

    def test_a_fault_that_no_placement_cures_stops_the_search(self):
        b, tried = Board("n", size=(40, 30), stackup="JLC04161H-7628", title="t", ambient=(0, 40)), []

        def fake_route(board, log, extra=0):
            tried.append(1)
            board.routing = {"vias": [], "lost": ["X"] if len(tried) == 1 else [], "masks": {}, "tracks": []}
            return int(len(tried) == 1)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(build, "do_route", fake_route), mock.patch.object(build, "_faults", lambda b, log: (["library missing"], [])), \
                mock.patch.object(place, "apply", lambda b, s: None), mock.patch.object(build, "_too_far", lambda b, s: 0), mock.patch.object(build, "_cool", lambda b, c, log: c), \
                mock.patch.object(build, "save_placement", lambda b, s: None):
            b.folder = Path(d)
            self.assertEqual(build.prove(b, [{"n": i} for i in range(4)], lambda s: None, again=lambda lap: [{"n": 9}]), ["library missing"])
        self.assertEqual(len(tried), 4)                      # the first was not routed and proves nothing, then three times the same


class ByHand(unittest.TestCase):
    def test_lines_are_compared_as_lines(self):
        pieces = [("F.Cu", (0, 0), (5, 0), 0.2), ("F.Cu", (5, 0), (9, 0), 0.2), ("F.Cu", (9, 0), (9, 4), 0.2)]
        whole = [("F.Cu", (9, 0), (0, 0), 0.2), ("F.Cu", (9, 4), (9, 0), 0.2)]
        self.assertEqual(hand.differences(None, {"A": pieces}, {}, {"A": whole}, {}), {})
        less, more, _, _ = hand.differences(None, {"A": pieces[:1]}, {}, {"A": whole}, {})["A"]
        self.assertEqual((len(less), len(more)), (2, 1))

    def test_an_arc_becomes_corners(self):
        pts = hand._arc((1, 0), (math.sqrt(0.5), math.sqrt(0.5)), (0, 1))
        self.assertGreaterEqual(len(pts), 10)
        self.assertTrue(all(abs(math.hypot(*p) - 1) < 1e-6 for p in pts))

    def test_what_was_changed_in_kicad_comes_back(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "rp2040-can"
            shutil.copytree(HERE / "examples/rp2040-can", folder)
            before = (folder / "layout.py").read_text(encoding="utf-8")
            self.assertEqual(hand.adopt(folder, lambda s: None)["nets"], [])
            self.assertEqual((folder / "layout.py").read_text(encoding="utf-8"), before)
            pcb = folder / "kicad/rp2040-can.kicad_pcb"
            text = pcb.read_text(encoding="utf-8")
            i = text.index("\n\t(via\n", text.index("\n\t(via\n") + 5)
            gone = text[i:text.index("\n\t)", i) + 3]
            pcb.write_text(text.replace(gone, "", 1), encoding="utf-8")
            got = hand.adopt(folder, lambda s: None)
            self.assertEqual(len(got["nets"]), 1)
            self.assertIn("p.erase(", (folder / "layout.py").read_text(encoding="utf-8"))
            self.assertEqual(hand.adopt(folder, lambda s: None)["nets"], [])

    def test_a_part_that_moved(self):
        page = 'def draw(p):\n    p.place(R1=(1, 2), R11=(5, 6, 90))\n    p.on_edge(J1=7)\n    p.track("A", "R1.1", "R11.1")\n'
        self.assertIn("R1=(3, 4, 90), R11=(5, 6, 90)", hand._place(page, "R1", (3, 4, 90)))
        self.assertRegex(hand._place(page, "J1", (3, 4, 0)), r"p\.place\(J1=\(3, 4\)\).*\n    p\.track")


class Names(unittest.TestCase):
    def test_values_in_the_names_of_shunts(self):
        for name, ohm in (("FMF25FPJR010-LH", 0.01), ("PA2512FKE7W0R01E", 0.01), ("25121WF1200T4E", 120), ("JER2512F2R010", None), ("0603WAF499JT5E", 49.9)):
            got = jlcpart._coded(name, "R")
            self.assertEqual(got if got is None else round(got, 4), ohm, name)
        for name, farad in (("GRM31CC72A475KE11L", 4.7e-6), ("HMK107C7224KAHTE", 220e-9)):
            self.assertAlmostEqual(jlcpart._coded(name, "C") / farad, 1, 5)

    def test_where_the_name_says_nothing_the_listing_does(self):
        b = Board("n", size=(40, 30), stackup="JLC04161H-7628", title="t", ambient=(0, 40))
        b.group("g", "s")
        r = R(b, "0.01", "A", "GND", size="2512")
        self.assertIn("cannot read", jlcpart.same_part(r, "YLRY12-2-10F"))
        self.assertEqual(jlcpart.same_part(r, "YLRY12-2-10F", 0.01), "")
        self.assertIn("not 0.01", jlcpart.same_part(r, "YLRY12-2-10F", 0.1))

    def test_a_p_channel_transistor_is_not_taken_for_its_opposite(self):
        self.assertEqual(learn.guess_model("Transistor_FET:Q_PMOS_GDS", "", "Type P-Channel"), "pmos")
        self.assertEqual(learn.guess_model("Transistor_FET:BSC028N06LS3", "", "Type N-Channel"), "nmos")

    def test_symbols_of_the_library_follow_the_pin_table(self):
        for mpn, want in (("DRV8300DRGER", {"4": "GVDD", "18": "SHA", "9": "GLC", "25": "EP"}), ("LMR38010SDDAR", {"3": "VIN", "8": "SW", "9": "EP"})):
            s = library.symbol(catalogue.part(mpn)["symbol"])
            names = {p.number: p.name for p in s.pins}
            self.assertEqual({k: names[k] for k in want}, want)
            self.assertLessEqual(set(names), {q.number for q in library.footprint(s.props["Footprint"]).pads})


class Memory(unittest.TestCase):
    def test_mistakes_are_tried_again_when_a_value_changes(self):
        from boardc import blind
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "motor-one"
            shutil.copytree(BOARDS / "motor-one", folder)
            b, calls = build.load(folder), []
            with mock.patch.object(blind, "look", lambda f: calls.append(1) or [blind.Mistake("R1", "value", "R1 ten times larger")]):
                self.assertEqual([m.text for m in blind.known(b)], [m.text for m in blind.known(b)])
                self.assertEqual(len(calls), 1)
                part(b, "43.2k 1% 0603").value = "4.32k"
                blind.known(b)
                self.assertEqual(len(calls), 2)


class Next(unittest.TestCase):
    def test_every_stage_names_the_next_step(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "x"
            self.assertEqual(stage.look(folder)[0], "Request")
            shutil.copytree(HERE / "boardc/template", folder)
            at, missing, todo, _ = stage.look(folder)
            self.assertEqual(at, "Request")
            self.assertIn("example", missing[0])
            told = folder / "expect.toml"
            told.write_text(told.read_text(encoding="utf-8") + "\n# from the user\n", encoding="utf-8")
            at, _, todo, done = stage.look(folder)
            self.assertEqual((at, len(done)), ("Blind spots", 1))
            self.assertIn("boardc blind", todo[0])
            (folder / "cards.toml").write_text('[X]\ndoc = "a, p. 1"\nmodel = "load"\ndraft = true\n', encoding="utf-8")
            self.assertIn("X still has the card", stage.look(folder)[1][0])

    def test_a_circuit_that_fails_says_what_to_change(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "motor-one"
            shutil.copytree(BOARDS / "motor-one", folder)
            page = folder / "board.py"
            page.write_text(page.read_text(encoding="utf-8").replace('"43.2k"', '"4.32k"', 1).replace("43.2k 1%", "4.32k 1%", 1), encoding="utf-8")
            at, missing, todo, _ = stage.look(folder)
            self.assertEqual(at, "Circuit")
            self.assertTrue(missing and todo[-1].startswith("boardc bench"))


class Drawing(unittest.TestCase):
    def test_areas_join_pads_for_the_router(self):
        """It looked half a minute for wires that the areas had made unnecessary, and called them open."""
        b = Board("t", size=(40, 30), stackup="JLC04161H-7628", title="t", ambient=(0, 40))
        b.group("g", "s")
        rs = [R(b, "1k", "SIG", "GND") for _ in range(3)]
        p = pen.Pen(b)
        p.place(**{r.ref: (10 + 6 * i, 15, 90) for i, r in enumerate(rs)}, **{r: (3 + 5 * i, 3) for i, r in enumerate(b.parts) if r not in {x.ref for x in rs}})
        x, y = p.xy(f"{rs[0].ref}.1")[:2]
        p.area("SIG", "F.Cu", (x - 1, y - 0.6), (x + 7, y + 0.6))
        self.assertEqual(p.route("SIG", log=lambda s: None), [])
        self.assertFalse([t for t in p.opens() if "SIG" in t[1]])
        self.assertTrue(all(min(t.x0, t.x1) > x + 4 for t in p.tracks if t.net == "SIG"))

    def test_the_motor_driver_as_it_was_drawn(self):
        b = build.load(BOARDS / "foc-one")
        self.assertEqual([t for _, t, _, _ in pen.draw(b, lambda s: None).faults()], [])

    def test_a_wire_that_runs_through_a_pad_is_joined(self):
        """Adopting a board joined the pieces of a wire, and three pads in a row counted as open."""
        b = Board("t", size=(40, 30), stackup="JLC04161H-7628", title="t", ambient=(0, 40))
        b.group("g", "s")
        rs = [R(b, "1k", "SIG", "GND") for _ in range(3)]
        p = pen.Pen(b)
        p.place(**{r.ref: (10 + 6 * i, 15, 90) for i, r in enumerate(rs)}, **{r: (3 + 5 * i, 3) for i, r in enumerate(b.parts) if r not in {x.ref for x in rs}})
        x0, y0 = p.xy(f"{rs[0].ref}.1")[:2]
        p.track("SIG", (x0 - 1, y0), "-", (x0 + 13, y0))
        self.assertFalse([t for t in p.opens() if "SIG" in t[1]])


if __name__ == "__main__":
    unittest.main()
