"""The pen: a layout that the designer draws. Each test holds a mistake that it has to notice, or a promise that it has to keep."""
import json
import math
import tempfile
import unittest
from pathlib import Path

from boardc import Board, fab, gates, jlc, pen
from boardc.gates import Check
from boardc.model import DesignError

R = "Resistor_SMD:R_0603_1608Metric"


def two(stackup="JLC04161H-7628", **kw):
    """Two resistors in series between two test points, and one to ground."""
    b = Board("two", size=(30, 20), stackup=stackup, holes=None, **kw)
    b.group("All")
    b.part("R1", "Device:R", "1k", R, {"1": "A", "2": "MID"})
    b.part("R2", "Device:R", "1k", R, {"1": "MID", "2": "GND"})
    b.part("R3", "Device:R", "1k", R, {"1": "A", "2": "GND"})
    return b


def put(b, plane=False):
    p = pen.Pen(b)
    p.place(R1=(8, 10), R2=(15, 10), R3=(8, 14))
    return p


def kinds(p):
    return [f[0] for f in p.faults()]


class Drawing(unittest.TestCase):
    def good(self, b=None):
        p = put(b or two())
        p.track("MID", "R1.2", "R2.1")
        p.track("A", "R1.1", "R3.1")
        p.taps("GND")
        return p

    def test_a_complete_drawing_has_no_faults(self):
        p = self.good()
        self.assertEqual(p.faults(), [])
        self.assertEqual(len(p.vias), 2)

    def test_a_part_without_a_place_is_named(self):
        p = pen.Pen(two())
        p.place(R1=(8, 10))
        with self.assertRaisesRegex(DesignError, "R2.*R3"):
            p.track("MID", "R1.2", (10, 10))

    def test_parts_do_not_move_under_their_wires(self):
        p = self.good()
        with self.assertRaisesRegex(DesignError, "before the first track"):
            p.place(R1=(9, 10))

    def test_a_wire_to_the_wrong_pad_is_refused(self):
        p = put(two())
        with self.assertRaisesRegex(DesignError, "R2.2 is on GND, not on MID"):
            p.track("MID", "R1.2", "R2.2")

    def test_a_missing_wire_is_found(self):
        p = put(two())
        p.track("MID", "R1.2", "R2.1")
        self.assertEqual([f[1] for f in p.faults() if f[0] == "open"], ["A: R3.1 not joined to R1.1"])

    def test_a_wire_that_ends_in_nothing_is_found(self):
        p = self.good()
        p.track("A", "R1.1", (4, 10))
        self.assertEqual(kinds(p), ["loose"])

    def test_a_short_and_a_gap_are_found_with_their_place(self):
        p = self.good()
        p.track("A", (11, 9), (11, 11))
        kind, text, x, y = p.faults()[0]
        self.assertEqual((kind, round(x), round(y)), ("short", 11, 10))
        q = self.good()
        q.track("A", (10, 10.25), (13, 10.25))
        kind, text, x, y = q.faults()[0]
        self.assertEqual(kind, "gap")
        self.assertIn("0.100 mm apart, 0.132 needed", text)

    def test_corners_are_45_degrees_and_the_order_can_be_chosen(self):
        for sign, corner in ((None, (11, 0)), ("/", (3, 3))):
            b = two()
            p = put(b)
            p.track("A", *[(2, 2), *([sign] if sign else []), (13, 5)])
            self.assertEqual(len(p.tracks), 2)
            t = p.tracks[0 if sign else 1]
            self.assertAlmostEqual(abs(t.x1 - t.x0), abs(t.y1 - t.y0))

    def test_the_way_back_through_a_layer_change(self):
        p = put(two())
        p.track("A", (3, 3), (6, 3), "B.Cu", (6, 8), "F.Cu", (9, 8))
        self.assertEqual([t.layer for t in p.tracks], ["F.Cu", "B.Cu", "F.Cu"])
        self.assertEqual([(v.x, v.y) for v in p.vias], [(6, 3), (6, 8)])

    def test_a_via_does_not_stand_in_a_small_pad_unless_it_is_filled(self):
        p = self.good()
        p.via("A", "R3.1")
        self.assertTrue(any("solder" in f[1] for f in p.faults()))
        q = self.good(two("JLC06161H-7628"))
        q.via("A", "R3.1")
        self.assertEqual(q.faults(), [])

    def test_helpers_never_collide_with_the_drawing(self):
        p = self.good()
        p.track("A", "R3.1", (None, 17), (25, 17), (25, 3), (7.175, 3), "R1.1")
        n = p.stitch(3.0)
        self.assertGreater(n, 15)
        self.assertEqual(p.faults(), [])

    def test_the_router_moves_nothing_that_is_drawn(self):
        b = two()
        p = put(b)
        p.track("A", "R1.1", "R3.1")
        p.taps("GND")
        mine = list(p.tracks)
        self.assertEqual(p.route("MID", log=lambda s: None), [])
        self.assertEqual(p.tracks[:len(mine)], mine)
        self.assertGreater(len(p.tracks), len(mine))
        self.assertEqual(p.faults(), [])

    def test_a_via_lands_on_copper_of_its_own_supply(self):
        """Taps were set beside pads where the inner layer belonged to another supply."""
        b = two()
        b.nets["A"].kind = "power"
        p = pen.Pen(b)
        p.plane("A", (0, 0), (30, 11))
        p.plane("MID", (0, 0), (7.6, 20))                               # the later one wins
        p.place(R1=(8, 10), R2=(15, 10), R3=(8, 14))
        p.track("MID", "R1.2", "R2.1")
        lost = p.taps("A")
        for v in p.vias:
            self.assertTrue(7.6 < v.x and v.y < 11, (v.x, v.y))
        self.assertEqual(lost, ["R3.1"])
        p.via("A", (3, 3))
        self.assertFalse(p.lands("A", 3, 3))

    def test_a_wire_under_a_metal_case_is_found(self):
        b = two()
        b.parts["R3"].metal = (-0.3, -1.0, 0.3, 1.0)
        p = self.good(b)
        p.track("MID", "R1.2", (8.9, 11), (8.0, 11.9), (8.0, 14.0))
        self.assertTrue(any("metal shell" in f[1] for f in p.faults()))

    def test_wires_side_by_side_keep_their_pitch(self):
        p = put(two())
        p.lines([("A", None, None), ("MID", None, None)], (3, 3), (10, 3), (14, 7), pitch=0.4)
        a, m = [t for t in p.tracks if t.net == "A"], [t for t in p.tracks if t.net == "MID"]
        self.assertAlmostEqual(abs(a[0].y0 - m[0].y0), 0.4)
        far = abs((a[-1].x0 - m[-1].x0) * 1 - (a[-1].y0 - m[-1].y0) * 1) / math.sqrt(2)
        self.assertAlmostEqual(far, 0.4, places=3)


