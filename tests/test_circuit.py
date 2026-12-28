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

    def test_reviewed_boards_need_no_new_check(self):
        for name in ("diffdrive-eth", "stm32g4-sensor", "esp32s3-rs485"):
            self.assertEqual(circuit.fresh(example(name)), [], name)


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
            (b.folder / "answers.json").write_text(json.dumps(dict(answers=[dict(id="other/1.1", applies=True, evidence="page 1")])))
            self.assertEqual([c["id"] for c in review.hear(b, b.folder / "answers.json")], ["other/1.1"])
            self.assertEqual([f["id"] for f in review._log(b)["rounds"][-1]["findings"]], ["3.1"])


class Pack(unittest.TestCase):
    def test_the_pack_does_not_betray_its_fault(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(review, "PACKS", Path(tmp) / "packs"), mock.patch.object(circuit.datasheets, "gather", lambda b, out, only=None: ({}, [])):
            b = example("pocket-robot")
            b.folder = Path(tmp) / "board"
            (b.folder).mkdir()
            (b.folder / "board.py").write_text((ROOT / "examples/pocket-robot/board.py").read_text())
            with mock.patch.object(circuit, "proven", lambda b: {}):
                for _ in range(3):
                    c = copy.deepcopy(b)
                    folder, n, new = circuit.pack(c)
                    fault = json.loads((b.folder / "review/keys" / f"{n}.json").read_text())
                    text = "\n".join(p.read_text() for p in folder.glob("*.md"))
                    self.assertNotIn(fault["what"], text)
                    right = fault["what"].rpartition(" instead of ")[2].removeprefix("a ") if fault["kind"] == "part" else None
                    if right and sum(p.mpn == right for p in b.parts.values()) == 1:
                        self.assertNotIn(right, text)
                    log = review._log(b)
                    log["rounds"][-1].update(findings=[], planted=fault["what"], caught=True, caught_by="x", reviewer="x", checked=[], not_checked=[], parts={}, carried={})
                    review._save(b, log)

    def test_a_planted_part_does_not_shift_the_other_names(self):
        """One of two equal parts was exchanged, so the pack had one line more than the board, and every name after it slipped."""
        b = example("stm32g4-sensor")
        f = next(f for f in circuit.plant.candidates(b) if f.kind == "part" and "BAT54C" in f.what)
        bad, _ = circuit.plant.spoil(b, f)
        names = review._names(b, bad, f, list(circuit.datasheets.subjects(bad)))
        self.assertEqual({k: v for k, v in names.items() if k != v}, {"BAT54C": "BAT54S,215"})

    def test_nobody_reviews_a_circuit_that_fails_on_the_bench(self):
        b = example("pocket-robot")
        del b.parts[next(p.ref for p in b.parts.values() if p.mpn == "BAT54S,215" and "VCELL_SENSE" in p.pins.values())]
        with self.assertRaisesRegex(build.Stop, "not finished"):
            circuit.pack(b)


if __name__ == "__main__":
    unittest.main()
