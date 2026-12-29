"""USB, Ethernet, CAN, RS-485 and I2C, from the chip to the connector."""
from .. import calc, catalogue, field
from .base import C, R, add, at


def usb_c(b, dp, dm, vbus="VBUS", edge="E", slide=(), series=None, esd_rail=None, sense=None, bulk="", sheet="Interfaces"):
    """USB 2.0 device on USB-C. dp, dm: nets at the MCU. series: ohms at the MCU when its PHY needs them (RP2040: 27).

    bulk: the capacitor at the connector, 1 uF unless a large one follows behind a diode.
    sense: the Mcu of a board that has another supply. It must see the bus voltage and stay silent without it."""
    b.group("USB-C device", sheet)
    b.net(vbus, kind="power", v=(4.4, 5.5), amps=0.5, drop=0.1)
    cp, cm = ("USB_CP", "USB_CM") if series else (dp, dm)
    b.pair(cp, cm, 90, edge_ns=4, weight=1.5)
    if series:
        b.pair(dp, dm, 90, edge_ns=4, weight=1.5)
    j = add(b, "J", "TYPE-C-31-M-12", {"VBUS": vbus, "GND": "GND", "SHIELD": "GND", "D+": cp, "D-": cm, "CC1": "CC1", "CC2": "CC2"},
            nc={"SBU1": "sideband, unused in USB 2.0", "SBU2": "sideband, unused in USB 2.0"}, edge=edge, slide=slide, value="USB-C")
    other = any(n.kind == "power" and n.source and n.source[0].startswith("J") for n in b.nets.values())          # a battery, a screw terminal
    shared = other or any(p.ref[0] == "D" and p.pins.get("2") == vbus for p in b.parts.values())
    if shared and not esd_rail:
        esd_rail = "USB_CLAMP"
        b.net(esd_rail, v=(0, 5.5), weight=0.8)
        b.note("The ESD array's supply pin is not on VBUS. Through its inner diodes the pull-up of D+ would feed an open port to about 1.9 V while the board runs from its other "
               "supply, and a USB-C source waits for less than 0.8 V.")
    guard = add(b, "U", "USBLC6-2SC6", {"I/O1": cm, "I/O2": cp, "GND": "GND", "VBUS": esd_rail or vbus}, near=[at(j, "A7", 6, 5, why="ESD at the connector")], value="USBLC6")
    if shared:
        C(b, "100n", esd_rail, near=at(guard, "5", 3, 6, why="takes the charge of an ESD strike"))
    for cc in ("CC1", "CC2"):
        b.net(cc, weight=0.8)
        R(b, "5.1k", cc, "GND", near=at(j, cc, 5, 3))
    C(b, bulk or ("1u" if b.nets[vbus].v[1] < 6 else "2.2u"), vbus, near=at(j, "A4", 6, 3))
    b.nets[vbus].source = (j.ref, "VBUS")
    if series:
        for a, z in ((cp, dp), (cm, dm)):
            R(b, str(series), a, z)
    if sense:
        b.net("VBUS_SENSE", weight=0.6)
        R(b, "33k", vbus, "VBUS_SENSE")
        R(b, "56k", "VBUS_SENSE", "GND")
        k = lambda v, t, z: v * 56 * z / (33 * t + 56 * z)
        b.calc("Bus sensing, weakest high level", calc.corners(k, 4.4, (.99, 1.01), (.99, 1.01))[0], "V", 0.7 * 3.366, None, "4.4 V x 56k / (33k + 56k), 1 % parts", "STM32 V_IH = 0.7 V_DD")
        b.calc("Bus sensing with the chip unpowered", calc.corners(k, 5.5, (.99, 1.01), (.99, 1.01))[1], "V", None, 4.0, "5.5 V x 56k / (33k + 56k)", "STM32F4 five-volt tolerant pins: V_DD + 4.0 V, V_DD = 0")
        sense.io("VBUS_SENSE")
    b.calc("USB full speed: longest track that needs no impedance control", calc.critical_mm(4.0), "mm", None, None, "t_edge / 6 * c / sqrt(er_eff)",
           "USB 2.0 7.1.2: full-speed edges are 4 to 20 ns")
    b.note("5.1 k on each CC pin asks a USB-C source for 5 V. The board never drives VBUS.")
    return j


def pair_geometry(b, ohms, layer="F.Cu"):
    h, er = b.stack.reference(layer)
    lim = b.stack.limits
    return field.pair_for(ohms, h, b.stack.copper[0].um / 1000, er, track=lim["track"], space=lim["clearance"], mask=b.stack.mask_mm, mask_er=b.stack.mask_er)


