"""The compiler's own promises, on a small board and on synthetic copper with a known answer."""
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from boardc import bench, build, calc, expect, jlcpart, physics, place, planes, route, rules
from boardc.blocks import C, R, add, at
from boardc.mcu import Mcu
from boardc.model import Board, DesignError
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
        p = C(b, "22u", "V")                                 # not the one at hand, which stands 25 V: a better one, that has no order code yet and so stops the build
        self.assertEqual((p.value, p.volts, p.lcsc), ("22u 100V", 100.0, ""))
        b.rail("HOT", (9, 3000), 0.1)
        with self.assertRaises(DesignError):
            C(b, "22u", "HOT")


class Blocks(unittest.TestCase):
    """Faults that a careful reading found in the first version of these blocks."""

    def test_reversed_source_is_blocked(self):
        """Nothing may bridge the entry in front of the MOSFET: a TVS there conducts forward and costs the fuse."""
        from boardc.blocks import entry
        b = small()
        entry(b, "V", (9, 12.6), 1.0)
        for net in ("V_IN", "V_F"):
            for p, _ in b.on(net):
                self.assertFalse(p.ref[0] in "DCR" and "GND" in p.pins.values(), f"{p.ref} bridges {net}")
        self.assertTrue(any(p.ref[0] == "D" and "GND" in p.pins.values() for p, _ in b.on("V")))

    def test_boot1_is_held(self):
        from boardc.blocks import stm32
        b = Board("t", size=(60, 60), holes=None)
        b.rail("+3V3", (3.23, 3.37), 0.4)
        m = stm32(b, "STM32F407VGT6", "+3V3", vcap=("VCAP_1", "VCAP_2"))
        net = m.part.pins[b.pin(m.part, "PB2")]
        self.assertTrue(any(p.ref[0] == "R" and "GND" in p.pins.values() for p, _ in b.on(net)))

    def test_rs485_receive_line_never_floats(self):
        from boardc.blocks import rs485, stm32
        b = Board("t", size=(60, 60), holes=None)
        b.rail("+3V3", (3.23, 3.37), 0.4)
        rs485(b, stm32(b, "STM32G431CBT6", "+3V3", hse_pins=("PF0", "PF1"), boot0="PB8", reset="PG10"), "+3V3")
        self.assertTrue(any(p.ref[0] == "R" and "+3V3" in p.pins.values() for p, _ in b.on("RS485_RX")))