class Pins(unittest.TestCase):
    def board(self):
        from boardc.mcu import Mcu
        b = Board("pins", size=(60, 50), stackup="JLC04161H-7628", holes=None)
        b.group("g")
        u = b.part("U1", "MCU_ST_STM32G4:STM32G431CBTx", "x")
        m = Mcu(b, u)
        m.encoder("left", "ENC_A", "ENC_B")
        m.finish() if hasattr(m, "finish") else None
        return b, "U1"

    def test_open_choices_are_listed_and_illegal_ones_refused(self):
        b, u = self.board()
        p = pen.Pen(b)
        with self.assertRaisesRegex(DesignError, "still open.*ENC_A"):
            p._picks()
        name = {q.number: q.name for q in b.parts[u].sym.pins}
        c = next(c for c in b.choices if "ENC_A" in c.nets)
        legal = {tuple(name[str(q)] for q in o[0]) for o in c.options}
        a, z = sorted(legal)[0]
        p.pins(u, ENC_A=a, ENC_B=z)
        used = {n for c in b.choices for n in c.nets}
        self.assertLessEqual({"ENC_A", "ENC_B"}, used)
        q = pen.Pen(b)
        q.pins(u, ENC_A="VDD")
        with self.assertRaisesRegex(DesignError, "no legal way"):
            q._picks()


