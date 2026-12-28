"""The check before the layout: fingerprints of blocks, who has passed them, and what a change brings back."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from boardc import build, circuit, review

ROOT = Path(__file__).resolve().parents[1]


def example(name):
    return build.load(ROOT / "examples" / name)


class Fingerprints(unittest.TestCase):
    def test_the_same_circuit_is_known_on_another_board(self):
        """Other names, other references, the same parts and wires."""
        a, b = circuit.blocks(example("esp32s3-rs485")), circuit.blocks(example("stm32g4-sensor"))
        self.assertEqual(a["Power entry 9-14.5 V"], b["Power entry 9-14.5 V"])
        self.assertNotEqual(a[circuit.LINKS], b[circuit.LINKS])

    def test_a_change_brings_back_its_own_block_only(self):
        b = example("stm32g4-sensor")
        before = circuit.blocks(b)
        r = next(p for p in b.parts.values() if p.ref[0] == "R" and p.group == "CAN bus")
        r.value = "777"
        after = circuit.blocks(b)
        self.assertEqual({t for t in before if before[t] != after[t]}, {"CAN bus"})

    def test_a_wire_to_another_pin_is_a_change(self):
        b = example("stm32g4-sensor")
        before = circuit.blocks(b)
        u = next(p for p in b.parts.values() if p.mpn == "TCAN3414DR")
        q = {x.name: x.number for x in u.sym.pins}
        u.pins[q["STB"]] = "+3V3"
        self.assertNotEqual(before["CAN bus"], circuit.blocks(b)["CAN bus"])

    def test_the_examples_are_checked(self):
        for name in ("diffdrive-eth", "stm32g4-sensor", "esp32s3-rs485", "rp2040-can", "pocket-robot"):
            self.assertEqual(circuit.due(example(name)), (False, {}), name)


class Due(unittest.TestCase):
    """What an independent reviewer still has to look at. A block that passed on another board is no reason to skip it on this one."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.b = example("esp32s3-rs485")
        self.b.name, self.b.folder = "somebody-elses-board", Path(self.tmp.name) / "board"
        (self.b.folder / "review").mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def log(self, *rounds):
        review._save(self.b, dict(rounds=list(rounds)))

    def round(self, whole=True, caught=True, findings=(), **kw):
        b = self.b
        return dict(dict(n=1, scope="circuit", whole=whole, design="d", copper="", caught=caught, caught_by="x", planted="x", reviewer="x", started="2026-01-01", checked=[], not_checked=[], parts={}, carried={},
                         blocks=circuit.blocks(b), loads=circuit.loads(b), home={p.ref: p.group for p in b.parts.values()}, findings=list(findings)), **kw)

    def test_a_new_board_of_old_blocks_is_looked_at_as_a_whole(self):
        sigs = circuit.blocks(self.b)
        self.assertGreater(sum(s in circuit.seen(self.b) for s in sigs.values()), 5)          # every one of them passed somewhere
        whole, what = circuit.due(self.b)
        self.assertTrue(whole)
        self.assertEqual(set(what), set(sigs))

    def test_one_attentive_look_at_everything_is_enough(self):
        self.log(self.round())
        self.assertEqual(circuit.due(self.b), (False, {}))

    def test_a_look_that_missed_the_planted_fault_or_saw_only_a_part_is_not(self):
        for r in (self.round(caught=False), self.round(whole=False)):
            self.log(r)
            self.assertTrue(circuit.due(self.b)[0])

    def test_a_change_brings_back_its_block_with_its_neighbours(self):
        self.log(self.round())
        next(p for p in self.b.parts.values() if p.ref[0] == "R" and p.group == "RS-485").value = "777"
        self.assertEqual(circuit.due(self.b), (False, {"RS-485": "new or changed"}))
        near = circuit.neighbours(self.b, ["RS-485"])
        self.assertIn("ESP32-S3 module", near)
        self.assertNotIn("RS-485", near)
        self.assertNotIn("Power entry 9-14.5 V", near)

    def test_the_same_block_under_more_load_is_a_new_question(self):
        self.log(self.round())
        net = next(n for n in self.b.nets.values() if n.name == "+3V3")
        net.amps *= 3
        whole, what = circuit.due(self.b)
        self.assertFalse(whole)
        self.assertTrue(any("when it was checked" in why for why in what.values()), what)

    def test_a_board_that_is_mostly_new_is_another_board(self):
        self.log(self.round())
        for p in self.b.parts.values():
            if p.ref[0] in "RC":
                p.value = "777"
        self.assertTrue(circuit.due(self.b)[0])

    def test_a_fault_from_another_board_keeps_it_open(self):
        self.log(self.round())
        log = review._log(self.b)
        log["carried"] = [dict(id="other/1.1", what="x", evidence="y", grade="dead", parts=[])]
        self.assertEqual([c["id"] for c in review.unheard(log)], ["other/1.1"])
        log["rounds"][0]["carried"] = {"other/1.1": "does not apply"}
        self.assertEqual(review.unheard(log), [])


