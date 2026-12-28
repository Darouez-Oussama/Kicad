"""One Li-ion cell: its connector, its charger, the switch, and 3.3 V from whatever is left in it."""
from .. import calc, catalogue
from .base import C, R, add, at, led

CELL = (3.2, 4.2)               # volts of a cell in use. Below 3.2 V under load the firmware stops the robot


def cell(b, out="VBAT", amps=1.8, edge="W", slide=(), sheet="Power"):
    """Battery connector that survives a plug with exchanged wires, which is common with this connector: nobody agreed on its polarity.

    A single MOSFET is not enough here. The charger behind it would hold it open against a reversed cell. So its gate is driven from the battery's side: only a cell the
    right way round turns the N-channel on, and that turns the P-channel on. 22k past the switch lets the charger wake a cell whose protection has tripped."""
    b.group("Battery connector", sheet)
    raw, fused, gate, sense = "BATT_IN", "BATT_F", "BATT_GATE", "BATT_OK"
    for n in (raw, fused):
        b.net(n, kind="power", v=(2.5, 4.25), work=CELL, amps=amps)
    b.rail(out, (2.5, 4.25), amps, drop=0.05)
    b.nets[out].work = (CELL[0] - 0.2, 4.25)
    k = catalogue.part("A2001WR-S-2P")
    j = add(b, "J", "A2001WR-S-2P", {"1": raw, "2": "GND", "MP": "GND"}, edge=edge, slide=slide, labels={"1": "+", "2": "-"}, value="LiPo 3.7V")
    b.calc("Battery plug current", amps, "A", None, k["amps"], "both motors at their limit and a Wi-Fi burst, at 3.2 V", k["about"])
    f = add(b, "F", "0466003.NRHF", {"1": raw, "2": fused}, value="3A fast 1206", near=at(j, "1", 9, 3), draws={raw: amps})
    b.calc("Battery fuse loading", amps / 3.0, "", None, 0.75, "I / I_rated", "Littelfuse: run at 75 % or less at 25 C")
    p = add(b, "Q", "AON7421", {"D": fused, "S": out, "G": gate}, near=at(f, "2", 7, 3, mine="5"), draws={fused: amps})
    n = add(b, "Q", "BSS138", {"D": gate, "S": "GND", "G": sense}, near=at(p, "G", 6, 2, mine="3"))
    for m in (gate, sense):
        b.net(m, v=(-4.3, 4.3), weight=0.6)
    R(b, "470k", gate, out, near=at(p, "G", 5, 2))
    R(b, "10k", fused, sense, near=at(n, "1", 5, 2, mine="2"))
    R(b, "22k", out, fused, near=at(p, "D", 6, 2, mine="2"))
    add(b, "D", "BAT54S,215", {"1": "GND", "2": out, "3": out}, near=at(p, "S", 7, 2, mine="3"), value="BAT54S")
    q = catalogue.part("AON7421")
    heat = amps ** 2 * q["rds"] * 1.4
    p.watts = heat
    b.calc("Battery MOSFET junction", calc.junction(b.ambient[1] + b.board_rise, heat, q["theta"]), "C", None, 125, "T_ambient + board rise + I^2 R_DS(on) 1.4 (hot) theta_JA", q["about"])
    leak = 0.3e-6
    b.calc("Gate of the battery MOSFET that leakage opens, reversed cell", leak * 470e3, "V", None, 0.4, "0.3 uA x 470k: 100 nA at 25 C, ten times that at 125 C, so 0.3 uA at 70 C", "onsemi BSS138/D p. 2; AOS AON7421 p. 2: it starts to conduct at 0.5 V",
           why="an AO3400A may leak 5 uA when it is warm, and with 1M the protection would fail")
    b.calc("Pulse through the battery MOSFET, reversed cell on a charged board", 36.8, "A", None, q["idm"] * 0.85, "simulated in experiments/reversed_cell.py: both cells full, 0.12 ohm and 0.15 uH of cell, fuse and wire",
           "AOS AON7421 p. 1: 200 A pulsed", why="somebody changes the cell while the board is switched off. An AO3401A would see 29.6 A and stands 27")
    b.calc("Current that this MOSFET breaks, against its avalanche rating", 36.8, "A", None, q["ias"] * 0.85, "the same. 0.1 mJ in the wires", "AOS AON7421 p. 1: 50 A, 125 mJ", why="the inductance of the wires kicks to its breakdown voltage when it opens")
    b.nets[raw].source, b.nets[fused].source, b.nets[out].source = (j.ref, "1"), (f.ref, "2"), (p.ref, "S")
    b.nets[raw].fuse = b.nets[fused].fuse = b.nets[out].fuse = 3.0
    b.note("One Li-ion or LiPo cell with its own protection circuit. The board has no cut-off for a flat cell except the firmware: stop below 3.2 V under load. A plug with exchanged "
           "wires does nothing, also when the board is still charged. The diode keeps the charger's BAT pin above -0.3 V then.")
    return out


