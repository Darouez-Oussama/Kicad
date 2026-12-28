"""Motors and their feedback."""
from .. import calc, catalogue
from .base import C, R, add, at


def _trip(b, mcu, u, vmotor, vs, amps, name, senses, sheet):
    """Overcurrent switch-off for a bridge that has none. Two watchers pull the break input of the PWM timer low, without firmware:

    - an INA301 at a shunt in the supply sees what both bridges take, also when a motor lead touches ground. It knows its limit within 4 %
    - one comparator at the sense resistor of each bridge sees what comes back through it, also when a motor lead touches the plus of the battery

    Both motors start at the same moment, so the limit lies above two starting motors and below what the two bridges stand. A transistor that sees 0.6 V was here before, and its
    spread from 2.5 to 3.8 A left no room for that. The bulk capacitor and the flyback diodes sit in front of the shunt, so that nothing can feed a short past it."""
    b.group("Motor overcurrent trip", sheet)
    ohm, big, vdd = 0.02, b.nets[vmotor], str(mcu.vdd)
    b.net(vs, kind="power", v=(0, big.v[1]), amps=amps, dT=20, drop=0.05, weight=1.5, area=True)
    rs = add(b, "R", "FMF25FPJR020-LH", {"1": vmotor, "2": vs}, value="0.02 1% 2W", near=at(u, "4", 9, 5, mine="2", why="shunt at the bridge"), draws={vmotor: amps})
    rs.watts, rs.tol = amps ** 2 * ohm, 0.01
    b.nets[vs].source = (rs.ref, "2")
    high, low, limit, net = f"{name}_TRIP_P", f"{name}_TRIP_N", f"{name}_TRIP_LIM", f"{name}_TRIP"
    for n in (high, low):
        b.net(n, kind="analog", v=(0, big.v[1]), weight=0.8)
    b.net(limit, kind="analog", v=(0, 1.5), weight=0.8)
    q = add(b, "U", "INA301A1IDGKR", {"IN+": high, "IN-": low, "LIMIT": limit, "RESET": "GND", "VS": vdd, "~{ALERT}": net, "GND": "GND", "OUT": f"{name}_OUT"}, value="INA301A1", draws={vdd: 0.001},
            near=[at(rs, "1", 6, 4, mine="IN+", why="sees the voltage of the shunt")])
    R(b, "10", vmotor, high, near=at(rs, "1", 4, 4, why="taken at the pad of the shunt"))
    R(b, "10", vs, low, near=at(rs, "2", 4, 4, why="taken at the pad of the shunt"))
    C(b, "100n", high, low, near=at(q, "IN+", 3, 4, why="keeps the spikes of the capacitors in the motors out"))
    C(b, "100n", vdd, near=at(q, "VS", 3, 5))
    R(b, "18k", limit, "GND", near=at(q, "LIMIT", 4, 4))
    R(b, "10k", vdd, net)
    b.net(net, v=(0, b.nets[vdd].v[1]), weight=0.8)
    # 80 uA +- 1 % through 18k +- 1 %, less or more 3.5 mV of the comparator, through a gain of 20 and a shunt of 20 mohm +- 1 %. The filter resistors take up to 1 % of the gain.
    lo, hi = (79.2e-6 * 18e3 * 0.99 - 3.5e-3) / 20.02 / (ohm * 1.01) - 6e-3, (80.8e-6 * 18e3 * 1.01 + 3.5e-3) / (20 * 0.99) / (ohm * 0.99) + 6e-3
    b.calc("Trip current, lowest", lo, "A", amps * 1.05, None, "(79.2 uA x 17.8k - 3.5 mV) / 20 / 0.0202 ohm", "above both motors at full load, so that it never trips in normal use")
    b.calc("Trip current, highest", hi, "A", None, 4.0, "(80.8 uA x 18.2k + 3.5 mV) / 19.8 / 0.0198 ohm", "both bridges together at their 2 A limit")
    b.calc("Time to switch off", 3 * 20 * 100e-9 * 1e6 + 1.5 + 3, "us", None, 100, "3 R C of the filter + 1.5 us of the INA301 + 3 us turn-off of the L298", "ST L298: 3 A for 100 us, not repetitive")
    amps_, raw = f"{name}_AMPS", f"{name}_OUT"
    b.net(raw, kind="analog", v=(0, 3.4), weight=0.8)
    b.net(amps_, kind="analog", weight=0.8)
    R(b, "1k", raw, amps_, near=at(q, "OUT", 4, 3))
    C(b, "10n", amps_, near=at(mcu.part, "@" + amps_, 6, 3, why="filter at the converter pin"))
    mcu.adc([amps_])
    # each bridge by itself
    ref = f"{name}_TRIP_REF"
    b.net(ref, kind="analog", v=(0, 0.5), weight=0.8)
    wires = {}
    for (sense, _), pads in zip(senses, (("1", "2", "3"), ("7", "6", "5"))):
        b.net(f"{sense}_F", kind="analog", v=(0, 1), weight=0.8)
        wires.update({pads[0]: net, pads[1]: f"{sense}_F", pads[2]: ref})
    k = add(b, "U", "LM2903DR2G", {**wires, "8": vdd, "4": "GND"}, value="LM2903", draws={vdd: 0.003}, near=[at(u, next(p for p, n in u.pins.items() if n == senses[0][0]), 16, 2, mine="2")])
    for (sense, _), pad in zip(senses, ("2", "6")):
        R(b, "2.2k", sense, f"{sense}_F")
        C(b, "4.7n", f"{sense}_F", near=at(k, pad, 4, 4))
    C(b, "100n", vdd, near=at(k, "8", 3, 5))
    R(b, "10k", vdd, ref, near=at(k, "3", 6, 3, mine="2"))
    R(b, "665", ref, "GND", near=at(k, "3", 6, 3))
    C(b, "100n", ref, near=at(k, "3", 5, 3))
    z, a = 0.665, 0.1
    one, other = ((3.234 * z * 0.99 / (z * 0.99 + 10 * 1.01) - 16.1e-3) / (a * 1.01), (3.366 * z * 1.01 / (z * 1.01 + 10 * 0.99) + 16.1e-3) / (a * 0.99))
    b.calc("Trip current of one bridge, lowest", one, "A", (amps - 0.05) / 2 * 1.5, None, "(3.234 V x 665 / 10.67k - 16 mV) / 0.101 ohm", "half as much again as the motor takes while it runs. 15 mV offset: onsemi LM393/D p. 3")
    b.calc("Trip current of one bridge, highest", other, "A", None, 2.5, "(3.366 V x 665 / 10.67k + 16 mV) / 0.099 ohm", "ST L298 p. 3: 2 A DC, 2.5 A repetitive")
    b.calc("Time to switch off one bridge", 3 * 2.2e3 * 4.7e-9 * 1e6 + 1.5 + 3, "us", None, 100, "3 R C of the filter + 1.5 us of the comparator + 3 us turn-off of the L298", "ST L298: 3 A for 100 us, not repetitive")
    b.guard(net, 0.3 * 3.234, 36e-6, falls=True)
    b.calc("Shunt heat", amps ** 2 * ohm, "W", None, 1.0, "I^2 R", "half of the 2 W rating")
    b.note("Above 1.8 to 2.3 A in one bridge, or 3.4 to 3.8 A in both, the break input of the PWM timer goes low and switches both enables off without firmware. Set BKE = 1, BKP = 0, AOE = 0, and re-arm by hand. "
           f"{amps_} tells the current of both bridges, 0.4 V for each ampere. If it is much more than the two sense resistors say, a motor lead touches ground. Let the firmware ramp the speed: a motor that is reversed at full speed takes much more than at the start, and one trip stops both.")
    # the battery, which the chip cannot see while it runs from USB
    sense = f"{vmotor}_SENSE"
    b.net(sense, kind="analog", v=(0, 3.5), weight=0.7)
    R(b, "47k", vmotor, sense)
    R(b, "12k", sense, "GND")
    C(b, "10n", sense, near=at(mcu.part, "@" + sense, 6, 3, why="filter at the converter pin"))
    add(b, "D", "BAT54S,215", {"1": "GND", "2": str(mcu.vdd), "3": sense}, near=at(mcu.part, "@" + sense, 9, 2, mine="3", why="clamp before the pin"), value="BAT54S")
    b.calc("Motor supply at the converter", (big.work or big.v)[1] * 12.12 / (12.12 + 46.53), "V", None, 3.23, "V x 12k / (12k + 47k), 1 % parts", "full scale 3.3 V - 2 %")
    mcu.adc([sense])
    return net