class Book(unittest.TestCase):
    """Who has passed what."""

    def round(self, findings=(), caught=True):
        return dict(n=1, scope="circuit", caught=caught, blocks={"A": "aaaa", "B": "bbbb", circuit.LINKS: "llll"}, home={"R1": "A", "U2": "B"}, findings=list(findings))

    def test_an_attentive_reviewer_passes_every_block(self):
        self.assertEqual(set(circuit.passed(dict(rounds=[self.round()]))[0]), {"aaaa", "bbbb", "llll"})

    def test_a_reviewer_who_missed_the_planted_fault_passes_nothing(self):
        self.assertEqual(circuit.passed(dict(rounds=[self.round(caught=False)]))[0], {})

    def test_a_real_fault_keeps_its_block_out(self):
        f = dict(where=["R1.2"], grade="degraded", what="x", answer="fixed")
        good, bad = circuit.passed(dict(rounds=[self.round([f])]))
        self.assertEqual((set(good), bad), ({"bbbb", "llll"}, {"aaaa"}))

    def test_a_fault_that_was_cured_in_the_block_beside(self):
        """The supply input was right, and the switch behind it let a short through. A later reviewer passed the input as it was."""
        f = dict(where=["R1.2"], grade="degraded", what="x", answer="fixed")
        good, bad = circuit.passed(dict(rounds=[self.round([f]), self.round()]))
        self.assertEqual((set(good), bad), ({"aaaa", "bbbb", "llll"}, set()))
        self.assertEqual(circuit.passed(dict(rounds=[self.round(), self.round([f])]))[1], {"aaaa"})
        self.assertEqual(circuit.passed(dict(rounds=[self.round([f]), self.round(caught=False)]))[1], {"aaaa"}, "a reviewer who missed the planted fault cures nothing")

    def test_an_open_finding_passes_nothing_yet(self):
        self.assertEqual(circuit.passed(dict(rounds=[self.round([dict(where=["R1"], grade="untidy", what="x")])]))[0], {})

    def test_a_fault_that_is_nowhere_belongs_to_the_connections(self):
        f = dict(where=["the board"], grade="dead", what="x", answer="fixed")
        self.assertEqual(circuit.passed(dict(rounds=[self.round([f])]))[1], {"llll"})


class Answers(unittest.TestCase):
    def test_an_answer_is_heard_although_the_board_has_changed_since(self):
        """The designer fixed the fault before the answer was read. The log must still say that it applied."""
        with tempfile.TemporaryDirectory() as tmp:
            b = example("stm32g4-sensor")
            b.folder = Path(tmp)
            (b.folder / "review").mkdir()
            q = dict(id="other/1.1", what="x", evidence="y", grade="degraded", parts=["BAT54S,215"])
            review._save(b, dict(rounds=[dict(n=3, design="old", copper="c", caught=True, caught_by="x", planted="x", reviewer="x", started="2026-01-01", checked=[], not_checked=[], parts={}, carried={}, findings=[])], carried=[q]))
            (b.folder / "answers.json").write_text(json.dumps(dict(answers=[dict(id="other/1.1", applies=True, where=["Q201.4", "nonsense"], evidence="page 1")])))
            self.assertEqual([c["id"] for c in review.hear(b, b.folder / "answers.json")], ["other/1.1"])
            f, = review._log(b)["rounds"][-1]["findings"]
            self.assertEqual((f["id"], f["where"]), ("3.1", ["Q201.4"]))                       # so that it finds its block, and from there the next board


class PastFaults(unittest.TestCase):
    def test_an_inherited_fault_is_told_in_the_words_of_its_board(self):
        """The motor board was listed with a battery and a charger that it does not have."""
        for kind, rows in json.loads(circuit.SHIPPED.read_text())["found"].items():
            for name, what in rows:
                if name in ("diffdrive-eth", "stm32g4-sensor", "esp32s3-rs485"):
                    self.assertNotIn("without USB, meets not only C402", what, kind)


class Travel(unittest.TestCase):
    def test_an_inherited_fault_travels_on_and_does_not_come_home(self):
        """The sensor board inherited a fault of the robot. The ESP32 board has the same input, and was never asked, because the fault had lost its place."""
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            for n in ("stm32g4-sensor", "esp32s3-rs485", "pocket-robot"):
                shutil.copytree(ROOT / "examples" / n, Path(tmp) / n, ignore=shutil.ignore_patterns("kicad", "fab", "review", "*.html"))
                (Path(tmp) / n / "review").mkdir()
            b = build.load(Path(tmp) / "stm32g4-sensor")
            f = dict(id="3.1", where=["Q201"], grade="degraded", answer="fixed", source="pocket-robot/6.1", what="x", evidence="y")
            self.assertEqual(review.carry(b, f), ["esp32s3-rs485"])
            log = review._log(build.load(Path(tmp) / "esp32s3-rs485"))
            self.assertEqual([(c["id"], c["source"]) for c in log["carried"]], [("stm32g4-sensor/3.1", "pocket-robot/6.1")])
            f["id"] = "4.1"                                                            # the same fault by another way
            self.assertEqual(review.carry(b, f), [])

    def test_a_rule_of_the_bench_answers_for_the_other_boards(self):
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            for n in ("stm32g4-sensor", "esp32s3-rs485", "rp2040-can"):
                shutil.copytree(ROOT / "examples" / n, Path(tmp) / n, ignore=shutil.ignore_patterns("kicad", "fab", "review", "*.html"))
                (Path(tmp) / n / "review").mkdir()
            b = build.load(Path(tmp) / "stm32g4-sensor")
            f = dict(id="5.1", where=["Q201"], grade="degraded", answer="fixed", what="x", evidence="y", rule="a short to ground")
            self.assertEqual(review.carry(b, f), [])                                    # the bench asks it there, and it is met
            asked = review._log(build.load(Path(tmp) / "esp32s3-rs485"))["carried"][0]
            self.assertIn("No agent was asked", asked["answer"]["evidence"])
            self.assertEqual(review.unheard(review._log(build.load(Path(tmp) / "esp32s3-rs485"))), [])
            self.assertEqual(review.carry(b, dict(f, id="5.2", rule="words that no demand has")), ["esp32s3-rs485"])
            self.assertIn(b.parts["J801"].mpn, {p.mpn for p in build.load(Path(tmp) / "rp2040-can").parts.values()})
            self.assertEqual(review.carry(b, dict(f, id="5.3", where=["J801", "U401"], rule="")), [], "a terminal block is no reason")