def charger(b, vin, cell_, out="VSYS", vdd="+3V3", amps=1.8, charge=0.4, sheet="Power"):
    """BQ24074: charges the cell from USB and feeds the board from USB first. The board also runs with a flat cell, or without one."""
    k = catalogue.part("BQ24074RGTR")
    b.group(f"Charger, {charge:g} A", sheet)
    b.rail(out, (CELL[0] - 0.45, 4.5), amps, drop=0.06)
    u = add(b, "U", "BQ24074RGTR", {"IN": vin, "BAT": cell_, "OUT": out, "VSS": "GND", "~{CE}": "GND", "EN1": out, "EN2": "GND", "TS": "CHG_TS", "ISET": "CHG_ISET", "ILIM": "CHG_ILIM", "TMR": "CHG_TMR",
                                    "~{CHG}": "CHG_LED", "~{PGOOD}": "USB_OK_N"}, nc={"ITERM": "default: stop at a tenth of the charge current"}, draws={vin: 0.5}, gap=0.3)
    iset = min((r for r in (1.5e3, 2.2e3, 3.3e3, 4.7e3)), key=lambda r: abs(k["kiset"][1] / r - charge))
    text = {1.5e3: "1.5k", 2.2e3: "2.2k", 3.3e3: "3.3k", 4.7e3: "4.7k"}[iset]
    for net, value, pin in (("CHG_TS", "10k", "TS"), ("CHG_ISET", text, "ISET"), ("CHG_ILIM", "3.3k", "ILIM"), ("CHG_TMR", "68k", "TMR")):
        b.net(net, kind="analog", weight=0.8)
        R(b, value, net, "GND", near=at(u, pin, 5, 4))
    C(b, "1u", vin, near=at(u, "IN", 3, 8))
    C(b, "4.7u", cell_, near=at(u, "BAT", 3, 8))
    C(b, "10u", out, near=at(u, "OUT", 3, 8))
    b.calc("Charge current, highest", k["kiset"][2] / iset * 1000, "mA", None, 500, f"K_ISET(max) / {text}", "TI SLUS810K p. 9. Fine for cells of 500 mAh and more")
    b.calc("Safety timer", 10 * 36 * 68 / 3600, "h", 6, 10, "10 x K_TMR(min) x 68k", "TI SLUS810K p. 23", why="a cell of 2000 mAh takes about 5 h at 0.4 A")
    b.calc("Drop across the battery switch", amps * 100, "mV", None, 195, f"{amps:g} A x 100 mV / A, the highest", "TI SLUS810K p. 8: 200 mV cuts the output off", why="this decides how much the motors may take")
    fill = (5.5 - CELL[0]) * k["kiset"][2] / iset + (5.5 - 4.4) * max(0.0, 0.5 - k["kiset"][2] / iset)
    feed = (5.5 - CELL[0] + 0.1) * 0.5                       # the board takes more than USB gives, so OUT sinks to the cell and USB is led down to it
    heat = max(fill, feed)
    u.watts = heat
    b.calc("BQ24074RGTR junction", calc.junction(b.ambient[1] + b.board_rise, heat, k["theta"]), "C", None, 125, f"T_ambient + board rise + P theta_JA, 5.5 V in, cell at 3.2 V: {fill:.2f} W while it charges, {feed:.2f} W while it helps to drive",
           "TI SLUS810K p. 24: above 125 C it charges slower, at 155 C it leaves the board to the cell")
    b.nets[out].source = (u.ref, "OUT")
    R(b, "10k", vdd, "USB_OK_N")
    b.net("CHG_LED", weight=0.4)
    led(b, "CHG_LED", out, "red", name="CHARGE", sink=True)
    b.note("EN1 high, EN2 low: at most 500 mA from USB. The board comes first, the cell gets the rest, and helps when the board needs more. No thermistor: charge between 0 and 45 C only.")
    b.hazard("Lithium charging: a wrong cell, a damaged one or a wrong charge current can start a fire.")
    b.note("USB_OK_N is low while a usable USB supply is plugged in.")
    b.note("CHARGE lights while the cell charges, blinks when the timer has run out, and is dark when it is full. It also works while the robot is switched off.")
    return u


def switch(b, supply, on="PWR_ON", edge="W", slide=(), sheet="Power"):
    """Slide switch that only carries a signal: it enables the 3.3 V converter. Everything behind that is off, and the charger is not."""
    b.group("Power switch", sheet)
    b.net(on, v=(0, 4.5), weight=0.6)
    s = add(b, "SW", "PCM12SMTR", {"1": supply, "2": on, "3": "SW_OFF"}, edge=edge, slide=slide, labels={"1": "ON", "3": "OFF"}, value="POWER")
    R(b, "1M", on, "GND")
    R(b, "1k", "SW_OFF", "GND")                            # the sheet does not say that it opens before it closes. Straight to ground, a bridging lever would blow the battery fuse
    b.net("SW_OFF", weight=0.4)
    C(b, "100n", on)                                       # holds the converter on for 10 ms while a contact bounces on a shaking robot
    off = 6.5 + 4.2 / 0.285 + 4.2 / 0.47 + 2.5 + 1.0
    b.calc("Drain of the cell while switched off", off, "uA", None, 50, "charger 6.5 + 4.2 V / 285 k inside its EN1 pin + 4.2 V / 470 k at the battery MOSFET + motor driver asleep 2.5 + converter 1.0", "TI datasheets, highest figures at 85 C", why="1000 mAh last for years, the cell's own ageing is faster")
    b.note("Lever towards terminal 1 is ON. 1 M holds the converter off while the lever moves.")
    return s


