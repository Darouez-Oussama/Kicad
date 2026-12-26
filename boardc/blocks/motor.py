"""Motors and their feedback."""
from .. import calc, catalogue
from .base import C, R, add, at


def l298(b, mcu, vmotor, v5, amps, names=("LEFT", "RIGHT"), edge="N", slide=(), pwm_khz=8, sheet="Motors"):
    """L298N driving two DC motors. amps: worst continuous current of one motor.

    Direction on plain outputs, speed on the two enables, which share one timer. Current is read across 0.1 ohm."""
    k = catalogue.part("L298N")
    b.group("L298N dual H-bridge", sheet)
    work = b.nets[vmotor].work or b.nets[vmotor].v
    pins = {"Vs": vmotor, "Vss": v5, "GND": "GND"}
    sig = {}
    for ch, (n, (i1, i2, en, o1, o2, s)) in enumerate(zip(names, (("IN1", "IN2", "EnA", "OUT1", "OUT2", "SENSE_A"), ("IN3", "IN4", "EnB", "OUT3", "OUT4", "SENSE_B")))):
        sig[n] = dict(fwd=f"{n}_FWD", rev=f"{n}_REV", pwm=f"{n}_PWM", a=f"{n}_OUT+", b=f"{n}_OUT-", sense=f"{n}_SENSE", adc=f"{n}_CURRENT")
        q = sig[n]
        pins.update({i1: q["fwd"], i2: q["rev"], en: q["pwm"], o1: q["a"], o2: q["b"], s: q["sense"]})
        for m in (q["a"], q["b"], f"{n}_M+", f"{n}_M-"):
            b.net(m, kind="switch", v=(-1, b.nets[vmotor].v[1] + 1), amps=amps, dT=20, edge_ns=100, weight=1.0)
        b.net(q["sense"], kind="power", v=(0, 1), amps=amps, dT=20, drop=0.02, weight=1.5)
        b.net(q["pwm"], edge_ns=5)
    drop = k["drop_1a"] + (k["drop_2a"] - k["drop_1a"]) * max(0, amps - 1) if amps > 1 else k["drop_1a"] * max(amps, 0.5)
    heat = 2 * amps * drop + work[1] * k["is"] + 5 * k["iss"]
    u = add(b, "U", "L298N", pins, edge=edge, slide=slide, face="N", overhang=0.0, draws={v5: k["iss"], vmotor: 2 * amps + 0.05}, gap=1.5)
    u.watts, u.heatsink = heat, True
    b.accept("erc", "ground_pin_not_ground", f"{u.ref} Pin 9", "the L298 calls its 5 V logic supply Vss")
    room = k["tj"] - (b.ambient[1] + 10)
    need = room / heat - k["theta_jc"] - 0.5
    b.calc("L298 input high level from a 3.3 V output", 3.3 * 0.98 - 0.4, "V", 2.3, None, "V_DD(min) - 0.4 V at 8 mA", "ST L298: V_iH 2.3 V, I_iH 100 uA; STM32: V_OH = V_DD - 0.4 V")
    b.calc("L298 motor supply", work[0], "V", k["vs"][0], None, "V_S must exceed V_IH + 2.5 V", "ST L298 datasheet")
    b.calc("L298 supply surge", b.nets[vmotor].v[1], "V", None, k["vs"][1], "TVS clamp", "ST L298 datasheet, operating limit 46 V")
    b.calc("L298 current per bridge", amps, "A", None, 2.0, "worst motor current", "ST L298: 2 A DC per channel")
    b.calc("Voltage left for the motor at the lowest supply", work[0] - drop, "V", 0.55 * work[0], None, "V_S - V_CEsat(total)",
           f"ST L298: {k['drop_1a']} V at 1 A, {k['drop_2a']} V at 2 A maximum", level="warn", why="A MOSFET bridge such as DRV8874 loses under 0.5 V here")
    b.calc("L298 heat, both motors", heat, "W", None, 25, "2 I V_CEsat + quiescent", "ST L298: 25 W total at 75 C case")
    b.calc("Heatsink needed", need, "K/W", 2.0, None, "(T_jmax - T_ambient - 10) / P - R_jc - R_interface",
           "R_jc 3 K/W from the datasheet, 0.5 K/W for a greased pad", why="Without a heatsink the part would run away: 35 K/W to air")
    u.note = f"Needs a heatsink of {need:.0f} K/W or better bolted to its tab, which is at GND. The tab is flush with the board edge, so that the heatsink stays outside"
    b.note(f"L298N loses up to {drop:.1f} V and {heat:.1f} W. Bolt a heatsink of {need:.0f} K/W or better to its tab (the tab is at GND).")
    C(b, "100n", vmotor, near=at(u, "4", 6, 8, why="ST: 100 nF at V_S"))
    C(b, "100n", v5, near=at(u, "9", 6, 8, why="ST: 100 nF at V_SS"))
    cap = catalogue.part("EEHZA1V101P")
    add(b, "C", "EEHZA1V101P", {"1": vmotor, "2": "GND"}, value="100u 35V", near=at(u, "4", 14, 4, why="takes the PWM ripple"))
    b.calc("Ripple current of the bridge's capacitor", 2 * amps * 0.5, "A", None, 0.6 * cap["ripple"], "2 x I / 2: both motors in phase at half duty, all of it from the capacitor", f"{cap['about']}, about 60 % of that at {pwm_khz} kHz")
    outs, enables = [], []
    for i, n in enumerate(names):
        q = sig[n]
        b.group(f"{n.title()} motor", sheet)
        lead = {"a": f"{n}_M+", "b": f"{n}_M-"}
        j = add(b, "J", "MKDS 1,5/2-5,08", {"1": lead["a"], "2": lead["b"]}, edge=edge, slide=slide, labels={"1": "M+", "2": "M-"}, value=f"{n} MOTOR", draws={lead["a"]: amps, lead["b"]: amps})
        outs.append(j)
        for m, pin in (("a", "1"), ("b", "2")):
            f = add(b, "F", "0466002.NRHF", {"1": q[m], "2": lead[m]}, value="2A fast 1206", near=at(j, pin, 9, 2, mine="2", why="a shorted motor lead"), draws={q[m]: amps})
            b.nets[lead[m]].source = (f.ref, "2")
        for m in ("a", "b"):
            pin = next(p for p, net in u.pins.items() if net == q[m])
            add(b, "D", "SS36", {"K": vmotor, "A": q[m]}, near=at(u, pin, 14, 1.5, mine="2"))
            add(b, "D", "SS36", {"K": q[m], "A": "GND"}, near=at(u, pin, 14, 1.5))
        ohm = 0.1
        rs = add(b, "R", "PE2512FKF7W0R1L", {"1": q["sense"], "2": "GND"}, value="0.1 1% 2W", near=at(u, next(p for p, net in u.pins.items() if net == q["sense"]), 10, 4))
        rs.watts = amps ** 2 * ohm
        rs.draws[q["sense"]] = amps
        for m in ("a", "b", "sense"):
            b.nets[q[m]].source = (u.ref, next(p for p, net in u.pins.items() if net == q[m]))
        rs.tol = 0.01
        R(b, "1k", q["sense"], q["adc"])
        b.net(q["adc"], kind="analog", weight=0.8)
        C(b, "10n", q["adc"], near=at(mcu.part, "@" + q["adc"], 6, 4, why="filter at the converter pin"))
        R(b, "10k", q["pwm"], "GND")
        enables.append(q["pwm"])
        mcu.io(q["fwd"], q["rev"])
    k2 = catalogue.part("0466002.NRHF")
    b.calc("Motor fuse loading", amps / k2["amps"], "", None, 0.75, "I / I_rated", "Littelfuse: run at 75 % or less at 25 C")
    b.note("A fast 2 A fuse in every motor lead: a lead shorted to ground takes a path that the sense resistors do not see, and one bridge stands 2 A. Stall is for the firmware: "
           "let the converter's watchdog switch the enables off above 2 A.")
    pwr = amps ** 2 * 0.1
    b.calc("Sense resistor heat", pwr, "W", None, 1.0, "I^2 R", "half of the 2 W rating")
    b.calc("Sense voltage", amps * 0.1, "V", None, 2.0, "I R", "ST L298: V_sens up to 2.3 V")
    b.calc("Current resolution", 3300 / 4096 / 0.1, "mA", None, 20, "3.3 V / 4096 / 0.1 ohm", "12-bit converter, no amplifier needed")
    b.calc("PWM frequency", pwm_khz, "kHz", None, 25, "chosen", "ST L298: 25 kHz typical, 40 kHz maximum commutation")
    b.calc("Enables off while the MCU is in reset", 10e3 * 30e-6 * 1000, "mV", None, 800, "10 k pull-down x 30 uA leakage budget", "L298 V_en low below 1.5 V")
    b.apart.append((u.ref, mcu.part.ref, 30, 2.0))            # 7 W and motor edges against a crystal and a converter
    mcu.pwm("motor PWM", enables)
    mcu.adc([sig[n]["adc"] for n in names])
    return u, outs


