"""A circuit that the designer invents stands under the same eyes as a block of the library, and what nobody looks at is said aloud.

tests/boards/motor-one has a converter, a processor and a motor bridge that this tool had never seen: their cards were drafted by `boardc learn` and compared by hand. Each mistake
below passed every check before these rules existed, or would have."""
import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from boardc import Board, bench, blind, build, catalogue, learn, pen, sketch
from boardc.blocks import R, add
from boardc.model import DesignError

HERE = Path(__file__).resolve().parents[1]
OWN = HERE / "tests/boards/motor-one"


def part(b, mpn, nth=0):
    return [p for p in b.parts.values() if p.mpn == mpn or p.value == mpn][nth]


def drop(b, *refs):
    for r in refs:
        del b.parts[r]


def turn_round(p):
    (a, n), (z, m) = p.pins.items()
    p.pins = {a: m, z: n}


def said(b):
    r = bench.run(b)
    return "\n".join(b.problems() + ([] if r.ok else r.lines()) + build.on_paper(b, offline=True))


def small(**kw):
    b = Board("small", size=(60, 40), stackup="JLC04161H-7628", title="t", ambient=(0, 40), **kw)
    from boardc.blocks import buck, entry, stm32
    vin = entry(b, "VIN", v=(9.0, 12.6), amps=0.5, edge="W")
    v33 = buck(b, vin, "+3V3", amps=0.3, key="AP63203WU-7")
    m = stm32(b, "STM32G431CBT6", v33, hse_pins=("PF0", "PF1"), boot0="PB8", reset="PG10", boot=None)
    b.group("Own", "MCU")
    b.folder = None
    return b, m


