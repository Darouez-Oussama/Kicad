"""Wrong designs that must not get past the desk.

Each is one change to a good board, and most of them were once made by somebody who meant well. Nine of them passed every check of this tool until it was asked whether the
board does its job, and not only how it fails. When a mistake is found by a reviewer, on the bench or at a user's, it is added here first, and then the tool is changed."""
import tempfile
import unittest
from pathlib import Path

from boardc import bench, build, circuit, fab, library, needs, plant, sheets
from boardc.sexp import kid
from boardc.model import DesignError

HERE = Path(__file__).resolve().parents[1]
CARDS = """
[IRF540NSTRLPBF]
doc = "Infineon IRF540NS, p. 1 and 2"
model = "nmos"
vds = 100.0
vgs = 20.0
vth = 4.0
rds = 0.044
watts = 2.0
"""


def named(b, group, letter):
    return [p for p in b.parts.values() if p.group == group and p.ref[0] == letter]


def swap(p, a, z):
    p.pins = {q: {a: z, z: a}.get(n, n) for q, n in p.pins.items()}


def without_flyback(b):
    for p in named(b, "Pump switch", "D"):
        del b.parts[p.ref]


def flyback_reversed(b):
    swap(named(b, "Pump switch", "D")[0], "+12V", "PUMP_SW")


def gate_pulled_up(b):
    swap(next(p for p in named(b, "Pump switch", "R") if "GND" in p.pins.values()), "GND", "+3V3")


def gate_floats(b):
    del b.parts[next(p.ref for p in named(b, "Pump switch", "R") if "GND" in p.pins.values())]


def other_switch(b, mpn):
    first, *more = named(b, "Pump switch", "Q")
    first.mpn = first.value = mpn
    for p in more:
        del b.parts[p.ref]


def small_transistor(b):
    other_switch(b, "BSS138")


def transistor_for_ten_volts(b):
    other_switch(b, "IRF540NSTRLPBF")


def plain_transistor(b):
    other_switch(b, "AO3400A")


def one_switch_instead_of_three(b):
    other_switch(b, "ZXMS6005DGTA")


def no_cut_off(b):
    del b.parts[next(p.ref for p in named(b, "Power entry 11.4-12.6 V", "Q") if p.mpn == "MMBT3906LT1G")]


def pump_and_fan_exchanged(b):
    a, z = (next(p for p in named(b, g, "R") if n in p.pins.values()) for g, n in (("Pump switch", "PUMP_ON"), ("Fan switch", "FAN_ON")))
    swap(a, "PUMP_ON", "FAN_ON"), swap(z, "PUMP_ON", "FAN_ON")


def bare_probe(b):
    wire, pin = "SOIL1_OUT", "SOIL1"
    for p in named(b, "Soil 1 input", "R") + named(b, "Soil 1 input", "D"):
        del b.parts[p.ref]
    named(b, "Soil 1 input", "J")[0].pins = {q: pin if n == wire else n for q, n in named(b, "Soil 1 input", "J")[0].pins.items()}


def weak_fuse(b):
    f = next(p for p in b.parts.values() if p.ref[0] == "F")
    f.mpn, f.value = "0451002.MRL", "2A fast 2410"


def hungry_pump(b):
    for q in b.outside:
        if q["at"] == "PUMP":
            q["start"] = q["amps"] = 2.0


def another_adapter(b):
    next(q for q in b.outside if "volts" in q and q["volts"][1] > 6)["volts"] = [21.6, 26.4]


def probe_for_five_volts(b):
    next(q for q in b.outside if q["at"] == "SOIL 1")["signal"] = [0, 5.0]


def plus_wire_without_a_limit(b):
    b.bare.pop("+12V")


def no_limit(b):
    pin = next(q for q in b.parts.values() if q.mpn == "TPS27S100BPWPR" and "PUMP_SW" in q.pins.values()).pins["13"]
    next(p for p in b.parts.values() if p.ref[0] == "R" and pin in p.pins.values()).value = "330"


def limit_below_the_start(b):
    b.sure["PUMP_SW"] = (1.5, "a resistor for a smaller pump")


def monitor_without_clamp(b):
    for p in [p for p in b.parts.values() if p.ref[0] == "D" and "PUMP_AMPS" in p.pins.values()]:
        del b.parts[p.ref]


def cut_off_without_its_diode(b):
    del b.parts[next(p.ref for p in named(b, "Power entry 11.4-12.6 V", "D") if p.mpn == "1N4148W")]


def small_adapter(b):
    next(q for q in b.outside if q["at"].startswith("+12V"))["amps"] = 3.5


def supply_in_a_screw_terminal(b):
    j = next(p for p in b.parts.values() if p.mpn == "PJ-102AH")
    j.symbol, j.footprint, j.mpn, j.pins = "Connector:Screw_Terminal_01x02", "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal", "1715721", {q: n for q, n in j.pins.items() if q != "3"}