class Pack(unittest.TestCase):
    def test_the_pack_does_not_betray_its_fault(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(review, "PACKS", Path(tmp) / "packs"), mock.patch.object(circuit.datasheets, "gather", lambda b, out, only=None: ({}, [])):
            b = example("pocket-robot")
            b.folder = Path(tmp) / "board"
            (b.folder).mkdir()
            (b.folder / "board.py").write_text((ROOT / "examples/pocket-robot/board.py").read_text())
            hidden_in = set()
            for _ in range(6):
                c = copy.deepcopy(b)
                folder, n, whole, new = circuit.pack(c, again=True)
                self.assertTrue(whole)
                fault = json.loads((b.folder / "review/keys" / f"{n}.json").read_text())
                text = "\n".join(p.read_text() for p in folder.glob("*.md"))
                self.assertNotIn(fault["what"], text)
                hidden_in.add(b.parts[fault["where"][0]].group)
                right = fault["what"].rpartition(" instead of ")[2].removeprefix("a ") if fault["kind"] == "part" else None
                if right and sum(p.mpn == right for p in b.parts.values()) == 1:
                    self.assertNotIn(right, text)
                log = review._log(b)
                log["rounds"][-1].update(findings=[], planted=fault["what"], caught=True, caught_by="x", reviewer="x", checked=[], not_checked=[], parts={}, carried={})
                review._save(b, log)
            self.assertGreater(len(hidden_in), 1)

    def test_the_brief_tells_the_past_of_every_block(self):
        """Where it passed, what it had to stand there and what it has to stand here, and how such blocks have failed."""
        b = example("pocket-robot")
        past = circuit._past(b, set())
        self.assertEqual(set(past), set(circuit.blocks(b)) - {circuit.LINKS})
        before, here, faults = past["Battery connector"]
        self.assertIn("pocket-robot", before)
        self.assertIn("1.75 A", here)
        self.assertTrue(any("wrong way round" in f for f in faults), faults)
        self.assertFalse(any("wrong way round" in f for f in circuit._past(b, {"wrong way round"})["Battery connector"][2]))

    def test_a_planted_part_does_not_shift_the_other_names(self):
        """One of two equal parts was exchanged, so the pack had one line more than the board, and every name after it slipped."""
        b = example("stm32g4-sensor")
        f = next(f for f in circuit.plant.candidates(b) if f.kind == "part" and "BAT54C" in f.what)
        bad, _ = circuit.plant.spoil(b, f)
        names = review._names(b, bad, f, list(circuit.datasheets.subjects(bad)))
        self.assertEqual({k: v for k, v in names.items() if k != v}, {"BAT54C": "BAT54S,215"})

    def test_open_pins_say_why(self):
        text = review._tables(example("diffdrive-eth"), (), placed=False)
        gates = text.split("### U1801")[1].split("###")[0]
        self.assertEqual(gates.count("if it is left over, it goes to ground"), 6)

    def test_a_planted_fault_does_harm(self):
        """A bleeder of 2.2k instead of 22k was called serious. The reviewer named it, doubted it for a quarter of an hour, and was right to."""
        for name in ("esp32s3-rs485", "pocket-robot", "diffdrive-eth"):
            b = example(name)
            for f in circuit.plant.candidates(b):
                if f.kind == "value" and f.where[0][0] == "R":
                    self.assertNotEqual(sorted(b.nets[n].kind for n in b.parts[f.where[0]].pins.values()), ["ground", "power"], f.what)

    def test_nobody_reviews_a_circuit_that_fails_on_the_bench(self):
        b = example("pocket-robot")
        del b.parts[next(p.ref for p in b.parts.values() if p.mpn == "BAT54S,215" and "VCELL_SENSE" in p.pins.values())]
        with self.assertRaisesRegex(build.Stop, "not finished"):
            circuit.pack(b)


if __name__ == "__main__":
    unittest.main()