def l298(b, mcu, vmotor, v5, amps, names=("LEFT", "RIGHT"), edge="N", slide=(), pwm_khz=8, sheet="Motors"):
    """L298N driving two DC motors. amps: worst continuous current of one motor.

    Direction on plain outputs, speed on the two enables, which share one timer. Current is read across 0.1 ohm."""
    k = catalogue.part("L298N")
    b.group("L298N dual H-bridge", sheet)
    work = b.nets[vmotor].work or b.nets[vmotor].v
    vs = f"{vmotor}_BRIDGE"
    pins = {"Vs": vs, "Vss": v5, "GND": "GND"}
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
    u = add(b, "U", "L298N", pins, edge=edge, slide=slide, face="N", overhang=0.0, draws={v5: k["iss"], vs: 2 * amps + 0.05}, gap=1.5)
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
    u.says = "HEATSINK!"
    u.note = f"Needs a heatsink of {need:.0f} K/W or better bolted to its tab, which is at GND. The tab is flush with the board edge, so that the heatsink stays outside"
    b.note(f"L298N loses up to {drop:.1f} V and {heat:.1f} W. Bolt a heatsink of {need:.0f} K/W or better to its tab (the tab is at GND).")
    C(b, "100n", vs, near=at(u, "4", 6, 8, why="ST: 100 nF at V_S"))
    C(b, "100n", v5, near=at(u, "9", 6, 8, why="ST: 100 nF at V_SS"))
    cap = catalogue.part("EEHZA1V101P")
    add(b, "C", "EEHZA1V101P", {"1": vmotor, "2": "GND"}, value="100u 35V", near=at(u, "4", 18, 3, why="takes the PWM ripple"))
    b.calc("Ripple current of the bridge's capacitor", 2 * amps * 0.5, "A", None, 0.6 * cap["ripple"], "2 x I / 2: both motors in phase at half duty, all of it from the capacitor", f"{cap['about']}, about 60 % of that at {pwm_khz} kHz")
    trip = _trip(b, mcu, u, vmotor, vs, 2 * amps + 0.05, names[0].rpartition("_")[0] + "MOTOR", [(sig[n]["sense"], n) for n in names], sheet)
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
    b.note("A fast 2 A fuse in every motor lead keeps a shorted lead from burning. The bridge itself is saved by the trip.")
    pwr = amps ** 2 * 0.1
    b.calc("Sense resistor heat", pwr, "W", None, 1.0, "I^2 R", "half of the 2 W rating")
    b.calc("Sense voltage", amps * 0.1, "V", None, 2.0, "I R", "ST L298: V_sens up to 2.3 V")
    b.calc("Current resolution", 3300 / 4096 / 0.1, "mA", None, 20, "3.3 V / 4096 / 0.1 ohm", "12-bit converter, no amplifier needed")
    b.calc("PWM frequency", pwm_khz, "kHz", None, 25, "chosen", "ST L298: 25 kHz typical, 40 kHz maximum commutation")
    b.calc("Enables off while the MCU is in reset", 10e3 * 30e-6 * 1000, "mV", None, 800, "10 k pull-down x 30 uA leakage budget", "L298 V_en low below 1.5 V")
    b.apart.append((u.ref, mcu.part.ref, 30, 2.0))            # 7 W and motor edges against a crystal and a converter
    mcu.pwm("motor PWM", enables, trip=trip)
    mcu.adc([sig[n]["adc"] for n in names])
    return u, outs