class Advice(unittest.TestCase):
    def rows(self):
        return [Check("Layout", "Parts beside the pins they serve", "fail", "C1 is 5 mm away", rule=True), Check("KiCad", "Design rules, zones refilled", "fail", "a short")]

    def test_a_rule_of_thumb_can_be_set_aside_with_a_reason(self):
        b, rows = two(), self.rows()
        b.overrule("Parts beside the pins", "C1 only feeds a lamp that never switches fast")
        gates.aside(b, rows)
        self.assertEqual([c.verdict for c in rows], ["aside", "fail"])
        self.assertIn("never switches fast", rows[0].detail)

    def test_a_finding_of_kicad_cannot(self):
        b, rows = two(), self.rows()
        b.overrule("Design rules", "I believe that this short does no harm at all")
        gates.aside(b, rows)
        self.assertEqual(rows[1].verdict, "fail")
        self.assertIn("cannot be set aside", rows[1].detail)

    def test_a_limit_of_a_datasheet_cannot_but_good_practice_can(self):
        for rule, left in ((False, 1), (True, 0)):
            b = two()
            b.calc("Chip temperature", 140, "C", None, 125, rule=rule)
            b.overrule("Chip temperature", "it is only this hot for a short moment in summer")
            self.assertEqual(sum("Chip temperature" in t for t in b.problems()), left)

    def test_a_reason_is_needed_and_an_old_one_is_noticed(self):
        with self.assertRaises(DesignError):
            two().overrule("QSPI length", "fine")
        b, rows = two(), []
        b.overrule("QSPI length", "the flash runs at a quarter of its speed here")
        gates.aside(b, rows)
        self.assertEqual(rows[0].verdict, "fail")


class SixLayers(unittest.TestCase):
    def test_both_outer_layers_run_over_ground_at_the_same_distance_as_on_four(self):
        for name in ("JLC04161H-7628", "JLC04161H-3313"):
            four, six = jlc.STACKUPS[name], jlc.STACKUPS[jlc.STACKUPS[name].twin]
            self.assertEqual(six.twin, name)
            self.assertEqual(four.reference("F.Cu"), six.reference("F.Cu"))
            self.assertEqual({six.plane[six.beside(l)] for l in ("F.Cu", "In2.Cu", "B.Cu")}, {"GND"})
            self.assertTrue(1.4 < six.thickness < 1.75)
            self.assertEqual((four.power, six.power, six.signal), ("In2.Cu", "In3.Cu", ("F.Cu", "In2.Cu", "B.Cu")))

    def test_a_track_on_a_plane_is_refused(self):
        p = put(two("JLC06161H-7628"))
        p.track("A", (3, 3), "In2.Cu", (9, 3))
        with self.assertRaisesRegex(DesignError, "is a plane"):
            p.track("A", (3, 3), "In1.Cu", (9, 3))
        q = put(two())
        with self.assertRaisesRegex(DesignError, "is a plane"):
            q.track("A", (3, 3), "In2.Cu", (9, 3))

    def test_an_unknown_stackup_lists_the_known_ones(self):
        with self.assertRaisesRegex(DesignError, "JLC06161H-7628"):
            two("JLC08161H-7628")


class OrderFolder(unittest.TestCase):
    def test_gerbers_of_an_older_board_say_so(self):
        with tempfile.TemporaryDirectory() as d:
            b = two()
            b.folder = Path(d)
            (b.folder / "kicad").mkdir()
            (b.folder / "fab").mkdir()
            pcb = b.folder / "kicad" / "two.kicad_pcb"
            seg = '(segment (start 1 1) (end {} 1) (width 0.2) (layer "F.Cu"))'
            pcb.write_text(seg.format(5))
            (b.folder / "fab" / "ORDER.md").write_text("# Ordering\n\n> Reviewed.\n\nUpload")
            (b.folder / "fab" / "manifest.json").write_text(json.dumps(dict(copper=fab._copper(b), sha256={})))
            self.assertFalse(fab.stale(b))
            pcb.write_text(seg.format(6))
            self.assertTrue(fab.stale(b))
            fab.stamp(b)
            self.assertIn("Do not order", (b.folder / "fab" / "ORDER.md").read_text())


if __name__ == "__main__":
    unittest.main()
