"""The virtual bench, and a replay: every serious fault that 44 reviews found after the layout, put back into the circuit. The bench has to see each one before."""
import copy
import unittest
from pathlib import Path

from boardc import bench, build, spice

ROOT = Path(__file__).resolve().parents[1]
_KEEP = {}


def board(name):
    if name not in _KEEP:
        _KEEP[name] = build.load(ROOT / "examples" / name)
    return copy.deepcopy(_KEEP[name])


def drop(b, *refs):
    for r in refs:
        del b.parts[r]


def find(b, start, net=None):
    return next(p for p in b.parts.values() if (p.mpn.startswith(start) or p.ref == start) and (net is None or net in p.pins.values()))


def said(b):
    return "\n".join(bench.run(b).lines())


class Simulator(unittest.TestCase):
    def test_a_divider(self):
        r, = spice.solve([["* t", "V1 a 0 10", "R1 a b 1k", "R2 b 0 1k"]])
        self.assertAlmostEqual(r["b"], 5.0, 6)

    def test_a_circuit_that_cannot_be_solved_does_not_stop_the_others(self):
        good = ["* t", "V1 a 0 1", "R1 a 0 1k"]
        a, b, c = spice.solve([good, ["* t", "V1 a 0 5", "V2 a 0 3"], good])
        self.assertIn("error", b)
        self.assertAlmostEqual(c["a"], 1.0, 6)

    def test_ringing_is_followed_through_time(self):
        """A step on L and C without loss doubles. This is what a live plug does to a ceramic capacitor."""
        r, = spice.solve([["* t", "V1 a 0 PWL(0 0 1u 0 1.01u 5)", "L1 a b 1u", "R1 b c 1m", "C1 c 0 2u", ".tran 20n 30u"]])
        self.assertAlmostEqual(r["c"], 10.0, 1)


class Cards(unittest.TestCase):
    def test_the_cards_of_the_fuses_say_what_the_sheet_says(self):
        """Littelfuse 451 p. 2 and 466 p. 1, melting I2t in A2s. The older of two editions gives 0.6029 for 1 A: the lower one counts."""
        import tomllib
        cards = tomllib.loads((ROOT / "boardc/cards.toml").read_text(encoding="utf-8"))
        self.assertEqual(cards["fuse451"]["i2t"], {"1": 0.459, "2": 0.53, "3": 1.65, "5": 5.566, "7": 10.32, "10": 26.46})
        self.assertEqual((cards["0466002.NRHF"]["i2t"], cards["0466003.NRHF"]["i2t"]), (0.2326, 0.576))