class Schmitt:
    """Schmitt inverters whose gates the placer hands out, so that no signal has to cross another to reach a buffer."""

    def __init__(self, b, vdd, key="SN74LVC14ADR", sheet="Encoders"):
        self.b = b
        b.group("Schmitt-trigger inputs", sheet)
        self.u = add(b, "U", key, {"VCC": vdd, "GND": "GND"}, draws={vdd: 0.01}, gap=0.4)
        C(b, "100n", vdd, near=at(self.u, "14", 2.6, 8))
        b.after_placement.append(self.finish)

    GATES = (("1", "2"), ("3", "4"), ("5", "6"), ("9", "8"), ("11", "10"), ("13", "12"))

    def buffer(self, a, y):
        self.b.choose(self.u.ref, [a, y], [(g, frozenset({f"gate{i}"}), ("IN", "OUT")) for i, g in enumerate(self.GATES)], f"gate {a}")

    def finish(self):
        """Unused CMOS inputs must not float: they go to ground, their outputs stay open."""
        for i, g in enumerate(self.GATES):
            if g[0] not in self.u.pins:
                self.b.connect(self.u, g[0], "GND")
                self.u.nc[g[1]] = "spare gate"


def encoder(b, mcu, schmitt, name, v5, edge="S", slide=(), khz=100, sheet="Encoders"):
    """Quadrature encoder on a 4-pin JST-XH, filtered and squared up, on a timer in encoder mode."""
    b.group(f"{name.title()} encoder", sheet)
    raw, out = [f"{name}_ENC_A_IN", f"{name}_ENC_B_IN"], [f"{name}_ENC_A", f"{name}_ENC_B"]
    j = add(b, "J", "B4B-XH-A", {"1": v5, "2": raw[0], "3": raw[1], "4": "GND"}, edge=edge, slide=slide, labels={"1": "5V", "2": "A", "3": "B", "4": "GND"},
            value=f"{name} ENC", draws={v5: 0.05})
    r, c = 1000, 100e-12
    for i in range(2):
        b.net(raw[i], v=(0, 5.1), weight=0.9)
        f = f"{raw[i][:-3]}_F"
        b.net(f, v=(0, 5.1), weight=0.9)
        R(b, "4.7k", v5, raw[i], near=at(j, str(i + 2), 14, 1.5, mine="2"))
        R(b, "1k", raw[i], f)
        schmitt.buffer(f, out[i])
        C(b, "100p", f, near=at(schmitt.u, "@" + f, 5, 4, why="filter at the gate"))
    corner = calc.rc_corner(r + 4700, c)
    b.calc(f"{name.title()} encoder filter corner", corner / 1000, "kHz", 2.5 * khz / 2, 2000, "1 / (2 pi (R_pullup + R) C)",
           f"passes {khz} kHz edges, blocks brush noise", why="slowest case: open-collector encoder on the pull-up")
    mcu.encoder(f"{name} encoder", out[0], out[1])
    return j