MISTAKES = [                                     # what was done, what the tool has to say about it
    (without_flyback, "just been switched off"), (flyback_reversed, "PUMP gets"), (gate_pulled_up, "nobody drives it"), (gate_floats, "nobody drives it"),
    (small_transistor, "PUMP gets"), (transistor_for_ten_volts, "PUMP gets"), (pump_and_fan_exchanged, "called after it"), (bare_probe, "straight to"),
    (weak_fuse, "heats by"), (hungry_pump, "sized for 1 A"), (another_adapter, "21.6 to 26.4 V"), (probe_for_five_volts, "0 to 5 V"),
    (plain_transistor, "two wires of PUMP touch"), (one_switch_instead_of_three, "PUMP is blocked"), (no_cut_off, r"a source of (19|25.2) V on the \+12V connector"),
    (plus_wire_without_a_limit, "a short to ground at PUMP \\+ is limited"),
    (cut_off_without_its_diode, "base to emitter, backwards"), (small_adapter, "3.9 A when everything starts at once"),
    (supply_in_a_screw_terminal, r"wires in the PUMP terminal"),
]


class Mistakes(unittest.TestCase):
    def desk(self, change=None, where="tests/boards/pump"):
        """Everything that is said about a circuit before a second pair of eyes and before the layout."""
        with tempfile.TemporaryDirectory() as t:
            for f in ("board.py", "expect.toml"):
                (Path(t) / f).write_text((HERE / where / f).read_text())
            (Path(t) / "cards.toml").write_text(CARDS)
            b = build.load(t)
            if change:
                change(b)
            r = bench.run(b)
            return b.problems() + ([] if r.ok else r.lines()) + build.on_paper(b, offline=True)

    def test_the_good_boards_pass(self):
        self.assertEqual(self.desk(), [])
        self.assertEqual(self.desk(where="examples/greenhouse"), [])

    def test_no_mistake_passes(self):
        for change, word in MISTAKES:
            with self.subTest(change.__name__):
                said = self.desk(change)
                self.assertRegex("\n".join(said) or "nothing", word)

    def test_mistakes_with_a_protected_switch(self):
        """The same board with the blocks of this library: they can be used wrongly, too."""
        for change, word in ((no_limit, r"gives: [0-9.]+ of 5 A, with the plus wire of PUMP touches ground"), (limit_below_the_start, "sure to give"), (monitor_without_clamp, "PUMP_AMPS: 4.")):
            with self.subTest(change.__name__):
                self.assertRegex("\n".join(self.desk(change, "examples/greenhouse")) or "nothing", word)

    def test_two_motors_start_together(self):
        """Each motor could start alone. A robot that drives off starts both."""
        b = build.load(HERE / "examples/diffdrive-eth")
        for q in b.outside:
            if "MOTOR" in q["at"]:
                q["start"] = 1.8
        self.assertRegex("\n".join(build.on_paper(b, offline=True)), "LEFT MOTOR and RIGHT MOTOR start together with 3.6 A")

    def test_a_motor_lead_on_the_plus_of_the_battery(self):
        """Its current enters at the output and leaves through the lower transistor. A shunt in the supply never sees it."""
        b = build.load(HERE / "examples/diffdrive-eth")
        self.assertTrue(bench.run(b).ok)
        del b.parts[next(p.ref for p in b.parts.values() if p.mpn == "LM2903DR2G")]
        self.assertRegex("\n".join(bench.run(b).lines()), "takes 8 A from it until F1601 melts.*LEFT MOTOR M\\+ touches the plus")

    def test_a_connector_that_nobody_spoke_about(self):
        """The motor of one board was chosen to fit its driver. Nobody had asked the user."""
        with tempfile.TemporaryDirectory() as t:
            text = (HERE / "tests/boards/pump/expect.toml").read_text()
            (Path(t) / "board.py").write_text((HERE / "tests/boards/pump/board.py").read_text())
            (Path(t) / "expect.toml").write_text(text.replace('at = "PUMP"\nwhat', 'at = "PUMPE"\nwhat'))
            b = build.load(t)
        self.assertRegex("\n".join(b.need), "'PUMPE' names 0 connectors[\\s\\S]*nobody has said what will be connected to PUMP")

    def test_what_is_assumed_and_has_no_margin_reaches_the_order_sheet(self):
        b = build.load(HERE / "examples/pocket-robot")
        tight = needs.tight(b, bench.run(b).rows)
        self.assertTrue(any("MOTOR" in at and "0.286 A" in text for at, _, text in tight), tight)
        for q in b.outside:
            q["said"] = "user"
        self.assertEqual(needs.tight(b, bench.run(b).rows), [])

    def test_a_load_with_plenty_of_voltage_is_not_called_tight(self):
        """"RIGHT MOTOR gets 7.65 of 5.5 V" stood on an order sheet as a reason not to order."""
        b = build.load(HERE / "examples/diffdrive-eth")
        tight = needs.tight(b, bench.run(b).rows)
        self.assertEqual([text for _, _, text in tight if " gets " in text], [])
        self.assertTrue(any("start together with 3 A" in text for _, _, text in tight), tight)

    def test_the_order_sheet_says_what_was_assumed_and_asked(self):
        b = build.load(HERE / "examples/pocket-robot")
        page = "\n".join(fab.needs_page(b))
        self.assertRegex(page, r"\| LEFT MOTOR, RIGHT MOTOR \|.*\*\*assumed\*\*")
        self.assertRegex(page, r"\| USB-C \|.*given by the standard")
        self.assertRegex(page, r"- \[ \] .*motor", "the reviewers have asked about the motor each time")
        self.assertRegex(fab._reviewed(b), "The user has to confirm what this board stands or falls with: LEFT MOTOR")

    def test_a_reason_must_be_one(self):
        b = build.load(HERE / "examples/greenhouse")
        with self.assertRaises(DesignError):
            b.stands("SOIL1", "it is fine")

    def test_a_missing_part_can_be_planted(self):
        """What the review had never been measured on: a part that is not there. It must leave no gap in the numbers, and be found by its neighbours."""
        b = build.load(HERE / "tests/boards/pump")
        gone = {f.where[0]: f for f in plant.missing(b)}
        flyback = named(b, "Pump switch", "D")[0].ref
        self.assertIn(flyback, gone)
        self.assertFalse([r for r in gone if any(p.ref > r and p.ref[:-2] == r[:-2] for p in b.parts.values())])
        f = gone[flyback]
        says = lambda where, what: plant.found(dict(where=where, what=what, evidence="", fix=""), f.record())
        self.assertTrue(says(["J701", "Q701"], "There is no freewheeling diode across the pump"))
        self.assertFalse(says(["J701", "Q701"], "The switch does not switch on at 3.3 V"))
        self.assertFalse(says(["U401"], "There is no diode at the input of the regulator"))
        bad, hide = plant.spoil(b, f)
        self.assertNotIn(flyback, bad.parts)
        self.assertIn(flyback, b.parts)
        self.assertEqual(hide, {"Pump switch"})
        self.assertIn(b.name, circuit.load(b.folder).name)