def ethernet(b, mcu, vdd, edge="S", slide=(), sheet="Ethernet"):
    """LAN8742A in RMII with its own 25 MHz crystal, 50 MHz to the MCU, and an RJ45 with magnetics.

    The circuit follows ST's NUCLEO-H723ZG (MB1364) and the Microchip datasheet's single-supply drawing."""
    from .mcu import crystal
    k = catalogue.part("LAN8742AI-CZ-TR")
    b.group("10/100 Ethernet PHY", sheet)
    va = "+3V3_ETH"
    b.rail(va, b.nets[vdd].v, 0.1, drop=0.08)
    fast = dict(edge_ns=1.0, z0=50, max_mm=60, timing="RMII timing was calculated for this length")
    phy = {"RXD0": "ETH_RXD0_P", "RXD1": "ETH_RXD1_P", "CRS": "ETH_CRS_DV_P", "CLK": "ETH_REFCLK_P"}
    for n in (*phy.values(), "ETH_RXD0", "ETH_RXD1", "ETH_CRS_DV", "ETH_TXD0", "ETH_TXD1", "ETH_TX_EN"):
        b.net(n, weight=1.2, **fast)
    for n in ("ETH_REFCLK", phy["CLK"]):
        b.net(n, kind="clock", weight=1.5, **fast)
    b.net("ETH_MDC", weight=0.8), b.net("ETH_MDIO", weight=0.8)
    for p, n in (("ETH_TXP", "ETH_TXN"), ("ETH_RXP", "ETH_RXN")):
        b.pair(p, n, 100, edge_ns=4, max_mm=50, weight=2.0, layers=("F.Cu",))
    u = add(b, "U", "LAN8742AI-CZ-TR", {
        "VDD2A": va, "VDD1A": va, "VDDIO": vdd, "VDDCR": "ETH_VDDCR", "VSS": "GND", "LED2/~{INTSEL}": "ETH_LED2", "LED1/REGOFF": "ETH_LED1",
        "RXD1/MODE1": phy["RXD1"], "RXD0/MODE0": phy["RXD0"], "CRS_DV/MODE2": phy["CRS"], "RXER/PHYAD0": "ETH_PHYAD0", "MDIO": "ETH_MDIO", "MDC": "ETH_MDC",
        "~{INT}/REFCLKO": phy["CLK"], "~{RST}": "ETH_NRST", "TXEN": "ETH_TX_EN", "TXD0": "ETH_TXD0", "TXD1": "ETH_TXD1", "TXN": "ETH_TXN", "TXP": "ETH_TXP",
        "RXN": "ETH_RXN", "RXP": "ETH_RXP", "RBIAS": "ETH_RBIAS"}, gap=1.0, draws={vdd: k["amps"] * 0.4, va: k["amps"] * 0.6})
    u.watts = 0.25
    fb = add(b, "FB", "BLM18AG601SN1D", {"1": vdd, "2": va}, value="600R", near=at(u, "1", 9, 3, mine="2"))
    fb.draws[vdd] = k["amps"] * 0.6
    b.nets[va].source = (fb.ref, "2")
    b.nets["ETH_VDDCR"].kind, b.nets["ETH_VDDCR"].v = "power", (1.1, 1.3)
    C(b, "10u", va, near=at(u, "1", 6, 3))
    for pin, net, v in (("1", va, "100n"), ("19", va, "100n"), ("9", vdd, "100n"), ("6", "ETH_VDDCR", "1u"), ("6", "ETH_VDDCR", "470p")):
        C(b, v, net, near=at(u, pin, 2.8, 10, why="PHY supply pin"))
    R(b, "12.1k", "ETH_RBIAS", "GND", near=at(u, "24", 3.5, 8, why="bias current reference"))
    for a, z in ((phy["RXD0"], "ETH_RXD0"), (phy["RXD1"], "ETH_RXD1"), (phy["CRS"], "ETH_CRS_DV"), (phy["CLK"], "ETH_REFCLK")):
        pin = next(n for n, m in u.pins.items() if m == a)
        R(b, "33", a, z, near=at(u, pin, 5, 6, why="series termination at the driver"))
    for n in (phy["RXD0"], phy["RXD1"], phy["CRS"]):
        R(b, "10k", vdd, n, near=at(u, next(q for q, m in u.pins.items() if m == n), 9, 2, mine="2"))
    R(b, "10k", "ETH_PHYAD0", "GND")
    R(b, "10k", "ETH_NRST", "GND")
    b.net("ETH_NRST", weight=0.5)
    mcu.io("ETH_NRST")
    R(b, "4.7k", "ETH_TX_EN", "GND", near=at(u, "16", 12, 1.5))
    b.note("The PHY stays in reset until firmware raises ETH_NRST. It needs 25 ms after its supplies are good (LAN8742A table 5-11), and the chip's own reset is over long "
           "before that. Raise it first, then start the MAC, whose clock comes from the PHY. TX_EN is held low until then.")
    R(b, "1.5k", vdd, "ETH_MDIO")
    b.answer("LAN8742AI-CZ-TR", "reset", "ETH_NRST is pulled low and only firmware raises it, long after the chip's own reset is over")
    b.note("Straps: MODE = 111 (auto-negotiate), PHY address 0, REGOFF = 0 (internal 1.2 V on), nINTSEL = 0 (50 MHz out on pin 14).")
    b.calc("RMII series resistor + driver", 33 + 17, "ohm", 40, 60, "R + R_out (about 17 ohm)", "matches the 50 ohm track")
    fly = calc.delay_ns(60) * 2                       # the clock travels one way, the data the other
    b.calc("RMII receive margin at 60 mm", 20 - 7.0 - 2.0 - fly, "ns", 0.5, None, "20 - t_oval(PHY) 7.0 - t_su(MCU) 2.0 - 2 x flight", "LAN8742A table 5.12, STM32F407 RMII table")
    b.calc("RMII transmit margin at 60 mm", 20 - 11.5 - 7.5 - fly, "ns", 0.1, None, "20 - t_d(TXD) 11.5 - t_su(PHY) 7.5 - 2 x flight", "STM32F407 RMII table, LAN8742A table 5.12",
           why="the tight one: only 1 ns is left for both tracks, which is why every RMII track is limited to 60 mm")
    crystal(b, u, "XTAL1/CLKIN", "XTAL2", "X322525MMB4SI", series="499", name="ETHX")
    b.note("499 ohm in series with XTAL2: the PHY drives a small 10 pF crystal too hard without it (LAN8742A table 5-17: 495 to 505 ohm for 100 uW crystals).")
    # line side
    b.group("RJ45 and line termination", sheet)
    j = add(b, "J", "HR911105A", {"TD+": "ETH_TXP", "TD-": "ETH_TXN", "RD+": "ETH_RXP", "RD-": "ETH_RXN", "TCT": va, "RCT": va, "8": "ETH_SHIELD", "SH": "ETH_SHIELD",
                                  "12": "ETH_LED1", "11": "ETH_LED1_K", "9": "ETH_LED2", "10": "ETH_LED2_K"}, nc=["7"], edge=edge, slide=slide, value="ETHERNET")
    for n, pin in (("ETH_TXP", "21"), ("ETH_TXN", "20"), ("ETH_RXP", "23"), ("ETH_RXN", "22")):
        R(b, "49.9", va, n, near=at(u, pin, 6, 6, mine="2", why="termination at the PHY"))
    for pin in ("4", "5"):
        C(b, "100n", va, near=at(j, pin, 6, 4, why="centre tap"))
    for i in ("1", "2"):
        b.net(f"ETH_LED{i}", weight=0.4), b.net(f"ETH_LED{i}_K", weight=0.4)
        R(b, "270", f"ETH_LED{i}_K", "GND")
        R(b, "10k", f"ETH_LED{i}", "GND")
    b.net("ETH_SHIELD", weight=0.4)
    R(b, "1M", "ETH_SHIELD", "GND")
    p = b.part("C", "Device:C", "4.7n 2kV", "Capacitor_SMD:C_1206_3216Metric", {"1": "ETH_SHIELD", "2": "GND"}, lcsc="C41017", mpn="1206B472K202NT")
    p.seen, p.volts = "jlc", 2000
    geo = pair_geometry(b, 100)
    if geo:
        h, er = b.stack.reference("F.Cu")
        b.calc("Ethernet pair impedance", field.line(geo[0], h, 0.035, er, gap=geo[1])[0], "ohm", 90, 110, f"field solver, {geo[0]:g} mm tracks, {geo[1]:g} mm gap",
               "100BASE-TX: 100 ohm +-10 %")
    mcu.need("RMII", {"ETH_REFCLK": "ETH_REF_CLK", "ETH_MDIO": "ETH_MDIO", "ETH_MDC": "ETH_MDC", "ETH_CRS_DV": "ETH_CRS_DV", "ETH_RXD0": "ETH_RXD0", "ETH_RXD1": "ETH_RXD1",
                      "ETH_TX_EN": "ETH_TX_EN", "ETH_TXD0": "ETH_TXD0", "ETH_TXD1": "ETH_TXD1"})
    b.apart.append((u.ref, j.ref, 24, 0.5))
    return u, j