class Reviewed(unittest.TestCase):
    """Faults that independent reviewers found while every automatic check was green. One test for each, so that no board has them again."""

    @staticmethod
    def g4(**kw):
        from boardc.blocks import stm32
        b = Board("t", size=(60, 60), holes=None)
        b.rail("+3V3", (3.23, 3.37), 0.5)
        return b, stm32(b, "STM32G431CBT6", "+3V3", hse_pins=("PF0", "PF1"), boot0="PB8", reset="PG10", **kw)

    @staticmethod
    def pulled(b, net, to):
        return any(p.ref[0] == "R" and to in p.pins.values() for p, _ in b.on(net))

    def test_analog_inputs_are_clamped(self):
        from boardc.blocks import analog_in
        b, m = self.g4()
        analog_in(b, m, ["A", "B"], vfault=30)
        for net in ("A", "B"):
            clamp = next(p for p, _ in b.on(net) if p.ref[0] == "D")
            self.assertEqual({clamp.pins["1"], clamp.pins["2"]}, {"GND", "+3V3"})
        self.assertLessEqual(next(c for c in b.calcs if c.title == "Voltage at the pin with a wrong wire").value, 4.0)

    def test_can_is_recessive_while_the_controller_is_in_reset(self):
        from boardc.blocks import can
        b, m = self.g4()
        can(b, m, "+3V3")
        self.assertTrue(self.pulled(b, "CAN_TX", "+3V3"))

    def test_bus_terminals_are_guarded_and_termination_can_be_switched_off(self):
        from boardc.blocks import can, rs485
        for block, lines, name in ((can, ("CAN_H", "CAN_L"), "CAN"), (rs485, ("RS485_A", "RS485_B"), "RS485")):
            b, m = self.g4()
            block(b, m, "+3V3")
            tvs = next(p for p in b.parts.values() if p.ref[0] == "D")
            self.assertEqual((tvs.pins["1"], tvs.pins["2"], tvs.pins["3"]), (*lines, "GND"))
            self.assertFalse(any(p.ref[0] == "R" and set(p.pins.values()) == set(lines) for p in b.parts.values()), "120 ohm fixed across the bus")
            self.assertTrue(any(p.ref.startswith("JP") for p, _ in b.on(f"{name}_TERM")))

    def test_surge_left_by_the_tvs_does_not_reach_a_weaker_pin(self):
        """Found on the RS-485 board and at first not carried to the CAN boards, which had the same TVS in front of a weaker transceiver."""
        from boardc import catalogue
        from boardc.blocks import can, rs485
        for block, line in ((can, "CAN_H"), (rs485, "RS485_A")):
            b, m = self.g4()
            u, _ = block(b, m, "+3V3")
            direct = u.ref in [p.ref for p, _ in b.on(line)]
            tvs = catalogue.part(next(p for p, _ in b.on(line) if p.ref[0] == "D").mpn)
            self.assertTrue(not direct or tvs["lets"] <= catalogue.part(u.mpn)["bus"], u.mpn)

    def test_a_bus_wire_may_touch_the_supply_beside_it(self):
        """Four reviewers in a row found a 12 V TVS on a board that runs from 14.5 V."""
        from boardc.blocks import can, entry, rs485
        for block in (can, rs485):
            b, m = self.g4()
            entry(b, "VIN", (9, 14.5), 0.3, bulk="")
            block(b, m, "+3V3")
            c = next(c for c in b.calcs if "bus wire may touch" in c.title)
            self.assertEqual(c.lo, 14.5)
            self.assertTrue(c.ok)

    def test_rs485_idle_level_is_above_the_receiver_threshold(self):
        from boardc.blocks import rs485
        b, m = self.g4()
        rs485(b, m, "+3V3")
        self.assertTrue(next(c for c in b.calcs if "Idle bus" in c.title).ok)
        self.assertFalse(any(self.pulled(b, n, r) for n in ("RS485_A", "RS485_B") for r in ("GND", "+3V3")), "bias resistors burn when 12 V touches the bus")

    def test_motor_bridge_survives_its_surroundings(self):
        """A shorted lead has its own fuse, the capacitor stands the ripple, and nothing can sit where the heatsink goes."""
        from boardc.blocks import l298, stm32
        b = Board("t", size=(90, 90), holes=None)
        b.rail("+3V3", (3.23, 3.37), 0.5), b.rail("+5V", (4.9, 5.1), 0.2), b.rail("VM", (9, 24.4), 3.0)
        b.nets["VM"].work = (9, 12.6)
        m = stm32(b, "STM32F407VGT6", "+3V3", vcap=("VCAP_1", "VCAP_2"))
        u, outs = l298(b, m, "VM", "+5V", 1.0)
        for j in outs:
            for net in j.pins.values():
                self.assertEqual({p.ref[0] for p, _ in b.on(net)}, {"J", "F"})
        self.assertTrue(next(c for c in b.calcs if "Ripple current" in c.title).ok)
        self.assertGreaterEqual(u.overhang, 0)
        supply = u.pins[b.pin(u, "Vs")]                                               # a short is switched off in hardware, and nothing can feed it past the shunt
        self.assertNotEqual(supply, "VM")
        self.assertEqual({p.ref[0] for p, _ in b.on(supply)}, {"U", "R", "C"})
        self.assertLess(max(p.value for p, _ in b.on(supply) if p.ref[0] == "C"), "1u")
        pwm = next(c for c in b.choices if "MOTOR_TRIP" in c.nets)
        for _, timers, labels in pwm.options:
            self.assertEqual({l.split("_")[0] for l in labels}, set(timers))          # the break input of the very timer that makes the PWM
            self.assertTrue(labels[-1].endswith("_BKIN"))
        self.assertIn("heatsink", u.note)

    def test_an_open_usb_port_is_empty(self):
        from boardc.blocks import diode_or, usb_c
        b = small()
        b.rail("VIN", (9, 24), 1.0), b.net("VBUS", kind="power", v=(4.4, 5.5), amps=0.5)
        diode_or(b, "VSYS", ["VIN", "VBUS"], 0.4)
        self.assertTrue(self.pulled(b, "VBUS", "GND"))
        self.assertFalse(self.pulled(b, "VIN", "GND"))
        usb_c(b, "DP", "DM")
        guard = next(p for p in b.parts.values() if p.value == "USBLC6")
        self.assertNotEqual(guard.pins["5"], "VBUS")                              # D+ would feed the port through the array's inner diode
        self.assertEqual(sorted(p.ref[0] for p, _ in b.on("VBUS")), ["C", "D", "J", "J", "J", "J", "R"])

    def test_a_borrowed_symbol_does_not_bring_its_datasheet(self):
        """The battery MOSFET had the sheet of another maker's part, in the reviewer's folder and in the schematic."""
        for name in ("pocket-robot", "diffdrive-eth", "rp2040-can"):
            b = build.load(Path(__file__).parents[1] / "examples" / name)
            for p in b.parts.values():
                if p.mpn in ("AON7421", "AO4407A", "SN74LVC14ADR", "LDL1117S33R"):
                    self.assertIn(p.lcsc, p.datasheet, p.mpn)

    def test_an_open_usb_port_is_empty_with_the_worst_diode(self):
        from boardc.blocks import diode_or
        b = small()
        b.rail("VIN", (9, 24), 1.0), b.net("VBUS", kind="power", v=(4.4, 5.5), amps=0.5)
        diode_or(b, "VSYS", ["VIN", "VBUS"], 0.4)
        c = next(c for c in b.calcs if "leakage" in c.title)
        self.assertEqual(c.verdict, "pass")
        r = next(p for p in b.parts.values() if p.ref[0] == "R" and "VBUS" in p.pins.values())
        self.assertLess(0.43e-3 * {"k": 1e3}[r.value.split()[0][-1]] * float(r.value.split()[0][:-1]), 0.8)       # MDD SS14 p. 1: at most 10 mA at 100 C, 3.3 times the curve of p. 2

    def test_nothing_but_ground_under_a_metal_shell(self):
        """The router may not pass a supply under the USB-C shell, where only solder mask would keep them apart."""
        b = small()
        b.net("N", v=(0, 3))
        j = add(b, "J", "TYPE-C-31-M-12", {n: "GND" for n in ("GND", "SHIELD")}, nc={n: "x" for n in ("VBUS", "D+", "D-", "CC1", "CC2", "SBU1", "SBU2")}, fixed=(20, 15, 0))
        R(b, "1k", "N", "N"), R(b, "1k", "N", "N")
        for p, x in zip([p for p in b.parts.values() if p.ref[0] == "R"], (10, 30)):
            p.x, p.y, p.rot = x, 17, 0
        j.x, j.y, j.rot = j.fixed
        r = route.Router(b, rules.compile_rules(b), {})
        self.assertEqual(r.run_all(log=lambda s: None), 0)
        x0, y0, x1, y1 = j.metal
        for t in r.result()[0]:
            if t.net == "N" and t.layer == "F.Cu":
                for f in np.linspace(0, 1, 40):
                    x, y = t.x0 + f * (t.x1 - t.x0) - j.x, t.y0 + f * (t.y1 - t.y0) - j.y
                    self.assertFalse(x0 < x < x1 and y0 < y < y1, (x, y))

    def test_phy_has_its_own_reset_and_its_crystal_a_resistor(self):
        from boardc.blocks import ethernet, stm32
        b = Board("t", size=(90, 90), holes=None)
        b.rail("+3V3", (3.23, 3.37), 0.5)
        m = stm32(b, "STM32F407VGT6", "+3V3", vcap=("VCAP_1", "VCAP_2"))
        u, _ = ethernet(b, m, "+3V3")
        self.assertNotEqual(u.pins[b.pin(u, "~{RST}")], "NRST")
        self.assertTrue(self.pulled(b, u.pins[b.pin(u, "~{RST}")], "GND"))
        self.assertTrue(self.pulled(b, "ETH_TX_EN", "GND"))
        self.assertTrue(any(p.ref[0] == "R" and p.value == "499" for p, _ in b.on(u.pins[b.pin(u, "XTAL2")])))

    def test_crystal_with_too_much_resistance_is_refused(self):
        from boardc.blocks import stm32
        for key, good in (("X322512MSB4SI", False), ("ABM8-272-T3", True)):
            b = Board("t", size=(60, 60), holes=None)
            b.rail("+3V3", (3.23, 3.37), 0.4)
            stm32(b, "STM32F407VGT6", "+3V3", hse=key, vcap=("VCAP_1", "VCAP_2"))
            self.assertEqual(next(c for c in b.calcs if "critical transconductance" in c.title).ok, good, key)

    def test_a_usb_port_is_not_overloaded_at_plug_in(self):
        """Two reviewers counted 23 uF behind the plug of the RP2040 board. USB allows 10, and the regulator needs 3."""
        from boardc.blocks import ldo, usb_c, whole
        for extra, ok in ((0, True), (2, False)):
            b = Board("t", size=(60, 60), holes=None)
            b.net("VBUS", kind="power", v=(4.4, 5.5), amps=0.3)
            ldo(b, "VBUS", "+3V3", 0.2)
            usb_c(b, "DP", "DM")
            for _ in range(extra):
                C(b, "10u", "+3V3")
            whole.check(b)
            c = next(c for c in b.calcs if "plug-in" in c.title)
            self.assertIn("+3V3", c.formula)                # counted through the regulator
            self.assertEqual(c.ok, ok)

    def test_everything_on_a_bus_terminal_stands_the_supply_beside_it(self):
        """The TVS and the transceiver did. The 120 ohm between the wires was a 0.1 W part that would have taken 1.75 W."""
        from boardc.blocks import can, entry, rs485, whole
        for block in (can, rs485):
            for weak in (False, True):
                b, m = self.g4()
                entry(b, "VIN", (9, 14.5), 0.3, bulk="")
                block(b, m, "+3V3")
                if weak:
                    r = next(p for p in b.parts.values() if p.mpn.startswith("RC2512"))
                    r.mpn, r.footprint = "120 1% 0603", "Resistor_SMD:R_0603_1608Metric"
                whole.check(b)
                c = next(c for c in b.calcs if "on a wire of" in c.title)
                self.assertAlmostEqual(c.value, 14.5 ** 2 / 120, 2)
                self.assertEqual(c.ok, not weak)

    def test_heat_is_judged_before_the_layout(self):
        """The pocket robot was placed and routed three times before the last gate said that 3 W are too much for its size. Watts over area had known it."""
        b = build.load(Path(__file__).parents[1] / "examples/pocket-robot")
        self.assertEqual(b.problems(), [])
        b.warm.clear()                                       # every part at its worst at once
        self.assertIn("warm the board by", " ".join(b.problems()))

    def test_plugs_that_a_person_wires_have_their_pins_named(self):
        """The change to a finer plug silently took its pin names off the board. A reviewer saw it."""
        for name in ("pocket-robot", "diffdrive-eth", "esp32s3-rs485", "stm32g4-sensor", "rp2040-can"):
            b = build.load(Path(__file__).parents[1] / "examples" / name)
            for p in b.parts.values():
                if bench.wired(p) and "JST_SH" not in p.footprint:                       # Qwiic has one order and ready-made cables
                    self.assertTrue(place.printable(p), f"{name} {p.ref} {p.value}")

    def test_the_request_is_tested_before_the_layout(self):
        """Two motor wires had names that the check did not know, and it said so after placing and routing. On paper the pins are still open, so only what is lost for certain counts."""
        for name in ("pocket-robot", "diffdrive-eth"):
            b = build.load(Path(__file__).parents[1] / "examples" / name)
            want = expect.load(b.folder / "expect.toml")
            self.assertEqual(expect.ahead(b, want), [], name)
        j = next(p for p in b.parts.values() if p.value == "LEFT ENC")
        a = next(n for n, t in j.labels.items() if t == "A")
        j.pins[a] = "GND"
        self.assertIn("Left encoder A reaches a timer", [r[0] for r in expect.ahead(b, want)])

    def test_a_placement_that_gets_too_hot_is_not_routed(self):
        from boardc import gates
        b = build.load(Path(__file__).parents[1] / "examples/pocket-robot")
        place.apply(b, json.loads((b.folder / "placement.json").read_text()))
        self.assertIsNone(gates.too_hot(b))
        u = next(p for p in b.parts.values() if p.mpn == "BQ24074RGTR")
        u.x, u.y = 2.5, 2.5                                  # in the corner, only a quarter of the copper round it
        self.assertGreater(gates.too_hot(b)[0], 2.5)

        def put(b, s):
            u.x, u.y = s["at"]
        with mock.patch.object(place, "apply", put):
            good, corner = {"at": (30, 30)}, {"at": (2.5, 2.5)}
            self.assertEqual(build._cool(b, [corner, good], lambda s: None), [good])
            with self.assertRaisesRegex(build.Stop, "every placement is too hot"):
                build._cool(b, [corner], lambda s: None)

    def test_warm_chips_have_vias_in_their_cooling_pads(self):
        for name in ("pocket-robot", "diffdrive-eth", "rp2040-can"):
            b = build.load(Path(__file__).parents[1] / "examples" / name)
            build.from_kicad(b)
            cu = physics.Copper(b.folder / "kicad" / f"{name}.kicad_pcb", origin=(50, 50))
            pads = [(p, q) for p in b.parts.values() for q in p.fp.pads if p.watts > 0.2 and q.number and q.kind == "smd" and route.cooling_pad(p, q)]
            self.assertTrue(pads, name)
            for p, q in pads:
                self.assertGreaterEqual(physics.vias_in(cu, p, q), 4, f"{name} {p.ref}")
        r = next(p for p in b.parts.values() if p.ref[0] == "J")
        self.assertFalse(any(route.cooling_pad(r, q) for q in r.fp.pads))                    # never in a pad that needs its solder

    def test_a_shell_without_a_number_in_kicad(self):
        """The switch fits to a tenth of a millimetre, but its four tabs have no number in KiCad, so every pad was matched by shape and it did not fit."""
        pads = lambda *q: [["pad", n, x, y] for n, x, y in q]
        ours = [("1", -2.25, -1.43), ("2", .75, -1.43), ("3", 2.25, -1.43)]
        tabs = [("4", s * 3.65, y) for s in (-1, 1) for y in (-.7, 1.4)]
        with mock.patch.object(jlcpart, "read", lambda rec: ([(n, x, y) for _, n, x, y in pads(*ours, *tabs)], {}, {})):
            m = jlcpart.measure({}, "Button_Switch_SMD:SW_SPDT_PCM12", {}, False)
            self.assertTrue(m["ok"], m)
        with mock.patch.object(jlcpart, "read", lambda rec: ([(n, x, y) for _, n, x, y in pads(*ours, ("4", 6.0, 0.0))], {}, {})):
            self.assertFalse(jlcpart.measure({}, "Button_Switch_SMD:SW_SPDT_PCM12", {}, False)["ok"])

    def test_one_drain_pad_here_and_five_there(self):
        """Power packages: KiCad draws the drain as one pad, JLCPCB numbers its leads. The names of the pins say what belongs together."""
        leads = [(str(i + 1), -1.5, -.975 + .65 * i) for i in range(4)] + [(str(i + 5), 1.5, .975 - .65 * i) for i in range(4)] + [("8", .4, 0.0)]
        names = {**{k: "S" for k in "123"}, "4": "G", **{k: "D" for k in "5678"}}
        pins = {"1": "S", "2": "S", "3": "S", "4": "G", "5": "D"}
        fit = lambda names: jlcpart.measure({}, "Package_SON:VSON-8_3.3x3.3mm_P0.65mm_NexFET", pins, False)
        with mock.patch.object(jlcpart, "read", lambda rec: (leads, names, {})):
            self.assertTrue(fit(names)["ok"])
        with mock.patch.object(jlcpart, "read", lambda rec: (leads, {**names, "6": "S"}, {})):          # another pinout in the same package
            self.assertFalse(fit(names)["ok"])

    def test_a_test_point_is_not_read_as_its_neighbour(self):
        """VBAT was printed 3.5 mm from the ground point and 5.6 mm from its own."""
        for name in ("pocket-robot", "diffdrive-eth", "esp32s3-rs485", "stm32g4-sensor", "rp2040-can"):
            b = build.load(Path(__file__).parents[1] / "examples" / name)
            build.from_kicad(b)
            points = [(next(iter(p.labels.values())), (p.x, p.y)) for p in b.parts.values() if p.ref.startswith("TP")]
            tree = parse((b.folder / "kicad" / f"{name}.kicad_pcb").read_text(encoding="utf-8"))
            texts = [(g[1], tuple(float(v) - 50 for v in next(k for k in g if k[0] == "at")[1:3])) for g in tree if isinstance(g, list) and g[0] == "gr_text"]
            for text, here in points:
                spot = min((q for s, q in texts if s == text), key=lambda q: math.dist(q, here))
                self.assertEqual(min(points, key=lambda o: math.dist(o[1], spot))[0], text, f"{name}: {text} reads as another point")

    def test_a_supply_input_is_empty_before_anybody_can_turn_it_round(self):
        """Three finished boards kept their reverse-polarity MOSFET on for up to 8 s. The question came from another board."""
        for name in ("diffdrive-eth", "stm32g4-sensor", "esp32s3-rs485"):
            b = build.load(Path(__file__).parents[1] / "examples" / name)
            c = next(c for c in b.calcs if "turned round" in c.title)
            self.assertEqual(c.verdict, "pass", name)
            self.assertGreater(c.value, 1e-4)

    def test_parts_do_not_touch_by_a_hundredth(self):
        """The optimiser called 0.008 mm nothing, KiCad called it a fault, and a whole routing was thrown away."""
        b = small()
        R(b, "1k", "A", "GND"), R(b, "1k", "B", "GND")
        p, q = [p for p in b.parts.values() if p.ref[0] == "R"]
        p.x, p.y, q.y = 10, 10, 10
        x0, _, x1, _ = place.world_rects(p, names=False)[0]
        q.x = round(10 + (x1 - x0) - 0.008, 4)
        sol = dict(parts={r.ref: [r.x, r.y, r.rot] for r in (p, q)})
        self.assertTrue(place.overlaps(b))
        place.settle(b, sol)
        self.assertEqual(place.overlaps(b), [])
        self.assertLess(abs(sol["parts"][q.ref][0] - (10 + x1 - x0)), 0.01)

    def test_a_small_change_keeps_the_placement(self):
        """Two resistors more, and a proven placement of 162 parts was thrown away. Ten minutes later there was still no new one."""
        b = build.load(Path(__file__).parents[1] / "examples/pocket-robot")
        data = json.loads((b.folder / "placement.json").read_text())
        gone = [p.ref for p in b.parts.values() if p.ref.startswith("R50")]
        short = dict(data, parts={r: v for r, v in data["parts"].items() if r not in gone})
        sol = place.mend(b, short)
        self.assertEqual(sorted(sol["info"]["mended"]), sorted(gone))
        self.assertEqual({r: v for r, v in sol["parts"].items() if r not in gone}, short["parts"])
        self.assertEqual(place.overlaps(b), [])
        few = dict(data, parts={r: v for r, v in data["parts"].items() if r[0] != "C"})
        self.assertIsNone(place.mend(b, few))                                                # that is no small change

    def test_the_tabs_of_a_plug_stay_on_the_board(self):
        """KiCad found ten pads on the edge of the first layout, because nobody had written down how far these plugs have to be set back."""
        b = build.load(Path(__file__).parents[1] / "examples/pocket-robot")
        W, H = b.size
        for p in (p for p in b.parts.values() if p.edge and p.ref[0] == "J"):
            rot = place.edge_rotation(p)
            u, v = place.turn(*p.fp.body[:2], rot), place.turn(*p.fp.body[2:], rot)
            box = min(u[0], v[0]), min(u[1], v[1]), max(u[0], v[0]), max(u[1], v[1])
            front = dict(N=-box[1], S=box[3], W=-box[0], E=box[2])[p.edge]
            sx, sy = place.EDGE[p.edge]
            for q in p.fp.pads:
                x, y = place.turn(q.x, q.y, rot)
                half = q.h / 2 if (p.edge in "NS") == (rot % 180 == 0) else q.w / 2
                self.assertGreaterEqual(front - place._stick_out(p, rot, box) - (sx * x + sy * y + half), 0.349, f"{p.ref} {q.number}")

    def test_a_hazard_keeps_the_order_sheet_closed(self):
        from boardc import fab, review
        b, _ = self.g4()
        b.folder = Path("/nowhere")
        with mock.patch.object(review, "status", lambda *_: (True, "Reviewed")), mock.patch.object(review, "unchecked", lambda *_: ({}, [])):
            self.assertNotIn("Do not order", fab._reviewed(b))
            b.hazard("Lithium charging can start a fire.")
            self.assertIn("qualified person", fab._reviewed(b))
            b.hazards = [("Lithium charging can start a fire.", "released by J. Doe, battery engineer")]
            self.assertNotIn("Do not order", fab._reviewed(b))

    def test_buttons_carry_the_current_their_contacts_need(self):
        """Six reviewers called 0.33 mA untidy, the seventh called it what it is: below the maker's limit."""
        from boardc.blocks import esp32s3, rp2040, stm32
        for block, names in ((lambda b: rp2040(b, "+3V3"), 2), (lambda b: esp32s3(b, "+3V3"), 2), (lambda b: stm32(b, "STM32F407VGT6", "+3V3", vcap=("VCAP_1", "VCAP_2")), 2)):
            b = Board("t", size=(60, 60), holes=None)
            b.rail("+3V3", (3.23, 3.37), 0.5)
            block(b)
            rows = [c for c in b.calcs if "contact current" in c.title]
            self.assertEqual((len(rows), all(c.ok for c in rows)), (names, True))

    def test_four_outputs_of_an_esp32_are_four_choices(self):
        """Every pin can do everything, so four outputs together had a million combinations and filled the memory."""
        from boardc.blocks import esp32s3
        b = Board("t", size=(60, 60), holes=None)
        b.rail("+3V3", (3.23, 3.37), 0.5)
        m = esp32s3(b, "+3V3")
        m.pwm("motors", ["a", "b", "c", "d"])
        self.assertEqual([len(c.nets) for c in b.choices], [1, 1, 1, 1])
        self.assertLess(sum(len(c.options) for c in b.choices), 200)

    def test_boot_button_only_where_it_leads_somewhere(self):
        b, m = self.g4()
        self.assertTrue(self.pulled(b, m.part.pins[b.pin(m.part, "PA10")], "+3V3"))        # the bootloader's serial input must not float
        self.assertTrue(any(p.value == "BOOT" for p in b.parts.values()))
        b, _ = self.g4(boot=None)
        self.assertFalse(any(p.value == "BOOT" for p in b.parts.values()))
        self.assertTrue(self.pulled(b, "BOOT0", "GND"))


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

    def test_a_connector_stays_in_its_range_of_the_edge(self):
        """The range was only the place to start from. The placer moved both connectors to where the tracks were shorter."""
        b = small()
        for ref, x, slide in (("J1", 34, (4, 12)), ("J2", 4, (24, 34))):               # each is pulled to the other side
            b.part(ref, "Connector_Generic:Conn_01x02", "h", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical", {"1": f"{ref}_1", "2": f"{ref}_2"}, edge="N", slide=slide)
            b.part(f"R{ref[1]}", "Device:R", "1k", "Resistor_SMD:R_0603_1608Metric", {"1": f"{ref}_1", "2": f"{ref}_2"}, fixed=(x, 20, 0))
        place.solve(b, seconds=1, seeds=2, log=lambda s: None)
        self.assertEqual(place.overlaps(b), [])
        self.assertTrue(4 <= b.parts["J1"].x <= 12 and 24 <= b.parts["J2"].x <= 34)
        b.parts["J1"].x = 20
        self.assertIn("outside slide", " ".join(place.overlaps(b)))

    def test_the_floor_plan_decides_where_a_block_lives(self):
        """The search would put the two halves next to each other. The designer wants them apart."""
        b = small()
        for i, g in enumerate(("Left half", "Right half")):
            b.group(g)
            for k in range(3):
                b.part(f"R{i}{k}", "Device:R", "1k", "Resistor_SMD:R_0603_1608Metric", {"1": f"n{k}", "2": f"m{k}"})
        b.floor({"Left": (2, 4, 12, 26), "Right": (28, 4, 38, 26)})
        place.solve(b, seconds=1, seeds=2, log=lambda s: None)
        self.assertEqual(place.overlaps(b), [])
        self.assertTrue(all(p.x <= 12.5 for r, p in b.parts.items() if r.startswith("R0")) and all(p.x >= 27.5 for r, p in b.parts.items() if r.startswith("R1")))
        with self.assertRaises(DesignError):
            b.floor({"Nowhere": (0, 0, 5, 5)})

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

    def test_pair_keeps_its_gap_round_short_bends(self):
        """Two bends within one grid step made the inner track fold back on itself, 7 um too close to its mate."""
        r = object.__new__(route.Router)
        c = rules.NetClass("P", width=0.239, neck=0.2, clearance=0.15, via=0.5, drill=0.3, gap=0.127)
        rng, step = np.random.default_rng(3), [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
        shapes = [[(0, 0), (0.5, 0.5), (0.5, 0.7), (0.6, 0.8), (0.9, 0.8)]]
        for _ in range(300):                                                  # random walks that bend by 45 degrees, never more than 90 in a row
            h, pts = 1, [(0.0, 0.0)]
            for i in range(9):
                h = min(2, max(0, h + int(rng.choice([-1, 1]))))
                n = 0.1 * int(rng.integers(1, 6)) + 0.5 * (i in (0, 8))
                pts.append((pts[-1][0] + n * step[h][0], pts[-1][1] + n * step[h][1]))
            shapes.append(pts)
        for pts in shapes:
            sides = [r._side({"line": pts, "cls": c}, s) for s in (1, -1)]
            for a in sides[0]:
                for z in sides[1]:
                    self.assertGreaterEqual(route._seg_gap(*a[1:5], *z[1:5]) - c.width, c.gap - 1e-4, pts)

    def test_a_placement_that_breaks_a_limit_is_not_accepted(self):
        """Every candidate routes. The first loses too much voltage, the second has an open net, only one of the next search is clean."""
        b, tried = small(), []
        said, warned = {"a": (0, ["drop"]), "b": (2, []), "c": (0, ["drop", "length"]), "d": (0, []), "e": (0, []), "f": (0, [])}, {"f": ["a clamp beside the way"]}

        def fake_route(board, log, extra=0):
            board.routing = {"vias": [], "name": board.now}
            return said[board.now][0]
        with tempfile.TemporaryDirectory() as d, mock.patch.object(build, "do_route", fake_route), mock.patch.object(build, "_faults", lambda b, log: (said[b.now][1], warned.get(b.now, []))), \
                mock.patch.object(place, "apply", lambda b, s: (setattr(b, "now", s["n"]), tried.append(s["n"]))), mock.patch.object(build, "_too_far", lambda b, s: 0), \
                mock.patch.object(build, "_cool", lambda b, c, log: c):
            b.folder, b.key = Path(d), "k"
            left = build.prove(b, [{"n": "a"}, {"n": "b"}], lambda s: None, again=lambda lap: [{"n": "c"}, {"n": "d"}, {"n": "e"}])
            self.assertEqual((left, tried, b.routing["name"]), ([], ["a", "b", "c", "d", "d"], "d"))
            tried.clear()
            self.assertEqual(build.prove(b, [{"n": "a"}], lambda s: None), ["drop"])          # a saved placement is judged, not replaced
            self.assertEqual(tried, ["a", "a"])
            tried.clear()
            self.assertEqual(build.prove(b, [{"n": "f"}, {"n": "a"}, {"n": "d"}], lambda s: None), [])          # a warning is no reason to stop, only to look further
            self.assertEqual((tried, b.routing["name"]), (["f", "a", "d", "d"], "d"))
            self.assertEqual((build.prove(b, [{"n": "f"}, {"n": "a"}], lambda s: None), b.routing["name"]), ([], "f"))

    def test_width_follows_current(self):
        b = small()
        b.net("HOT", kind="power", v=(0, 12), amps=3, dT=10)
        R(b, "1k", "HOT", "GND"), R(b, "1k", "HOT", "GND")
        c = rules.compile_rules(b)[b.nets["HOT"].cls]
        self.assertGreaterEqual(c.width, calc.track_width(3, 10))


    def test_same_board_same_copper(self):
        """A build that cannot be repeated cannot be reviewed."""
        def once():
            b = small()
            for ref, x, order in (("J1", 5, range(1, 7)), ("J2", 35, range(6, 0, -1))):
                p = b.part(ref, "Connector_Generic:Conn_01x06", "h", "Connector_PinHeader_2.54mm:PinHeader_1x06_P2.54mm_Vertical", {str(i): f"N{n}" for i, n in zip(range(1, 7), order)}, fixed=(x, 9, 0))
                p.x, p.y, p.rot = p.fixed
            r = route.Router(b, rules.compile_rules(b), {})
            r.run_all(log=lambda s: None)
            return r.result()
        self.assertEqual(once(), once())

    def test_rmii_length_limit(self):
        """20 ns, less 11.5 out of the MCU and 7.5 into the PHY, leaves 1 ns for clock and data together."""
        left = lambda mm: 20 - 11.5 - 7.5 - 2 * calc.delay_ns(mm)
        self.assertGreater(left(60), 0)
        self.assertLess(left(90), 0)


class Areas(unittest.TestCase):
    def test_outline_of_a_raster(self):
        m = np.zeros((20, 20), bool)
        m[5:10, 5:15] = True
        rings = planes.outlines(m)
        self.assertEqual(len(rings), 1)
        self.assertAlmostEqual(planes.area(rings[0]), 5 * 10 * planes.G ** 2)


    def test_a_supply_area_stays_in_one_piece(self):
        """The router counted every via inside the area as connected. On the poured copper, vias of other nets had cut it in three."""
        from scipy import ndimage
        for name in ("pocket-robot", "diffdrive-eth", "rp2040-can"):
            b = build.load(Path(__file__).parents[1] / "examples" / name)
            cu = physics.Copper(b.folder / "kicad" / f"{name}.kicad_pcb", origin=(50, 50))
            layer = next(l for l, role in b.stack.plane.items() if role == "power")
            for net in {n for n, fills in cu.fills.items() if n != "GND" and any(l == layer for l, _ in fills)}:
                pieces = ndimage.label(cu.raster(net, layer, 0.1))[0]
                on = {int(pieces[int(y / 0.1), int(x / 0.1)]) for x, y, *_ in cu.vias[net]} - {0}
                self.assertEqual(len(on), 1, f"{name} {net}")

    def test_a_corridor_goes_round_what_is_drilled(self):
        b = Board("t", size=(40, 30), holes=None)
        for n in ("+3V3", "VIN"):
            b.net(n, kind="power", v=(3, 3.4), amps=1, dT=20)
        for i, (x, y, net) in enumerate([(4, 15, "+3V3"), (36, 15, "+3V3"), (20, 3, "VIN"), (20, 27, "VIN")]):
            b.part(f"TP{i}", "Connector:TestPoint", "", "TestPoint:TestPoint_Pad_D1.5mm", {"1": net}, fixed=(x, y, 0))
        for i in range(8):                                   # a row of drilled ground pins right across the straight way
            b.part(f"J{i}", "Connector_Generic:Conn_01x01", "", "Connector_PinHeader_2.54mm:PinHeader_1x01_P2.54mm_Vertical", {"1": "GND"}, fixed=(20, 9 + 1.7 * i, 0))
        b.nets["+3V3"].v = b.nets["VIN"].v = (3, 3.4)
        masks, _, cut = planes.partition(b, ["+3V3"])
        self.assertEqual(cut, [])
        self.assertTrue(masks["+3V3"].any())


class Copper:
    """Hand-made copper with an exact answer."""

    def __init__(self, tracks=(), vias=(), pads=(), fills=()):
        self.layers, self.t, self.z, self.size = ["F.Cu", "B.Cu"], {"F.Cu": 0.035, "B.Cu": 0.035}, {"F.Cu": 0, "B.Cu": 1.6}, (60, 40)
        self.tracks, self.vias, self.fills = {"N": list(tracks)}, {"N": list(vias)}, {"N": list(fills)}
        self.pads = {"N": [dict(ref=r, num="1", x=x, y=y, w=1, h=1, a=0, layers=[l], drill=False) for r, x, y, l in pads]}
    raster, inside = physics.Copper.raster, staticmethod(physics.Copper.inside)


class Physics(unittest.TestCase):
    def test_a_clamp_behind_the_chip_is_measured(self):
        """The track went from the terminal to the transceiver and only then to the TVS. Four reviewers saw it, no check did."""
        b = Board("t", size=(60, 40), holes=None)
        b.net("N"), b.net("GND")
        b.part("J1", "Connector_Generic:Conn_01x01", "", "Connector_PinHeader_2.54mm:PinHeader_1x01_P2.54mm_Vertical", {"1": "N"})
        b.part("U1", "Connector_Generic:Conn_01x01", "", "Connector_PinHeader_2.54mm:PinHeader_1x01_P2.54mm_Vertical", {"1": "N"})
        b.part("D1", "Power_Protection:NUP2105L", "", "Package_TO_SOT_SMD:SOT-23", {"1": "N", "2": "N", "3": "GND"})
        for chip, clamp, stub in ((25, 40, 15), (40, 25, 0)):
            cu = Copper(tracks=[("F.Cu", 5, 5, 25, 5, 0.5), ("F.Cu", 25, 5, 40, 5, 0.5)], pads=[("J1", 5, 5, "F.Cu"), ("U1", chip, 5, "F.Cu"), ("D1", clamp, 5, "F.Cu")])
            self.assertAlmostEqual(physics.clamps(b, cu, {})[0]["stub"], stub, 3)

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

    def test_a_narrow_neck_of_an_area_gets_warm_like_a_track(self):
        """Whoever draws areas instead of tracks had no temperature check at all: only tracks were looked at."""
        ends = [("A", 8, 20, "F.Cu"), ("B", 42, 20, "F.Cu")]
        wide = [("F.Cu", [(5, 15), (45, 15), (45, 25), (5, 25)])]
        neck = [("F.Cu", [(5, 15), (20, 15), (20, 19.5), (30, 19.5), (30, 15), (45, 15), (45, 25), (30, 25), (30, 20.5), (20, 20.5), (20, 25), (5, 25)])]
        hot = {}
        for name, fill in (("wide", wide), ("neck", neck)):
            cu = Copper(pads=ends, fills=fill)
            hot[name] = physics.area_rise(cu, physics.solve_net(cu, "N", ("A", {"1"}), {("B", "1"): 4.0}))
        self.assertLess(hot["wide"][0], 10)
        rise, amps, width, _, x, y = hot["neck"]
        self.assertTrue(20 <= x <= 30 and 19 < y < 21, (x, y))
        self.assertAlmostEqual(amps, 4.0, delta=0.6)
        self.assertAlmostEqual(width, 1.0, delta=0.3)
        self.assertGreater(rise, 0.6 * physics.track_rise(4.0, 1.25, 0.035, False))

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


    def test_order_code_identity(self):
        b = small()
        b.rail("V", (3, 3.6), 0.1)
        r, c = R(b, "4.7k", "A", "B"), C(b, "100n", "V")
        d = add(b, "D", "BZT52C12", {"K": "V", "A": "A"})
        self.assertEqual(jlcpart.same_part(r, "0603WAF4701T5E"), "")
        self.assertIn("not 4.7k", jlcpart.same_part(r, "0603WAF4700T5E"))         # 470 ohm
        self.assertEqual(jlcpart.same_part(c, "CC0603KRX7R9BB104"), "")
        self.assertEqual(jlcpart.same_part(C(b, "22u", "V"), "CL21A226MAQNNNE"), "")
        self.assertEqual(jlcpart.same_part(C(b, "470p", "V"), "0603B471K500NT"), "")
        self.assertIn("ZMM3V3", jlcpart.same_part(d, "ZMM3V3-M"))


class Replay(unittest.TestCase):
    """The CPL is tested by placing JLCPCB's pads where it says. A wrong angle must be noticed."""

    def test_turned_part_is_found(self):
        from unittest import mock

        from boardc import fab, library
        b = small()
        p = b.part("U1", "Interface_CAN_LIN:SN65HVD230", "x", pins={"VCC": "+3V3"}, lcsc="C1")
        p.x, p.y, p.rot = 20, 15, 90
        rec = Witness().record([(q.number, *jlcpart.spin(q.x, q.y, 90)) for q in library.footprint(p.footprint).pads])
        with tempfile.TemporaryDirectory() as t, mock.patch.object(jlcpart, "CACHE", Path(t)):
            (Path(t) / "C1.json").write_text(json.dumps(rec))
            lock = {jlcpart.key(p): jlcpart.measure(rec, p.footprint, {}, False)}
            pos = fab.positions(b, lock)
            self.assertEqual(fab.replay(b, pos, lock), (1, []))
            x, y, r, how = pos["U1"]
            for wrong in (90, 180, 270):
                self.assertEqual(len(fab.replay(b, {"U1": (x, y, (r + wrong) % 360, how)}, lock)[1]), 1)
            self.assertEqual(len(fab.replay(b, {"U1": (x + 1, y, r, how)}, lock)[1]), 1)


class Expect(unittest.TestCase):
    class Netlist:
        def __init__(self, nets):
            self.nets = nets
            self.pin_net = {p: n for n, ps in nets.items() for p in ps}

    def setUp(self):
        self.b = small()
        self.b.part("J1", "Connector_Generic:Conn_01x02", "ENC", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical", {"1": "A_IN", "2": "B_IN"}, labels={"1": "A", "2": "B"})
        R(self.b, "1k", "A_IN", "A"), R(self.b, "1k", "B_IN", "B")
        self.b.part("U1", "MCU_ST_STM32G4:STM32G431CBTx", "MCU", pins={"PA0": "A", "PA1": "B"})
        self.good = {n: {f"{p.ref}.{k}" for p, k in self.b.on(n)} for n in ("A_IN", "B_IN", "A", "B")}
        self.data = {"path": [{"name": "a", "from": "ENC:A", "to": "MCU:TIM2_CH1"}]}

    def test_walks_through_resistors(self):
        self.assertTrue(expect.check(self.b, self.Netlist(self.good), self.data)[0][1])

    def test_crossed_wires_are_found(self):
        bad = {**self.good, "A": {"R102.2", "U1." + self.b.pin(self.b.parts["U1"], "PA0")}, "B": {"R101.2", "U1." + self.b.pin(self.b.parts["U1"], "PA1")}}
        self.assertFalse(expect.check(self.b, self.Netlist(bad), self.data)[0][1])


if __name__ == "__main__":
    unittest.main()