class Figures(unittest.TestCase):
    SHEET = """
   Symbol      Parameter               Conditions          Min      Typ      Max     Units
   VGS(th)     Gate Threshold Voltage  ID=250uA            0.65     1.05     1.45      V
   RDS(ON)     On-Resistance           VGS=2.5V                      24       48      mohm
   ID          Drain current                                                 5.7       A
"""

    def test_a_typical_value_is_no_limit(self):
        self.assertTrue(sheets.only_typical(1.05, self.SHEET))
        self.assertTrue(sheets.only_typical(0.024, self.SHEET))
        for limit in (1.45, 0.048, 5.7, 0.65):
            self.assertFalse(sheets.only_typical(limit, self.SHEET), limit)

    def test_figures_are_found_as_people_print_them(self):
        self.assertTrue(sheets.printed(0.048, "48 mohm") and sheets.printed(-3.0, "-1.7  -2.3  -3") and sheets.printed(0.576, "0.5760"))
        self.assertFalse(sheets.printed(5.5, "15.5 V") or sheets.printed(3.6, "3.63 V"))

    def test_the_pages_of_a_card(self):
        self.assertEqual(sheets.pages("TI SLUS810K, p. 5 to 7, 17 and 30"), [5, 6, 7, 17, 30])


class KeepOuts(unittest.TestCase):
    """A common humidity sensor forbids tracks between its pads, close round each of them, on its own side only."""
    SENSOR = "Sensor_Humidity:Sensirion_DFN-4_1.5x1.5mm_P0.8mm_SHT4x_NoCentralPad"

    def test_a_keep_out_close_round_the_pads(self):
        from boardc import Board, pcb, route, rules
        (poly, sides, bans), = library.footprint(self.SENSOR).keepouts
        self.assertEqual((sides, bans), ((0,), {"tracks", "vias"}))
        b = Board("sensor", size=(20, 16), stackup="JLC2-1.6", title="t")
        u = b.part("U1", "Connector_Generic:Conn_01x04", "SHT40", self.SENSOR, {str(i): f"N{i}" for i in range(1, 5)})
        j = b.part("J1", "Connector_Generic:Conn_01x04", "h", "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical", {str(i): f"N{i}" for i in range(1, 5)})
        (u.x, u.y, u.rot), (j.x, j.y, j.rot) = (13, 8, 0), (4, 4, 0)
        said = []
        r = route.Router(b, rules.compile_rules(b), {})
        self.assertEqual(r.run_all(log=said.append), 0, said[-1:])
        w = pcb.Writer(b, {n: n for n in b.nets}, {}, {p.ref: ("s", "s", "s.kicad_sch") for p in b.parts.values()})
        w.footprint(u, None)
        zone = next(n for n in w.body[-1] if isinstance(n, list) and n[0] == "zone")
        self.assertEqual(kid(zone, "layer")[1], "F.Cu", "it forbids copper on its own side, not on the other one")


if __name__ == "__main__":
    unittest.main()