def _bus_guard(b, j, a, z, key, chip):
    """Both bus lines clamped at the terminal. The clamp must stand the supply beside it, and the transceiver must stand what the clamp lets through."""
    top = _highest(b)
    if top > catalogue.part(key)["hold"]:                    # a 24 V supply is charged with 28 V, and its wire lies beside the bus
        key = "PESD2CANFD36LT-QR"
    k = catalogue.part(key)
    add(b, "D", key, {"1": a, "2": z, "3": "GND"}, near=[at(j, "1", 9, 4, why="surge protection at the terminal"), at(j, "2", 9, 4, mine="2")], value=key.split("-")[0].removesuffix("LT1G").removesuffix("LT"))
    b.note(f"The TVS takes ESD and surges on the cable. A steady voltage above {k['hold']:g} V on a bus wire burns it.")
    b.calc("Surge that the TVS lets through to the bus pins", k["lets"], "V", None, chip["bus"], "clamping voltage at the rated surge", chip["about"], why="so no resistors are needed between them, which would cost bus level")
    b.calc("Steady voltage that a bus wire may touch, termination off", min(k["hold"], chip["bus"]), "V", top, None, "the smaller of TVS standoff and transceiver rating", f"at least the {top:g} V that lies on the next terminal or in a vehicle")