def drv8833(b, mcu, vm, vdd, names=("LEFT", "RIGHT"), khz=20, edge="S", slides=(((), ()), ((), ())), sheet="Motors"):
    """Two small gear motors and their encoders. A 3-pin plug for each motor and a 4-pin plug for each encoder: ready-made 6-way cables for such motors come in several pin
    orders, and one that fits would put a motor output on the encoder. They are JST ZH with 1.5 mm pitch, because a 2-pin battery
    plug (JST PH, 2 mm) can be pushed into a wider PH socket, and there it puts -4 V on the motor driver. MOSFETs lose a tenth of what an L298N loses, and the chip ends every short by itself.

    The current limit is 0.2 V across the sense resistor: 0.36 A for each motor, 0.43 A at most, whatever the firmware does."""
    k, rs = catalogue.part("DRV8833PWPR"), catalogue.part("RL1206FR-070R56L")
    b.group("DRV8833 dual H-bridge", sheet)
    ohm, top = 0.56, 0.24 / 0.56
    pins = {"VM": vm, "GND": "GND", "VINT": "DRV_VINT", "VCP": "DRV_VCP", "~{SLEEP}": "MOTOR_EN", "~{FAULT}": "MOTOR_FAULT_N"}
    sig = []
    for n, h in zip(names, "AB"):
        q = dict(a=f"{n}_M+", b=f"{n}_M-", s=f"{n}_ISEN", i1=f"{n}_IN1", i2=f"{n}_IN2")
        pins.update({f"{h}OUT1": q["a"], f"{h}OUT2": q["b"], f"{h}ISEN": q["s"], f"{h}IN1": q["i1"], f"{h}IN2": q["i2"]})
        for m in (q["a"], q["b"]):
            b.net(m, kind="switch", v=(-0.5, 5.0), amps=top, dT=20, edge_ns=180, weight=1.0)
        b.net(q["s"], kind="power", v=(0, 0.3), amps=top, dT=20, drop=0.02, weight=1.5)
        for m in (q["i1"], q["i2"]):
            b.net(m, edge_ns=5)
        sig.append(q)
    b.net("DRV_VCP", kind="analog", v=(0, 10), weight=1.0)
    b.net("DRV_VINT", kind="analog", v=(0, 5), weight=1.0)
    u = add(b, "U", "DRV8833PWPR", pins, draws={vm: 2 * top}, gap=0.4)
    C(b, "10u", vm, near=at(u, "VM", 3, 10, why="switching loop"))
    C(b, "10u", vm, near=at(u, "VM", 8, 4, why="takes the PWM ripple"))
    C(b, "10n", "DRV_VCP", vm, near=at(u, "VCP", 3, 8))
    C(b, "2.2u", "DRV_VINT", near=at(u, "VINT", 3, 8))
    R(b, "100k", "MOTOR_EN", "GND")
    R(b, "10k", vdd, "MOTOR_FAULT_N")
    for h, q in zip("AB", sig):
        r = add(b, "R", "RL1206FR-070R56L", {"1": q["s"], "2": "GND"}, value="0.56 1%", near=at(u, f"{h}ISEN", 4, 6), draws={q["s"]: top})
        r.watts, r.tol = top ** 2 * ohm, 0.01
        for net, pin in ((q["a"], f"{h}OUT1"), (q["b"], f"{h}OUT2"), (q["s"], f"{h}ISEN")):
            b.nets[net].source = (u.ref, pin)
    heat = 2 * top ** 2 * k["rds"] + 0.02
    u.watts = heat
    for q in sig:
        for m in (q["a"], q["b"]):
            b.gives(m, 0.16 / ohm, "0.16 V across 0.56 ohm, the lowest corner of its current limit")
    b.calc("Motor current limit, lowest", 0.16 / ohm, "A", 0.25, None, "0.16 V / 0.56 ohm", "TI SLVSAR1E p. 7", why="what a small gear motor needs to start")
    b.calc("Motor current limit, highest", top, "A", None, 1.0, "0.24 V / 0.56 ohm", "TI SLVSAR1E p. 7. The bridge stands 1.5 A")
    b.calc("Motor plug current", top, "A", None, catalogue.part("S3B-ZR-SM4A-TF(LF)(SN)")["amps"] * 0.6, "the highest current limit", "JST ZH: 1 A with AWG 26, takes AWG 32 to 26, so 60 % used")
    b.calc("Sense resistor heat", top ** 2 * ohm, "W", None, rs["watts"] * 0.6, "I^2 R", "60 % of the 250 mW rating")
    b.calc("DRV8833PWPR junction", calc.junction(b.ambient[1] + b.board_rise, heat, k["theta"]), "C", None, 125, "T_ambient + board rise + 2 I^2 R_DS(on) theta_JA", "TI SLVSAR1E p. 5 and 6")
    b.calc("Motor supply at the lowest cell voltage", b.nets[vm].v[0], "V", k["vm"][0], None, "cell minus all drops", "TI SLVSAR1E p. 5")
    b.note(f"Speed: PWM of {khz} kHz on IN1 or IN2, the other one low. Both motors stop when MOTOR_EN is low, which it is until firmware raises it. MOTOR_FAULT_N low: short, overload or heat.")
    b.note("Solder 100 nF across each motor, at the motor, against the noise of its brushes. The third pin of its plug is for the motor case or a shield.")
    mcu.pwm("motor PWM", [m for q in sig for m in (q["i1"], q["i2"])])
    mcu.io("MOTOR_EN", quiet=True)
    mcu.io("MOTOR_FAULT_N")
    for n, q, slide in zip(names, sig, slides):
        b.group(f"{n.title()} motor and encoder", sheet)
        raw = [f"{n}_ENC_A_IN", f"{n}_ENC_B_IN"]
        add(b, "J", "S3B-ZR-SM4A-TF(LF)(SN)", {"1": q["a"], "2": q["b"], "3": "GND", "MP": "GND"}, edge=edge, slide=slide[0], labels={"1": "M+", "2": "M-", "3": "GND"},
            value=f"{n} MOTOR", draws={q["a"]: top, q["b"]: top})
        j = add(b, "J", "S4B-ZR-SM4A-TF(LF)(SN)", {"1": vdd, "2": raw[0], "3": raw[1], "4": "GND", "MP": "GND"}, edge=edge, slide=slide[1],
                labels={"1": "3V3", "2": "A", "3": "B", "4": "GND"}, value=f"{n} ENC", draws={vdd: 0.02})
        for net, pin in zip(raw, "23"):
            out = net[:-3]
            b.net(net, v=(0, 3.4), weight=0.8)
            R(b, "10k", vdd, net, near=at(j, pin, 12, 1.5, mine="2"))
            R(b, "1k", net, out, near=at(j, pin, 14, 1.5))
            C(b, "1n", out, near=at(mcu.part, "@" + out, 8, 2, why="filter at the processor"))
            mcu.io(out)
    corner = calc.rc_corner(11e3, 1e-9)
    b.calc("Encoder filter corner", corner / 1000, "kHz", 7.5, 200, "1 / (2 pi (R_pullup + R) C)", "2.5 x 3 kHz: 12 pulses at 15 000 turns a minute", why="slowest case: open-collector encoder on the pull-up")
    return u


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
