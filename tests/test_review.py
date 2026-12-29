"""The review loop, and the 3D bodies a reviewer looks at. Needs KiCad's libraries, not KiCad itself."""
import json
import math
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from boardc import build, datasheets, library, place, plant, review, shapes
from boardc.sexp import kid, kids, parse

ROOT = Path(__file__).resolve().parent.parent


def finding(where, grade="dead", what="wrong", **kw):
    return dict(where=where, grade=grade, sure="high", what=what, evidence="datasheet p. 1", consequence="", fix="", **kw)


def example(name, folder):
    b = build.load(ROOT / "examples" / name)
    place.apply(b, json.loads((b.folder / "placement.json").read_text()))
    b.folder = Path(folder)
    return b


class Loop(unittest.TestCase):
    """The rules around a reviewer, with the pack itself left out."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.b = example("stm32g4-sensor", self.tmp.name)
        self.names = list(datasheets.subjects(self.b))

    def open(self, sheets=()):
        """What pack() leaves in the log and in keys/."""
        log = review._log(self.b)
        n = max([r["n"] for r in log["rounds"]], default=0) + 1
        carried = [c["id"] for c in log.get("carried", [])]
        log["rounds"].append(dict(n=n, pack=f"p{n}", design=review.design(self.b), copper=review.copper(self.b), started="today", sheets=list(sheets)))
        review._save(self.b, log)
        keys = Path(self.tmp.name) / "review" / "keys"
        keys.mkdir(exist_ok=True)
        (keys / f"{n}.json").write_text(json.dumps(dict(kind="turned", where=["D201"], what="D201 turned round", words=["D201"], ask=self.names, names={}, carried=carried)))
        return n, carried

    def write(self, n, findings, found=True, parts=None, carried=None):
        folder = Path(self.tmp.name) / f"p{n}"
        folder.mkdir(exist_ok=True)
        f = folder / "findings.json"
        f.write_text(json.dumps(dict(findings=findings + ([finding(["D201"], what="the TVS is reversed")] if found else []), parts=parts if parts is not None else {k: "ok: p. 1" for k in self.names},
                                     checked=["all"], not_checked=[], carried=carried or {})))
        return f

    def review(self, findings=(), found=True, parts=None, sheets=()):
        n, carried = self.open(sheets)
        return review.take(self.b, self.write(n, list(findings), found, parts, {c: "does not apply: checked" for c in carried}))

    def test_no_review_no_order(self):
        self.assertFalse(review.status(self.b)[0])

    def test_two_clean_reviews_end_the_loop(self):
        self.review()
        good, line = review.status(self.b)
        self.assertFalse(good, "one reviewer misses about three faults in ten")
        self.assertIn("1 of 2", line)
        self.review()
        self.assertTrue(review.status(self.b)[0])

    def test_a_round_that_misses_the_planted_fault_proves_nothing(self):
        self.review()
        self.review(found=False)
        self.assertFalse(review.status(self.b)[0])
        self.review()
        self.assertTrue(review.status(self.b)[0])

    def test_a_real_problem_starts_the_count_again(self):
        self.review()
        self.review([finding(["R801"], what="too small")])
        self.assertIn("no answer", review.status(self.b)[1])
        with self.assertRaises(build.Stop):
            review.answer(self.b, "2.1", "fixed", "done")                      # a reason must say something
        review.answer(self.b, "2.1", "fixed", "R801 is now 22k as the datasheet asks")
        self.review()
        self.assertFalse(review.status(self.b)[0])
        self.review()
        self.assertTrue(review.status(self.b)[0])

    def test_the_designer_cannot_call_a_serious_finding_wrong_alone(self):
        self.review()
        self.review([finding(["U401.10"], what="30 V kills the chip")])
        review.answer(self.b, "2.1", "wrong", "I think that this is fine")
        good, line = review.status(self.b)
        self.assertFalse(good)
        self.assertIn("judge", line)
        v = Path(self.tmp.name) / "verdict.json"
        v.write_text(json.dumps(dict(verdicts=[dict(id="2.1", verdict="right", evidence="table 14: 4.0 V")])))
        review.rule(self.b, v)
        self.assertIn("no answer", review.status(self.b)[1])                   # it is open again
        with self.assertRaises(build.Stop):
            review.answer(self.b, "2.1", "wrong", "I still think that it is fine")
        review.answer(self.b, "2.1", "fixed", "a clamp now holds the pin below 4 V")
        self.assertFalse(review.status(self.b)[0])

    def test_a_finding_that_the_judge_dismisses_does_not_count(self):
        self.review()
        self.review([finding(["U401.10"])])
        review.answer(self.b, "2.1", "wrong", "the pin stands 5 V, table 14")
        v = Path(self.tmp.name) / "verdict.json"
        v.write_text(json.dumps(dict(verdicts=[dict(id="2.1", verdict="wrong", evidence="table 14: FT pins stand VDD + 4 V")])))
        review.rule(self.b, v)
        self.assertTrue(review.status(self.b)[0])

    def test_only_the_user_accepts_a_serious_fault(self):
        self.review()
        self.review([finding(["J201"], "degraded", "no protection against 24 V")])
        with self.assertRaises(build.Stop):
            review.answer(self.b, "2.1", "accepted", "we can live with this one")
        review.answer(self.b, "2.1", "accepted", "24 V is never on this machine", user="yes, there is no 24 V near it")
        good, line = review.status(self.b)
        self.assertTrue(good)
        self.assertIn("there is no 24 V near it", line)                        # in the open, where the user reads it

    def test_untidy_findings_stay_with_the_designer(self):
        self.review([finding(["R801"], "untidy")])
        self.review()
        review.answer(self.b, "1.1", "accepted", "it costs more than it gives")
        self.assertTrue(review.status(self.b)[0])

    def test_every_part_needs_an_answer(self):
        n, _ = self.open()
        with self.assertRaises(build.Stop) as e:
            review.take(self.b, self.write(n, [], parts={self.names[0]: "ok"}))
        self.assertIn("complete it", str(e.exception))

    def test_a_review_that_checked_nothing_is_no_review(self):
        nothing = {k: "not checked: no time" for k in self.names}
        self.review(parts=nothing, sheets=self.names), self.review(parts=nothing, sheets=self.names)
        good, line = review.status(self.b)
        self.assertFalse(good)
        self.assertIn("although the datasheet was in the pack", line)

    def test_what_nobody_could_check_is_said_aloud(self):
        parts = {k: "ok: p. 2" for k in self.names} | {self.names[0]: "not checked: no datasheet"}
        self.review(parts=parts), self.review(parts=parts)
        self.assertTrue(review.status(self.b)[0])
        self.assertEqual(list(review.unchecked(self.b)[0]), [self.names[0]])
        self.assertIn("No reviewer could check these", (Path(self.tmp.name) / "review" / "REVIEW.md").read_text())

    def test_changing_the_design_or_a_track_ends_the_validity(self):
        pcb = Path(self.tmp.name) / "kicad" / f"{self.b.name}.kicad_pcb"
        pcb.parent.mkdir()
        track = "(segment\n\t(start 1 1)\n\t(end 2 {})\n\t(width 0.2)\n)"
        pcb.write_text(track.format(2))
        self.review(), self.review()
        self.assertTrue(review.status(self.b)[0])
        pcb.write_text(track.format(3))
        self.assertIn("changed since", review.status(self.b)[1])
        pcb.write_text(track.format(2))
        next(p for p in self.b.parts.values() if p.ref[0] == "R").value = "123"
        self.assertIn("changed since", review.status(self.b)[1])

    def test_copper_that_was_drawn_by_hand_needs_a_second_pair_of_eyes(self):
        """The circuit was checked long ago. Nobody but the designer had seen what they drew."""
        with mock.patch.object(review, "_status", return_value=(True, "The circuit was checked")):
            self.assertTrue(review.status(self.b)[0])
            (Path(self.tmp.name) / "layout.py").write_text("def draw(p): pass")
            good, line = review.status(self.b)
            self.assertFalse(good)
            self.assertIn("--copper", line)
            self.review()
            self.assertTrue(review.status(self.b)[0])
            with mock.patch.object(review, "copper", return_value="another track"):
                self.assertFalse(review.status(self.b)[0])

    def test_four_failing_designs_ask_for_a_deeper_look(self):
        r = next(p for p in self.b.parts.values() if p.ref[0] == "R")
        for n in range(1, 5):
            self.assertNotIn("in common", review.status(self.b)[1])
            self.review([finding(["R801"])])
            review.answer(self.b, f"{n}.1", "fixed", "changed the value as proposed there")
            r.value = f"{n}k"
        self.assertIn("in common", review.status(self.b)[1])

    def test_awkward_answers_of_a_reviewer(self):
        n, _ = self.open()
        self.assertTrue(review.take(self.b, self.write(n, [finding("D201", what="the TVS is reversed")], found=False))["caught"])        # a string instead of a list
        n, _ = self.open()
        (Path(self.tmp.name) / "review" / "keys" / f"{n}.json").unlink()
        with self.assertRaises(build.Stop):
            review.take(self.b, self.write(n, []))
        bad = self.write(n, [])
        bad.write_text("{ not json")
        with self.assertRaises(build.Stop):
            review.take(self.b, bad)

    def test_a_real_fault_is_carried_to_boards_with_the_same_part(self):
        with tempfile.TemporaryDirectory() as other:
            o = example("rp2040-can", other)
            self.review([finding(["D1001"], what="the TVS lets through more than the transceiver stands")])
            f = review.answer(self.b, "1.1", "fixed", "a transceiver that stands 36 V")
            with mock.patch.object(review, "load", lambda folder: o):
                told = review.carry(self.b, f, [Path(other) / "board.py"])
            self.assertEqual(told, ["rp2040-can"])
            asked = review._log(o)["carried"]
            self.assertEqual((asked[0]["id"], asked[0]["parts"]), ("stm32g4-sensor/1.1", ["NUP2105LT1G"]))

    def test_a_missed_review_can_only_be_read_again_word_for_word(self):
        n, _ = self.open()
        f = self.write(n, [])
        with mock.patch.object(plant, "found", lambda *_: False):
            self.assertFalse(review.take(self.b, f)["caught"])
        old = f.read_text()
        f.write_text(old + " ")                       # a second try by a reviewer who was told
        with self.assertRaisesRegex(Exception, "already read"):
            review.take(self.b, f)
        f.write_text(old)
        self.assertTrue(review.take(self.b, f)["caught"])

    def test_the_same_file_is_not_booked_to_another_open_review(self):
        n, _ = self.open()
        f = self.write(n, [])
        review.take(self.b, f)
        self.open()
        with self.assertRaisesRegex(Exception, "already read"):
            review.take(self.b, f)

    def test_a_finished_board_answers_a_question_without_a_full_review(self):
        self.review(), self.review()
        log = review._log(self.b)
        log["carried"] = [dict(id="other/1.1", grade="dead", what="x", evidence="y", parts=["PSM712-LF-T7"])]
        review._save(self.b, log)
        self.assertIn("--ask", review.status(self.b)[1])
        f = Path(self.tmp.name) / "answers.json"
        f.write_text(json.dumps(dict(answers=[dict(id="other/1.1", applies=False, evidence="this board has a 24 V part there")])))
        review.hear(self.b, f)
        self.assertTrue(review.status(self.b)[0])
        r = next(p for p in self.b.parts.values() if p.ref[0] == "R")          # the answer is about this design only
        r.value = "777"
        self.assertFalse(review.status(self.b)[0])

    def test_a_question_that_is_answered_with_yes_opens_the_board_again(self):
        self.review(), self.review()
        log = review._log(self.b)
        log["carried"] = [dict(id="other/1.1", grade="degraded", what="x", evidence="y", parts=["PSM712-LF-T7"])]
        review._save(self.b, log)
        f = Path(self.tmp.name) / "answers.json"
        f.write_text(json.dumps(dict(answers=[dict(id="other/1.1", applies=True, evidence="the same part at the same place")])))
        review.hear(self.b, f)
        self.assertIn("no answer: 2.1", review.status(self.b)[1])

    def test_a_clean_review_that_was_not_asked_about_another_board_is_not_enough(self):
        self.review(), self.review()
        log = review._log(self.b)
        log["carried"] = [dict(id="other/1.1", grade="dead", what="x", evidence="y", parts=[])]
        review._save(self.b, log)
        self.assertIn("another board may apply here", review.status(self.b)[1])
        self.review(), self.review()
        self.assertTrue(review.status(self.b)[0])


class Plant(unittest.TestCase):
    """A planted fault must look the same everywhere, or finding it proves nothing."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.b = example("stm32g4-sensor", cls.tmp.name)
        cls.text = (ROOT / "examples" / "stm32g4-sensor" / "kicad" / "stm32g4-sensor.kicad_pcb").read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def pick(self, kind):
        return next(f for f in plant.candidates(self.b, parse(self.text)) if f.kind == kind)

    @staticmethod
    def pads(tree, ref):
        """Net and place on the board of each pad."""
        f = next(f for f in kids(tree, "footprint") if any(p[1] == "Reference" and p[2] == ref for p in kids(f, "property")))
        at = [float(v) for v in kid(f, "at")[1:]]
        out = {}
        for p in kids(f, "pad"):
            q = kid(p, "at")
            x, y = place.turn(float(q[1]), float(q[2]), at[2] if len(at) > 2 else 0)
            out[p[1]] = (kid(p, "net")[-1], round(at[0] + x, 3), round(at[1] + y, 3))
        return out

    def test_real_board_stays_as_it_is(self):
        before = review.design(self.b)
        for f in plant.candidates(self.b, parse(self.text)):
            plant.spoil(self.b, f)
        self.assertEqual(review.design(self.b), before)

    def test_a_turned_part_agrees_with_the_copper(self):
        f, tree = self.pick("turned"), parse(self.text)
        ref = f.where[0]
        before = self.pads(tree, ref)
        bad, _ = plant.spoil(self.b, f)
        plant.draw(tree, f, bad)
        after = self.pads(tree, ref)
        self.assertEqual({v for v in before.values()}, {v for v in after.values()})        # each net is still at the same place, so every track ends where it did
        self.assertEqual(before["1"], after["2"])
        self.assertEqual(bad.parts[ref].pins["1"], self.b.parts[ref].pins["2"])

    def test_exchanged_labels_are_exchanged_on_the_board_too(self):
        f, tree = self.pick("legend"), parse(self.text)
        bad, _ = plant.spoil(self.b, f)
        old = {(t[1], *kid(t, "at")[1:3]) for t in kids(tree, "gr_text")}
        plant.draw(tree, f, bad)
        new = {(t[1], *kid(t, "at")[1:3]) for t in kids(tree, "gr_text")}
        self.assertEqual({t[0] for t in old - new}, set(f.words))
        self.assertEqual(len(new - old), 2)

    def test_labels_are_exchanged_at_the_right_one_of_two_neighbours(self):
        """The first version moved one word of each connector, and the pack contradicted itself. A reviewer noticed."""
        b = example("diffdrive-eth", "unused")
        text = (ROOT / "examples" / "diffdrive-eth" / "kicad" / "diffdrive-eth.kicad_pcb").read_text(encoding="utf-8")
        f = next(f for f in plant.candidates(b) if f.kind == "legend" and f.where == ["J2001"])
        tree = parse(text)
        bad, _ = plant.spoil(b, f)
        plant.draw(tree, f, bad)
        now = [(t[1], float(kid(t, "at")[1]), float(kid(t, "at")[2])) for t in kids(tree, "gr_text")]
        node = next(n for n in kids(tree, "footprint") if any(q[1] == "Reference" and q[2] == "J2001" for q in kids(n, "property")))
        dx, dy = float(kid(node, "at")[1]) - b.parts["J2001"].x, float(kid(node, "at")[2]) - b.parts["J2001"].y
        for ref, want in (("J1901", b), ("J2001", bad)):
            for q, name in want.parts[ref].labels.items():
                x, y = place.pad_xy(b.parts[ref], q)[0]
                here = [t for t in now if t[0] in ("5V", "A", "B", "GND") and math.dist(t[1:], (x + dx, y + dy)) < 6]
                near = min(here, key=lambda t: abs(t[1] - x - dx) if b.parts[ref].edge in "NS" else abs(t[2] - y - dy))          # a long word that stands upright has its middle further out
                self.assertEqual(near[0], name, f"{ref}.{q}")

    def test_a_wrong_value_or_part_leaves_no_trace_of_the_right_one(self):
        for kind in ("value", "part"):
            for f in (f for f in plant.candidates(self.b) if f.kind == kind):
                bad, hide = plant.spoil(self.b, f)
                old, new = self.b.parts[f.where[0]], bad.parts[f.where[0]]
                row = [l for l in review._tables(bad, hide).splitlines() if l.startswith((f"| {old.ref} |", f"### {old.ref} "))]
                self.assertTrue(any(new.value in l for l in row), f.what)
                self.assertNotIn(old.group, [l[3:] for l in review._calcs(bad, None, hide).splitlines() if l.startswith("## ")])
                if kind == "part":
                    self.assertNotIn(old.mpn, " ".join(row), f.what)

    def test_a_fault_is_recognised_as_people_write_it(self):
        """Two reviewers who had found theirs were called blind: 120 pF is 120p, and TXD1 is ETH_TXD1."""
        value = dict(kind="value", where=["C502"], words=["120p"])
        self.assertTrue(plant.found(finding(["C502"], what="C502 is 120 pF, ten times the 12 pF of C501"), value))
        self.assertFalse(plant.found(finding(["C502"], what="C502 is 12 pF and could be 15 pF"), value))
        self.assertTrue(plant.found(finding(["R602"], what="51 kΩ on CC2"), dict(kind="value", where=["R602"], words=["51k"])))
        self.assertFalse(plant.found(finding(["R602"], what="5.1 k is right, 0.1 W"), dict(kind="value", where=["R602"], words=["51k", "1"])))
        slit = dict(kind="slit", where=["ETH_TXD1"], words=["ETH_TXD1"])
        self.assertTrue(plant.found(finding(["GND plane", "U601.52"], what="a slot under TXD0 and TXD1"), slit))
        self.assertFalse(plant.found(finding(["GND plane"], what="a slot under the USB pair"), slit))

    def test_a_finding_must_be_about_the_fault(self):
        turned = dict(kind="turned", where=["D201"], words=["D201"])
        self.assertTrue(plant.found(finding(["D201"], what="the TVS is reversed"), turned))
        self.assertFalse(plant.found(finding(["D201"], what="clamps too high for the regulator"), turned))
        self.assertFalse(plant.found(finding(["D202"], what="reversed"), turned))
        slit = dict(kind="slit", where=["USB_DP", "USB_DM"], words=["USB_DP", "USB_DM", "USB"])
        self.assertTrue(plant.found(finding(["In1.Cu"], what="the ground plane is split under the USB pair"), slit))
        self.assertFalse(plant.found(finding(["J1"], what="USB has no fuse"), slit))
        part = dict(kind="part", where=["U301"], words=["AP63205WU-7"])
        self.assertTrue(plant.found(finding(["U301.6"], what="AP63205WU-7 gives 5 V on the 3.3 V supply"), part))
        self.assertFalse(plant.found(finding(["U301"], what="input capacitor too far away"), part))

    def test_two_reviewers_get_different_kinds(self):
        tree = parse(self.text)
        for key in "abcdefgh":
            one = plant.choose(self.b, tree, key)
            two = plant.choose(self.b, tree, key + "2", [one.what], [one.kind])
            self.assertNotEqual(one.kind, two.kind)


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

    def test_a_dead_server_does_not_hold_up_the_build(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(shapes, "CACHE", Path(d)), mock.patch.object(shapes.library, "share", lambda: Path("/nowhere")), \
                mock.patch.object(shapes.urllib.request, "urlopen", side_effect=shapes.urllib.error.URLError("timed out")) as ask:
            _, lost = shapes.gather(ROOT / "examples/diffdrive-eth/kicad/diffdrive-eth.kicad_pcb", "10.0.8")
            self.assertGreater(len(lost), 20)
            self.assertLess(ask.call_count, 10)

    def test_a_users_own_body_survives_a_build(self):
        with tempfile.TemporaryDirectory() as d:
            b = example("rp2040-can", d)
            mine = Path(d) / "3d" / "clip.step"
            mine.parent.mkdir()
            mine.write_text("mine")
            shapes.choose(b, Path(d))
            self.assertTrue(mine.exists())

    def test_examples_name_only_bodies_that_exist(self):
        """The board file points into 3d/ for the bodies KiCad lacks, and never at EasyEDA's."""
        for pcb in (ROOT / "examples").glob("*/kicad/*.kicad_pcb"):
            for rel in set(re.findall(r'\(model\s+"\$\{KIPRJMOD\}/([^"]+)"', pcb.read_text(encoding="utf-8"))):
                self.assertTrue((pcb.parent / rel).exists(), f"{pcb.name}: {rel}")
                self.assertNotIn("easyeda", rel)


if __name__ == "__main__":
    unittest.main()