def _highest(b):
    return max([n.work[1] for n in b.nets.values() if n.work] + [12.0])


def _terminator(b, j, a, z, name):
    """120 ohm that a jumper cap puts across the bus."""
    mid, key, top = f"{name}_TERM", "RC2512FK-7W120RL", _highest(b)          # large, because a wire in the wrong clamp puts the supply across it
    b.net(mid, v=b.nets[a].v, weight=0.6)
    if top ** 2 / 120 <= 0.9 * catalogue.part(key)["watts"]:
        add(b, "R", key, {"1": a, "2": mid}, value="120", near=at(j, "1", 14, 2))
    else:                                                    # four in a square are 120 ohm again, and each gets a quarter of the heat
        b.net(f"{name}_MID", v=b.nets[a].v, weight=0.6)
        first = add(b, "R", key, {"1": a, "2": f"{name}_MID"}, value="120", near=at(j, "1", 14, 2))
        for pair in ((a, f"{name}_MID"), (f"{name}_MID", mid), (f"{name}_MID", mid)):
            add(b, "R", key, dict(zip("12", pair)), value="120", near=at(first, "2", 10, 1, mine="2" if pair[0] == a else "1"))
        b.calc(f"{name} termination with the supply across it", top ** 2 / 120 / 4, "W", None, 0.9 * catalogue.part(key)["watts"], f"({top:g} V)^2 / 120 / 4", "four resistors of 2 W")
    jp = add(b, "JP", "PZ254V-11-02P", {"1": mid, "2": z}, value="120R", near=at(j, "2", 16, 1, mine="2"))
    jp.note = "Needs a 2.54 mm jumper cap, fitted only on the two boards at the ends of the bus"


def can(b, mcu, vdd, tx="CAN_TX", rx="CAN_RX", edge="W", slide=(), terminate=True, instances=("CAN1", "CAN2", "FDCAN1", "FDCAN2"), sheet="Interfaces", name="CAN"):
    """3.3 V CAN transceiver to a screw terminal, with surge protection and a termination that a jumper switches on."""
    b.group("CAN bus", sheet)
    k = catalogue.part("TCAN3414DR")
    b.pair(f"{name}_H", f"{name}_L", 120, edge_ns=30, weight=1.2)
    for n in (f"{name}_H", f"{name}_L"):
        b.nets[n].v = (-2, 7)
    u = add(b, "U", "TCAN3414DR", {"TXD": tx, "RXD": rx, "VCC": vdd, "GND": "GND", "CANH": f"{name}_H", "CANL": f"{name}_L", "STB": "GND", "SHDN": "GND"}, draws={vdd: k["amps"]})
    C(b, "100n", vdd, near=at(u, "3", 2.6, 8))
    R(b, "10k", vdd, tx, near=at(u, "1", 8, 2, mine="2"))
    b.note("10 k holds TX at the recessive level while the controller is in reset. The transceiver's own pull-up is weak, and a chip that pulls its pins down in reset would "
           "block the whole bus until the transceiver's time-out.")
    j = add(b, "J", "MKDS 1,5/3-5,08", {"1": f"{name}_H", "2": f"{name}_L", "3": "GND"}, edge=edge, slide=slide, labels={"1": "H", "2": "L", "3": "GND"}, value="CAN")
    _bus_guard(b, j, f"{name}_H", f"{name}_L", "NUP2105LT1G", k)
    if terminate:
        _terminator(b, j, f"{name}_H", f"{name}_L", name)
        b.calc("CAN termination heat", 3.0 ** 2 / 120, "W", None, 0.08, "V_diff^2 / R at 3 V", "0603 is rated 0.1 W")
    if mcu:
        options = [i for i in instances if f"{i}_TX" in mcu.funcs]
        if options:
            mcu.need("CAN", {tx: "{n}_TX", rx: "{n}_RX"}, options)
        else:
            mcu.io(tx, rx)
    return u, j