class OwnCircuit(unittest.TestCase):
    def test_a_circuit_without_a_block_can_be_finished(self):
        self.assertEqual(said(build.load(OWN)), "")

    def test_mistakes_in_a_circuit_without_a_block(self):
        def feedback(b): part(b, "43.2k 1% 0603").value = "4.32k"
        def led_backwards(b): turn_round(part(b, "RUN"))
        def no_series_resistor(b): part(b, "220 1% 0603").value = "0.1"
        def bare_chip(b): drop(b, *[c.ref for c in b.parts.values() if c.ref[0] == "C" and any(n.ref == part(b, "DRV8871DDAR").ref for n in c.near)])
        def one_capacitor_less(b): drop(b, next(c.ref for c in b.parts.values() if any(n.other == "36" for n in c.near)))
        def input_capacitor_far_away(b): drop(b, next(c.ref for c in b.parts.values() if c.value == "10u" and c.group == "3.3 V converter"))
        def too_little_at_the_output(b): drop(b, *[c.ref for c in b.parts.values() if c.value == "22u"][:2])
        def boot_capacitor(b): next(c for c in b.parts.values() if set(c.pins.values()) == {"BOOT_SW", "SW"}).value = "10n"
        def debugger_crossed(b):
            j = part(b, "SWD")
            j.pins["2"], j.pins["4"] = j.pins["4"], j.pins["2"]
        def speed_divider(b): part(b, "1k 1% 0603").value = "100k"
        def limit_resistor(b): part(b, "24k 1% 0603").value = "2.4k"
        for change, word in ((feedback, r"rail \+3V3"), (led_backwards, "can light up"), (no_series_resistor, "is not overdriven"), (bare_chip, "a capacitor of its own at VM"),
                             (one_capacitor_less, "a capacitor of its own at \\+3V3"), (input_capacitor_far_away, "10 uF at VIN"), (too_little_at_the_output, "4 x 22 uF"), (boot_capacitor, "from BOOT to SW"),
                             (debugger_crossed, "CLK reaches the pin that listens to it. it ends at U401 PA13"), (speed_divider, "half way"), (limit_resistor, "15 k or more")):
            with self.subTest(change.__name__):
                b = build.load(OWN)
                change(b)
                self.assertRegex(said(b), word)

    def test_an_electrolytic_capacitor_turned_round(self):
        """Its rating never reached the part, so nobody asked, on any board."""
        b = build.load(HERE / "boardc/template")
        turn_round(next(p for p in b.parts.values() if p.symbol == "Device:C_Polarized"))
        self.assertRegex(said(b), "100u 35V\\) voltage")

    def test_an_i2c_bus_needs_a_pull_up_that_suits_it(self):
        for ohm, good in (("4.7k", True), ("47", False), ("47k", False), ("", False)):
            with self.subTest(ohm):
                b, m = small()
                for n in ("SDA", "SCL"):
                    if ohm:
                        R(b, ohm, "+3V3", n)
                m.i2c("bus", "SDA", "SCL")
                got = [d for d in bench.principles(b, bench.Circuit(b)) if d.id == "pull-up"]
                self.assertEqual([d.ok for d in got], [good, good], got)

    def test_sda_on_scl(self):
        b = build.load(HERE / "examples/greenhouse")
        j = part(b, "AIR")
        j.pins["3"], j.pins["4"] = j.pins["4"], j.pins["3"]
        self.assertRegex(said(b), "SDA.* meets .*SCL|SCL.* meets .*SDA")

    def test_a_crystal_with_other_capacitors(self):
        b = build.load(HERE / "examples/rp2040-can")
        for p in b.parts.values():
            if p.ref[0] == "C" and p.value.endswith("p"):
                p.value = "33p"
        self.assertRegex(said(b), "give the load that it was cut for")

    def test_a_pin_header_is_wired_by_hand_too(self):
        """The same circuit was stopped behind a JST plug, and passed behind a row of pins."""
        for key in ("B2B-XH-A", "PZ254V-11-02P"):
            with self.subTest(key):
                b, m = small()
                add(b, "J", key, {"1": "GND", "2": "SENSE"}, labels={"1": "GND", "2": "OUT"}, value="SENSOR")
                m.fix({"ADC1_IN1": "SENSE"})
                self.assertRegex("\n".join(d.how for d in bench.principles(b, bench.Circuit(b)) if not d.ok), "it goes straight to STM32G431CBT6")
        self.assertFalse(bench.wired(next(p for p in small()[0].parts.values() if p.value == "SWD")), "a debugger brings its own cable")

    def test_a_board_that_is_dark_on_one_supply_alone(self):
        b = build.load(HERE / "tests/boards/pump")
        drop(b, next(p.ref for p in b.parts.values() if p.mpn == "SS14" and "+12V" in p.pins.values()))
        self.assertRegex(said(b), "wakes up on one supply alone")

    def test_an_answer_with_a_reason_is_accepted(self):
        b = build.load(OWN)
        u = part(b, "STM32F103C8T6")
        drop(b, next(c.ref for c in b.parts.values() if any(n.other == "36" for n in c.near)))
        b.answer(u.ref, "decouple", "pins 35 and 48 share one capacitor on this very small board")
        self.assertEqual(said(b), "")

    def test_a_card_from_memory_is_no_card(self):
        """The mark "memory" stood in the list of parts and nothing read it. One of the four figures behind it was wrong: 55 K/W, where the datasheet says 58.4."""
        for change, word in ((lambda k: k.update(doc="ST datasheet"), "names no page"), (lambda k: k.update(draft=True), "it is a draft that a machine read")):
            b = build.load(OWN)
            cards = copy.deepcopy(bench.cards((OWN / "cards.toml",)))
            change(cards["STM32F103C8T6"])
            with mock.patch.object(bench, "cards", lambda extra=(): cards):
                self.assertRegex(said(b), word)
        b = build.load(OWN)
        entry = {**catalogue.table()["STM32F103C8T6"], "theta": 55.0, "seen": "memory"}
        with mock.patch.dict(catalogue.table(), {"STM32F103C8T6": entry}):
            self.assertRegex(said(b), 'theta: seen = "memory"')
        self.assertEqual([k for k in catalogue.shipped() if isinstance(catalogue.table()[k], dict) and catalogue.table()[k].get("seen") == "memory"], [])

    def test_the_bench_does_not_say_all_met_while_the_board_is_too_hot(self):
        import contextlib
        import io

        from boardc import cli
        with tempfile.TemporaryDirectory() as t:
            shutil.copytree(OWN, Path(t) / "b")
            f = Path(t) / "b/board.py"
            f.write_text(f.read_text().replace("size=(80, 60)", "size=(45, 35)"))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(cli.main(["bench", str(Path(t) / "b")]), 1)
        self.assertIn("Not finished:\n  - heat:", out.getvalue())
        self.assertNotIn("All met", out.getvalue())

    def test_a_choice_names_what_else_there_was(self):
        b = build.load(OWN)
        with self.assertRaises(DesignError):
            b.chose("motor bridge", "DRV8871DDAR", {})
        with self.assertRaises(DesignError):
            b.chose("motor bridge", "L298N", {"DRV8833PWPR": "too low a voltage"})
        self.assertEqual(learn.untested(b), [])
        self.assertIn("L298N", learn.untested(build.load(HERE / "examples/diffdrive-eth")))