class WrongSource(unittest.TestCase):
    """24 V in an input for 12 V. The transistor that keeps it out is off before anything behind it notices, and survives the ringing of the cable."""

    def test_nothing_passes_the_cut_off_in_the_first_moment(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("wrong_source", ROOT / "experiments/wrong_source.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        behind, across = m.worst(25.2, "15 V")
        self.assertLess(behind, 1.0)
        self.assertLess(across, m.BREAK * 1.2)


class ReversedCell(unittest.TestCase):
    """A cell the wrong way round, on a board whose capacitors are still charged by the one before it."""

    def test_the_battery_mosfet_survives_the_pulse_and_the_kick(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("reversed_cell", ROOT / "experiments/reversed_cell.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        said = {c.title: c for c in build.load(ROOT / "examples/pocket-robot").calcs}
        amps, _, low = m.worst("AON7421")
        self.assertAlmostEqual(said["Pulse through the battery MOSFET, reversed cell on a charged board"].value, amps, delta=0.5)
        self.assertGreater(low, -0.3)                        # what the charger's BAT pin stands
        self.assertGreater(m.worst("AO3401A")[0], 27)        # the part that two reviewers had passed

    def test_a_supply_that_is_turned_round(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("reversed_supply", ROOT / "experiments/reversed_supply.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        for name in m.BOARDS:
            self.assertGreater(m.pulse(name, 12.6)[0], 60)                   # more than the MOSFET stands
            amps, low = m.pulse(name, 1.2, vth=-1.3)                         # what is left after the time that the block allows, hot
            self.assertLess(amps, 0.1)
            self.assertGreater(low, 0)

    def test_leakage_must_not_open_it(self):
        b = build.load(ROOT / "examples/pocket-robot")
        c = next(c for c in b.calcs if "leakage opens" in c.title)
        self.assertEqual(c.verdict, "pass")
        self.assertGreater(5e-6 * 470e3, c.hi)               # an AO3400A at 55 C, p. 2

    def test_a_limited_source_does_not_hold_a_state_it_never_reaches(self):
        """As an ideal source the charger held the MOSFET open with 70 A. It has 0.45 A."""
        b = board("pocket-robot")
        c = bench.Circuit(b)
        case = [k for k in bench.cases(b, c) if k.name.startswith("BATT connected the wrong way round, VBUS")]
        v = c.answers(case)[0][1]
        self.assertAlmostEqual(v["VBAT"], 4.2, delta=0.05)
        self.assertAlmostEqual(v["BATT_GATE"], v["VBAT"], delta=0.05)


class Lever(unittest.TestCase):
    def test_a_slide_switch_that_bridges_its_contacts(self):
        """Its datasheet does not say that it opens first. With OFF tied to ground, the battery fuse would have blown at the first switching off."""
        b = build.load(ROOT / "examples/pocket-robot")
        s = next(p for p in b.parts.values() if p.mpn == "PCM12SMTR")
        self.assertEqual(bench.run(b).lines(), [])
        s.pins["3"] = "GND"
        self.assertIn("SW501 (POWER) carries", " ".join(bench.run(b).lines()))


class WrongSocket(unittest.TestCase):
    def test_a_battery_plug_in_a_wider_socket_of_its_series(self):
        """A 2-pin plug can be pushed into a 4-pin socket of the same series. A reviewer asked, and nobody had tried."""
        b = build.load(ROOT / "examples/pocket-robot")
        self.assertFalse([c for c in bench.run(b).cases if c.cells])                       # battery JST PH, the rest JST ZH and SH
        for p in b.parts.values():
            if p.value.endswith((" ENC", " MOTOR")):
                p.footprint = "Connector_JST:JST_PH_S4B-PH-SM4-TB_1x04-1MP_P2.00mm_Horizontal"
        r = bench.run(b)
        self.assertFalse(r.ok)
        self.assertIn("plug in the LEFT ENC socket", " ".join(r.lines()))


class Finished(unittest.TestCase):
    def test_the_examples_pass(self):
        for name in ("rp2040-can", "stm32g4-sensor", "esp32s3-rs485", "diffdrive-eth", "pocket-robot"):
            r = bench.run(board(name))
            self.assertEqual(r.lines(), [], name)
            self.assertGreater(len(r.cases), 20)

    def test_a_battery_plug_with_exchanged_wires(self):
        """The usual single MOSFET would be held open by the charger behind it. Here the battery's own side decides."""
        b = board("pocket-robot")
        self.assertEqual(said(b), "")
        n = find(b, "BSS138")
        gate = next(q for q, net in n.pins.items() if net == "BATT_OK")
        n.pins[gate] = "VBAT"                                                         # driven from the wrong side
        r = next(p for p in b.parts.values() if p.ref[0] == "R" and set(p.pins.values()) == {"BATT_F", "BATT_OK"})
        r.pins = {"1": "VBAT", "2": "BATT_OK"}
        self.assertRegex(said(b), "BATT connected the wrong way round")

    def test_a_shorted_supply_pin_must_not_leave_a_voltage_on_the_processor(self):
        b = board("pocket-robot")
        drop(b, find(b, "BAT54S", "VCELL_SENSE").ref)
        self.assertIn("VCELL_SENSE: 2", said(b))

    def test_the_bench_agrees_with_the_arithmetic(self):
        r = bench.run(board("stm32g4-sensor"))
        pin = max(x.value for x in r.rows if x.what.endswith("pin AIN1"))
        self.assertAlmostEqual(pin, 3.3 + 0.3, 1)                                     # 30 V through 22k into the clamp
        heat = max(x.value for x in r.rows if x.what.startswith("R1002"))
        self.assertAlmostEqual(heat, 14.5 ** 2 / 120, 1)

    def test_a_part_without_a_card_is_not_waved_through(self):
        b = board("stm32g4-sensor")
        find(b, "TCAN").mpn = "SOMETHING-ELSE"
        self.assertIn("no card for", said(b))


class Replay(unittest.TestCase):
    """In the order in which the reviewers found them."""

    def test_inputs_without_a_clamp(self):
        b = board("stm32g4-sensor")
        drop(b, find(b, "BAT54S", "AIN1").ref)
        self.assertRegex(said(b), "STM32G431CBT6 pin AIN1: -?[0-9.]+ of (4|-0.3) V")

    def test_termination_soldered_across_the_bus(self):
        for name, h, l in (("stm32g4-sensor", "CAN_H", "CAN_L"), ("rp2040-can", "CAN_H", "CAN_L")):
            b = board(name)
            r = find(b, "RC2512")
            r.pins = {"1": h, "2": l}
            drop(b, next(p.ref for p in b.parts.values() if p.ref.startswith("JP")))
            self.assertIn("soldered across", said(b), name)

    def test_transmit_input_floats_while_the_processor_is_in_reset(self):
        b = board("rp2040-can")
        drop(b, next(p.ref for p in b.parts.values() if p.ref[0] == "R" and set(p.pins.values()) == {"CAN_TX", "+3V3"}))
        self.assertIn("TXD must be high while nobody drives it", said(b))

    def test_a_crystal_the_maker_never_tried(self):
        b = board("rp2040-can")
        find(b, "ABM8").mpn = "X322512MSB4SI"
        self.assertIn("80 ohm, 20 pF", said(b))

    def test_a_bus_without_surge_protection(self):
        b = board("esp32s3-rs485")
        drop(b, find(b, "NUP2105").ref)
        self.assertIn("a clamp at the connector", said(b))

    def test_diode_leakage_charges_an_open_usb_port(self):
        b = board("esp32s3-rs485")
        drop(b, next(p.ref for p in b.parts.values() if p.ref[0] == "R" and set(p.pins.values()) == {"VBUS", "GND"}))
        self.assertIn("VBUS while nothing is plugged in", said(b))

    def test_the_data_line_feeds_an_open_usb_port(self):
        b = board("esp32s3-rs485")
        a = find(b, "USBLC6")
        a.pins["5"] = "VBUS"
        self.assertIn("VBUS while nothing is plugged in", said(b))

    def test_a_bus_clamp_below_the_supply_beside_it(self):
        for name in ("stm32g4-sensor", "esp32s3-rs485"):
            b = board(name)
            find(b, "NUP2105").mpn = "PSM712-LF-T7"
            self.assertIn("(NUP2105) heat", said(b), name)

    def test_a_termination_that_burns(self):
        b = board("esp32s3-rs485")
        r = find(b, "RC2512")
        r.mpn, r.footprint = "120 1% 0603", "Resistor_SMD:R_0603_1608Metric"
        self.assertIn("(120) heat: 1.7", said(b))

    def test_buttons_without_wetting_current(self):
        b = board("esp32s3-rs485")
        from unittest import mock
        from boardc import catalogue
        with mock.patch.dict(catalogue.table()["KMR232NGULCLFS"], wet=1.0):
            self.assertIn("BOOT contact current: 0.4", said(b))

    def test_nothing_limits_a_shorted_motor_lead(self):
        b = board("diffdrive-eth")
        b.guards.clear()
        self.assertIn("melts", said(b))                                               # the 2 A fuse needs 800 us, the bridge survives 100
        for f in [p.ref for p in b.parts.values() if p.mpn.startswith("0466")]:
            find(b, f).mpn = "0451005.MRL"
            find(b, f).value = "5A"
        self.assertIn("melts", said(b))

    def test_floating_inputs_of_the_boot_loader(self):
        b = board("diffdrive-eth")
        drop(b, next(p.ref for p in b.parts.values() if p.ref[0] == "R" and "BOOT_RX" in p.pins.values()))
        self.assertIn("AN2606: the bootloader also listens on PA10", said(b))

    def test_a_crystal_without_its_series_resistor(self):
        b = board("diffdrive-eth")
        next(p for p in b.parts.values() if p.ref[0] == "R" and p.value == "499" and any("X" in n or "OUT" in n for n in p.pins.values())).value = "0.1"
        self.assertIn("500 ohm in series with XTAL2", said(b))

    def test_demands_that_only_a_calculation_or_words_can_meet(self):
        b = board("diffdrive-eth")
        b.answers.clear()
        b.calcs = [c for c in b.calcs if "Ripple current" not in c.title]
        text = said(b)
        self.assertIn("nRST stays low for 25 ms", text)
        self.assertIn("its ripple rating counts", text)

    def test_a_live_plug_against_a_regulator_for_six_volts(self):
        """Six reviewers left this open. The bench does not."""
        b = board("rp2040-can")
        u = find(b, "LDL1117")
        u.mpn, u.symbol, u.value = "AP7361C-33E-13", "Regulator_Linear:AP7361C-33E", "AP7361C-33E-13"
        pins = {"GND": "GND", "VI": "VBUS", "VO": "+3V3"}
        u.pins = {q.number: pins[q.name] for q in u.sym.pins if q.name in pins}
        self.assertIn("while the plug rings: 8.", said(b))

    def test_the_wrong_member_of_a_family(self):
        """What a reviewer had to find in a table: the 5 V version on the 3.3 V rail."""
        b = board("stm32g4-sensor")
        find(b, "AP63203").mpn = "AP63205WU-7"
        self.assertIn("STM32G431CBT6 supply VDD: 4.99", said(b))


if __name__ == "__main__":
    unittest.main()