def rs485(b, mcu, vdd, edge="W", slide=(), name="RS485", sheet="Interfaces"):
    """Half-duplex RS-485 whose receiver reads an idle, open or shorted bus as high, so that the bus needs no bias resistors."""
    b.group("RS-485", sheet)
    k = catalogue.part("THVD2450DR")
    b.pair(f"{name}_A", f"{name}_B", 120, edge_ns=5, weight=1.2)
    for n in ("A", "B"):
        b.nets[f"{name}_{n}"].v = (-7, 12)
    u = add(b, "U", "THVD2450DR", {"RO": f"{name}_RX", "~{RE}": f"{name}_DE", "DE": f"{name}_DE", "DI": f"{name}_TX", "GND": "GND", "A": f"{name}_A", "B": f"{name}_B", "VCC": vdd},
            draws={vdd: k["amps"]})
    C(b, "100n", vdd, near=at(u, "8", 2.6, 8))
    R(b, "10k", f"{name}_DE", "GND")
    R(b, "10k", vdd, f"{name}_RX")                              # the receiver lets go of this line while the board transmits
    j = add(b, "J", "MKDS 1,5/3-5,08", {"1": f"{name}_A", "2": f"{name}_B", "3": "GND"}, edge=edge, slide=slide, labels={"1": "A", "2": "B", "3": "GND"}, value="RS-485")
    _bus_guard(b, j, f"{name}_A", f"{name}_B", "NUP2105LT1G", k)
    _terminator(b, j, f"{name}_A", f"{name}_B", name)
    b.calc("Bus level into two terminations", 1.5, "V", 1.5, None, "V_OD(min) into 54 ohm from 3 V on", "TI THVD2450 table 6.7. RS-485 asks for 1.5 V")
    b.calc("Idle bus inside the fail-safe window", 0, "mV", -40, 40, "no driver, no bias", "TI THVD2450: the output goes high after 10 us within +-40 mV", why="so no bias resistors, which would burn when 12 V touches the bus and may exist only once per bus")
    mcu.uart("RS-485", f"{name}_TX", f"{name}_RX")
    mcu.io(f"{name}_DE")
    b.note("DE is pulled low: the board listens until firmware takes the bus. The edges are fast (5 ns), so keep branches of the bus short.")
    return u, j


def qwiic(b, mcu, vdd, edge="E", slide=(), khz=400, cable_pf=100, name="I2C", sheet="Interfaces", outside=False):
    """I2C on the 4-pin JST-SH connector used by Qwiic and STEMMA QT. outside: the cable leaves the box, where people touch what hangs on it."""
    b.group("I2C connector (Qwiic)", sheet)
    lo, hi = calc.i2c_pullup(3.3, cable_pf + 40, khz)
    r = "2.2k"
    b.calc("I2C pull-up", 2200, "ohm", lo, hi, f"(V - 0.4) / 3 mA to t_r / 0.8473 C at {khz} kHz, {cable_pf + 40} pF", "NXP UM10204")
    j = add(b, "J", "SM04B-SRSS-TB", {"1": "GND", "2": vdd, "3": f"{name}_SDA", "4": f"{name}_SCL", "MP": "GND"}, edge=edge, slide=slide, draws={vdd: 0.1},
            labels={"1": "GND", "2": "3V3", "3": "SDA", "4": "SCL"}, value="QWIIC")
    for n in ("SDA", "SCL"):
        R(b, r, vdd, f"{name}_{n}")
        if not outside:
            b.stands(f"{name}_{n}", "a keyed plug on a short cable inside the device, for ready-made sensor boards that are wired the same way. The pull-ups hold it at 3.3 V")
    if outside:
        add(b, "U", "USBLC6-2SC6", {"1": f"{name}_SDA", "6": f"{name}_SDA", "3": f"{name}_SCL", "4": f"{name}_SCL", "2": "GND", "5": vdd}, near=at(j, "3", 6, 6, mine="1", why="takes the spark at the plug"))
    mcu.i2c("I2C", f"{name}_SDA", f"{name}_SCL")
    return j