def buckboost(b, vin, out, amps, enable, sheet="Power"):
    """TPS63001: 3.3 V from a cell that is full (4.2 V) and from one that is nearly empty (3.0 V)."""
    k, ind = catalogue.part("TPS63001DRCR"), catalogue.part("FNR5040S2R2MT")
    b.group(f"{k['vout']:g} V buck-boost, {amps:g} A", sheet)
    lo = b.nets[vin].v[0]
    b.rail(out, (3.2, 3.4), amps)
    for n in ("BB_L1", "BB_L2"):
        b.net(n, kind="switch", v=(-0.3, 4.8), amps=amps * 1.3, edge_ns=5, weight=2.0)
    b.net("BB_VINA", kind="analog", weight=0.8)
    u = add(b, "U", "TPS63001DRCR", {"VIN": vin, "VINA": "BB_VINA", "EN": enable, "PS/SYNC": "GND", "L1": "BB_L1", "L2": "BB_L2", "VOUT": out, "FB": out, "GND": "GND", "PGND": "GND"}, gap=0.3)
    l = add(b, "L", "FNR5040S2R2MT", {"1": "BB_L1", "2": "BB_L2"}, value="2.2u", near=[at(u, "L1", 4, 8, why="short switch nodes"), at(u, "L2", 4, 8, mine="2")], draws={"BB_L1": amps})
    C(b, "10u", vin, near=at(u, "VIN", 2.5, 12, why="input loop"))
    outs = [C(b, "22u", out, near=at(u, "VOUT", 3.5, 8, why="output loop")) for _ in range(2)]
    R(b, "100", vin, "BB_VINA", near=at(u, "VINA", 5, 3, mine="2"))
    C(b, "100n", "BB_VINA", near=at(u, "VINA", 3, 8))
    b.nets[out].source, b.nets["BB_L1"].source, b.nets["BB_L2"].source = (u.ref, "VOUT"), (u.ref, "L1"), (l.ref, "2")
    d = max(0.0, 1 - lo / k["vout"])
    avg = amps / (0.88 * (1 - d))
    peak = avg + lo * d / (2 * k["freq"] * ind["henry"] * 0.8)
    b.calc("Switch current at the lowest input", avg, "A", None, k["iswitch"] * 0.8, f"I / (0.88 (1 - D)), D = 1 - {lo:.2f} / 3.3", "TI SLVS520C p. 5: 1.6 A average limit, 80 % used")
    b.calc("Inductor peak against saturation", peak, "A", None, ind["isat"] * 0.8, "I_avg + V_in D / (2 f 0.8 L)", ind["about"])
    b.calc("Output capacitance left at bias", sum(22 * calc.x7r_left(3.3, 25, "0805") for _ in outs), "uF", 15, None, "2 x 22 uF at 3.3 V", "TI SLVS520C p. 12: 15 uF")
    loss = amps * k["vout"] * (1 / 0.88 - 1)
    u.watts = loss
    b.calc("TPS63001DRCR junction", calc.junction(b.ambient[1] + b.board_rise, loss, k["theta"]), "C", None, 125, "T_ambient + board rise + P theta_JA, 88 % efficiency", "TI SLVS520C p. 16")
    u.draws[vin] = amps * k["vout"] / 0.88 / lo
    b.note("Off means off: the converter disconnects its output, so nothing reaches the processor.")
    return out


def cell_sense(b, mcu, on, sheet="Power"):
    """The cell's voltage at the converter, taken behind the switch, so that nothing pushes into an unpowered processor."""
    b.group("Battery measurement", sheet)
    net = "VCELL_SENSE"
    b.net(net, kind="analog", v=(0, 2.3), weight=0.6)
    R(b, "100k", on, net)
    R(b, "100k", net, "GND")
    C(b, "100n", net, near=at(mcu.part, "@" + net, 6, 3, why="filter at the converter pin"))
    b.calc("Cell voltage at the converter", 4.5 * 101 / 200, "V", None, 2.9, "V / 2, 1 % parts", "ESP32-S3: 0 to 2.9 V with 12 dB attenuation")
    add(b, "D", "BAT54S,215", {"1": "GND", "2": str(mcu.vdd), "3": net}, near=at(mcu.part, "@" + net, 9, 2, mine="3", why="clamp before the pin"), value="BAT54S")
    mcu.adc([net])
    b.note("The clamp matters when 3.3 V is missing: in the first milliseconds, and when somebody shorts it on a plug.")
    b.note("While USB is plugged in this shows 4.4 V, which is the charger's output and not the cell.")
    return net