class Blind(unittest.TestCase):
    def test_what_nobody_would_notice_is_listed(self):
        """81 checks passed on this board. They say nothing about its 1 k in series with the potentiometer."""
        every = blind.look(OWN, workers=2)
        open_ = "\n".join(blind.lines(every))
        self.assertRegex(open_, r"\d+ mistakes tried, \d+ noticed")
        self.assertRegex(open_, r"R601 \(1k, Speed input\) ten times smaller")
        self.assertNotRegex(open_, "D701", "an LED that is turned round is noticed now")
        self.assertGreater(sum(bool(m.by) for m in every) / len(every), 0.55)

    def test_a_mistake_is_made_on_a_copy(self):
        b = build.load(OWN)
        was = {r: (dict(p.pins), p.value) for r, p in b.parts.items()}
        for m in blind.mistakes(b, every=True):
            blind.make(b, m)
        self.assertEqual({r: (dict(p.pins), p.value) for r, p in b.parts.items()}, was)


class Learn(unittest.TestCase):
    TI = """6.1 Absolute Maximum Ratings
over operating free-air temperature range (unless otherwise noted) (1)
                                                                     MIN                 MAX                UNIT
Power supply voltage (VM)                                            -0.3                 50                  V
Logic input voltage (IN1, IN2)                                       -0.3                  7                  V
Continuous phase node pin voltage (OUT1, OUT2)                       -0.7              VM + 0.7               V
Output current (100% duty cycle)                                      0                   3.5                 A
6.3 Recommended Operating Conditions
                                                                     MIN                 MAX           UNIT
VM               Power supply voltage                                 6.5                   45           V
"""
    WINBOND = """9.1 Absolute Maximum Ratings (1)
PARAMETERS                                SYMBOL                   CONDITIONS                    RANGE                 UNIT
Supply Voltage                            VCC                                                     -0.6 to 4.6              V
Voltage Applied to Any Pin                VIO                Relative to Ground                   -0.6 to VCC+0.4          V
"""
    DOTS = """13.1   Absolute Maximum Ratings
VDD.............................................................................7.0V
All inputs and outputs w.r.t. VSS ........................................ -0.6V to VDD +1.0V
"""

    def limits(self, text, names, supply, section="abs"):
        learn.rows.cache_clear()
        with mock.patch.object(learn, "paged", lambda path, layout=True: ["", text]):
            return learn.limits(learn.rows("x"), section, names, supply)

    def test_tables_of_three_makers(self):
        names = ["GND", "IN1", "IN2", "ILIM", "VM", "OUT1", "OUT2"]
        got, pages, _ = self.limits(self.TI, names, "VM")
        self.assertEqual(got, {"VM": [-0.3, 50.0], "IN1": [-0.3, 7.0], "IN2": [-0.3, 7.0], "OUT1": [-0.7, "VM+0.7"], "OUT2": [-0.7, "VM+0.7"]})
        self.assertEqual(pages, {2})
        self.assertEqual(self.limits(self.TI, names, "VM", "run")[0], {"VM": [6.5, 45.0]})
        self.assertEqual(self.limits(self.WINBOND, ["~{CS}", "VCC", "GND"], "VCC")[0], {"VCC": [-0.6, 4.6], "*": [-0.6, "VCC+0.4"]})
        self.assertEqual(self.limits(self.DOTS, ["VDD", "VSS", "SCK"], "VDD")[0], {"VDD": [0.0, 7.0], "*": [-0.6, "VDD+1.0"]})

    def test_the_sheet_of_a_relative_is_noticed(self):
        """The shop's link for an STM32G431 leads to the sheet of the STM32G474."""
        page = ["STM32G474xB STM32G474xC STM32G474xE\nArm Cortex-M4 32b MCU+FPU, 170 MHz"]
        self.assertFalse(learn.speaks_of(page, "STM32G431CBT6"))
        self.assertTrue(learn.speaks_of(page, "STM32G474CBT6"))
        self.assertEqual([learn.base(x) for x in ("DRV8871DDAR", "W25Q16JVSSIQ", "ESP32-S3-WROOM-1-N8R2")], ["DRV8871", "W25Q16", "ESP32-S3"])

    def test_symbols_are_found_by_order_name(self):
        for name, sym in (("STM32F103C8T6", "MCU_ST_STM32F1:STM32F103C8Tx"), ("DRV8871DDAR", "Driver_Motor:DRV8871DDA"), ("W25Q16JVSSIQ", "Memory_Flash:W25Q16JVSS")):
            self.assertEqual(learn.symbols(name)[0], sym)
        self.assertEqual(learn.symbols("XX9999ZZ"), [])

    def test_the_draft_has_to_be_read_by_somebody(self):
        learn.rows.cache_clear()
        with mock.patch.object(learn, "paged", lambda path, layout=True: ["", self.TI]):
            part_, card, _ = learn.draft("DRV8871DDAR", None, "Driver_Motor:DRV8871DDA", "x")
        import tomllib
        k = tomllib.loads(card)["DRV8871DDAR"]
        self.assertTrue(k["draft"])
        self.assertEqual((k["abs"]["VM"], k["doc"].endswith("p. 2")), ([-0.3, 50.0], True))
        self.assertEqual(tomllib.loads(part_)["DRV8871DDAR"]["symbol"], "Driver_Motor:DRV8871DDA")

    def test_resistor_names(self):
        self.assertEqual([learn._digits(x) for x in (43200, 10000, 120, 49.9, 4.99, 1e6, 12345)], ["4322", "1002", "1200", "499J", "499K", "1004", ""])


