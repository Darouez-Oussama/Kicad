"""The review loop, and the 3D bodies a reviewer looks at. Needs KiCad's libraries, not KiCad itself."""
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from boardc import build, library, review, shapes

ROOT = Path(__file__).resolve().parent.parent


def finding(where, grade="dead", what="wrong"):
    return dict(where=where, grade=grade, sure="high", what=what, evidence="datasheet p. 1", consequence="", fix="")


class Loop(unittest.TestCase):
    """The loop around a reviewer, with the pack itself left out."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.b = build.load(ROOT / "examples" / "stm32g4-sensor")
        data = json.loads((self.b.folder / "placement.json").read_text())
        from boardc import place
        place.apply(self.b, data)
        self.b.folder = Path(self.tmp.name)
        p = mock.patch.object(review, "KEYS", Path(self.tmp.name) / "keys")
        p.start()
        self.addCleanup(p.stop)

    def round(self, findings, plant=("U1.5",), found=True):
        log = review._log(self.b)
        n = len(log["rounds"]) + 1
        log["rounds"].append(dict(n=n, design=review.design(self.b), started="today"))
        review._save(self.b, log)
        review.KEYS.mkdir(exist_ok=True)
        (review.KEYS / f"{self.b.name}-{n}.json").write_text(json.dumps(dict(where=list(plant), what="planted", words=["NET"])))
        f = Path(self.tmp.name) / "findings.json"
        f.write_text(json.dumps(dict(findings=findings + ([finding([plant[0]], what="the planted one")] if found else []), checked=["all"], not_checked=[])))
        return review.take(self.b, f)

    def test_no_review_no_order(self):
        self.assertFalse(review.status(self.b)[0])

    def test_first_clean_round_ends_the_loop(self):
        r = self.round([])
        self.assertTrue(r["caught"])
        self.assertEqual(r["findings"], [])
        self.assertTrue(review.status(self.b)[0])

    def test_a_round_that_misses_the_planted_fault_proves_nothing(self):
        self.round([], found=False)
        good, line = review.status(self.b)
        self.assertFalse(good)
        self.assertIn("missed the planted fault", line)

    def test_a_real_problem_needs_another_round(self):
        self.round([finding(["R9"], what="too small")])
        self.assertIn("without an answer", review.status(self.b)[1])
        with self.assertRaises(build.Stop):
            review.answer(self.b, "1.1", "fixed", "done")                      # a reason must say something
        review.answer(self.b, "1.1", "fixed", "R9 is now 10k as the datasheet asks")
        good, line = review.status(self.b)
        self.assertFalse(good)
        self.assertIn("nobody has looked since", line)
        self.round([])
        self.assertTrue(review.status(self.b)[0])

    def test_a_mistaken_or_untidy_finding_does_not_start_another_round(self):
        self.round([finding(["R9"]), finding(["R8"], "untidy")])
        review.answer(self.b, "1.1", "wrong", "the datasheet allows 1k to 100k, page 12")
        review.answer(self.b, "1.2", "fixed", "moved the label next to the part")
        self.assertTrue(review.status(self.b)[0])

    def test_changing_the_design_ends_the_validity(self):
        self.round([])
        r = next(p for p in self.b.parts.values() if p.ref[0] == "R")
        r.value = "123"
        self.assertIn("changed since", review.status(self.b)[1])

    def test_four_failing_rounds_ask_for_a_deeper_look(self):
        for n in range(1, 5):
            self.assertNotIn("keeps failing", review.status(self.b)[1])
            self.round([finding(["R9"])])
            review.answer(self.b, f"{n}.1", "fixed", "changed the value as proposed there")
        self.assertIn("keeps failing", review.status(self.b)[1])

    def test_a_real_finding_on_the_same_chip_is_not_taken_for_the_planted_one(self):
        plant = dict(where=["U1.5"], words=["NET"])
        self.assertTrue(review._is_plant(finding(["U1.5"]), plant))
        self.assertTrue(review._is_plant(finding(["U1"], what="NET is on the wrong pin"), plant))
        self.assertFalse(review._is_plant(finding(["U1"], what="the pad has no vias"), plant))
        self.assertFalse(review._is_plant(finding(["U1.6"]), plant))

    def test_planting_leaves_the_real_board_alone(self):
        before = review.design(self.b)
        kinds = review._plants(self.b)
        self.assertGreaterEqual(len(kinds), 3)
        for n in range(1, 9):
            bad, plant = review._plant(self.b, n)
            self.assertNotEqual(review.design(bad), before, plant)
        self.assertEqual(review.design(self.b), before)


class Bodies(unittest.TestCase):
    def test_every_drawn_body_stands_on_its_pads(self):
        for name, draw in shapes.DRAWN.items():
            fp, boxes = library.footprint(name), draw()
            for p in fp.pads:
                if p.number and p.drill == 0 or "TO-220" in name:              # soldered pads that the body must cover or a lead must reach
                    self.assertTrue(any(b[0] - .9 <= p.x <= b[3] + .9 and b[1] - .9 <= p.y <= b[4] + .9 for b in boxes), f"{name} pad {p.number}")
            self.assertGreater(max(b[5] for b in boxes), 0.5)

    def test_vrml_uses_tenths_of_an_inch_and_y_up(self):
        t = shapes.vrml([(0, 0, 0, 2.54, 5.08, 2.54, (1, 0, 0))])
        self.assertIn("translation 0.50000 -1.00000 0.50000", t)
        self.assertIn("size 1.00000 2.00000 1.00000", t)

    def test_align_finds_the_turn(self):
        ours = [("1", 0, 0), ("2", 2, 0), ("3", 0, 1)]
        for q in range(4):
            theirs = ours
            for _ in range((4 - q) % 4):
                theirs = [(n, y, -x) for n, x, y in theirs]
            got = shapes.align([(n, x + 5, y - 3) for n, x, y in theirs], ours)
            self.assertEqual(got[0], q)
            self.assertLess(got[3], 1e-9)

    def test_examples_name_only_bodies_that_exist(self):
        """The board file points into 3d/ for the bodies KiCad lacks, and never at EasyEDA's."""
        for pcb in (ROOT / "examples").glob("*/kicad/*.kicad_pcb"):
            for rel in set(re.findall(r'\(model\s+"\$\{KIPRJMOD\}/([^"]+)"', pcb.read_text(encoding="utf-8"))):
                self.assertTrue((pcb.parent / rel).exists(), f"{pcb.name}: {rel}")
                self.assertNotIn("easyeda", rel)


if __name__ == "__main__":
    unittest.main()