class Sketch(unittest.TestCase):
    def test_a_sketch_is_a_whole_board(self):
        """An empty page with 180 parts is why large boards were left to the automatic layout, and that one cannot be edited."""
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "b"
            shutil.copytree(OWN, f)
            sketch.write(f, log=lambda s: None)
            text = (f / "layout.py").read_text()
            b = build.load(f)
            p = pen.draw(b, lambda s: None)
            self.assertEqual(p.faults(), [])
            self.assertIn('p.step("Motor driver", "found by the placer. Say why, or change it")', text)
            was = json.loads((f / "placement.json").read_text())["parts"]
            self.assertTrue(all(abs(b.parts[r].x - q[0]) < 1e-3 for r, q in was.items() if r in b.parts))
            with self.assertRaises(build.Stop):
                sketch.write(f)                              # a drawing belongs to its designer

    def test_a_detour_is_named(self):
        b = Board("two", size=(40, 30), stackup="JLC04161H-7628", holes=None)
        b.group("All")
        fp = "Resistor_SMD:R_0603_1608Metric"
        b.part("R1", "Device:R", "1k", fp, {"1": "A", "2": "B"}), b.part("R2", "Device:R", "1k", fp, {"1": "B", "2": "A"})
        p = pen.Pen(b)
        p.place(R1=(8, 10), R2=(20, 10))
        p.track("B", "R1.2", (8.8, 28), (19.2, 28), "R2.1"), p.track("A", "R1.1", (7.2, 6), (20.8, 6), "R2.2")
        self.assertRegex("\n".join(t for _, t, _, _ in sketch.weak(p)), r"B takes 4\d mm where 1\d would do")

    def test_cooling_vias_fit_into_a_small_pad(self):
        b = build.load(HERE / "examples/pocket-robot")
        data = json.loads((HERE / "examples/pocket-robot/placement.json").read_text())
        p = pen.Pen(b)
        p.place(**{r: tuple(q) for r, q in data["parts"].items() if r in b.parts and not b.parts[r].fixed})
        b.keep = data
        with mock.patch.object(p, "_picks", lambda: data["picks"]):
            p.cool("U401")
        self.assertEqual([t for kind, t, _, _ in p.map().clashes() if kind == "short"], [])
        self.assertGreaterEqual(len(p.vias), 4)


if __name__ == "__main__":
    unittest.main()
