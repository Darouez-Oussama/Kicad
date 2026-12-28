"""Microcontrollers with everything they need to start, be programmed and be debugged."""
import re

from .. import calc, catalogue, library
from ..mcu import Mcu
from .base import C, R, add, at


def crystal(b, chip, xin, xout, key, gm=None, critical=None, series=0, name="HSE"):
    """Crystal, load capacitors and the start-up margin. xin, xout are pins of the chip."""
    k = catalogue.part(key)
    b.group(f"{k['freq'] / 1e6:g} MHz crystal {name}", b.groups[b._group]["sheet"])
    ni, no = f"{name}_IN", f"{name}_OUT"
    for n in (ni, no):
        b.net(n, kind="clock", weight=1.5, max_mm=12)
    b.connect(chip, xin, ni)
    b.connect(chip, xout, no)
    far = f"{name}_X" if series else no
    if series:
        b.net(far, kind="clock", weight=1.5, max_mm=12)
        R(b, str(series), no, far, near=at(chip, xout, 5, 4))
    y = add(b, "Y", key, {"1": ni, "3": far, "G": "GND"}, value=f"{k['freq'] / 1e6:g}MHz {k['cl']:g}pF",
            near=[at(chip, xin, 6, 6, why="crystal loop"), at(chip, xout, 6, 6, mine="3", why="crystal loop")], gap=0.25)
    stray = 4.0
    want = calc.crystal_caps(k["cl"], stray)
    have = min((float(v[:-1]) for v in catalogue.table()["C0603"] if v.endswith("p") and v[:-1].replace(".", "").isdigit()),
               key=lambda c: abs(c - want))
    for net, pin in ((ni, "1"), (far, "3")):
        C(b, f"{have:g}p", net, near=at(y, pin, 3, 6))
    got = have / 2 + stray
    ppm = 1e6 * 0.012 / 2 * (1 / (k["c0"] + got) - 1 / (k["c0"] + k["cl"]))     # motional capacitance about 12 fF
    b.calc(f"{name} load capacitance", got, "pF", k["cl"] - 1.6, k["cl"] + 1.6, f"C/2 + {stray:g} pF stray, C = {have:g} pF",
           "crystal listing", f"about {ppm:+.0f} ppm of pulling")
    if critical:
        b.calc(f"{name} critical transconductance", calc.crystal_gm(k["freq"], k["esr"], k["c0"], got), "mA/V", None, critical, "4 ESR (2 pi f)^2 (C0 + CL)^2",
               "ST AN2867: the datasheet's Gm_crit_max already contains the factor of 5")
    if gm:
        need = calc.crystal_gm(k["freq"], k["esr"], k["c0"], got)
        b.calc(f"{name} oscillator gain margin", gm / need, "x", 5, None, "gm / (4 ESR (2 pi f)^2 (C0 + CL)^2)", "ST AN2867 asks for 5")
    return y


BUTTON = "KMR232NGULCLFS"


def _wetting(b, name, vdd, ohm, source="the board's pull-up"):
    """Contacts need some current to break through their own tarnish."""
    k = catalogue.part(BUTTON)
    b.calc(f"{name} button contact current", b.nets[vdd].v[0] / ohm * 1000, "mA", k["wet"], 50, f"V_DD(min) / {ohm / 1000:g} k, {source}", "C&K KMR2: 1 uA for the ULC version, 1 mA for the ordinary one")


def swd(b, chip, vdd, reset, pins=("PA13", "PA14"), edge="", slide=()):
    """Six-pin debug header in the order of ST's Nucleo: 3V3, SWCLK, GND, SWDIO, reset, ground."""
    b.group("SWD debug header", b.groups[b._group]["sheet"])
    b.connect(chip, pins[0], "SWDIO")
    b.connect(chip, pins[1], "SWCLK")
    return add(b, "J", "PZ254V-11-06P", {"1": vdd, "2": "SWCLK", "3": "GND", "4": "SWDIO", "5": reset, "6": "GND"}, edge=edge, slide=slide,
               face="S" if edge else "", labels={"1": "3V3", "2": "CLK", "3": "GND", "4": "DIO", "5": "RST", "6": "GND"}, value="SWD")


def stm32(b, key, vdd, hse="ABM8-272-T3", hse_pins=("PH0", "PH1"), vcap=(), vdda=(), boot0="BOOT0", reset="NRST", avoid=(), boot="usb", sheet="MCU"):
    """An STM32 with one capacitor per supply pin, filtered analogue supply, crystal, reset, boot strap and SWD.

    boot: "usb" when the board brings USB to the chip, so that the BOOT button is of use. None: no button, programmed over SWD.
    Returns an Mcu, whose need/encoder/pwm/adc/io methods hand signals to the pin planner."""
    k = catalogue.part(key)
    b.group(key, sheet)
    names = {}
    for p in library.symbol(k["symbol"]).pins:
        names.setdefault(p.name, []).append(p.number)
    analog = [n for n in ("VDDA", "VREF+") if n in names]
    pins = {n: "GND" for n in ("VSS", "VSSA", "VREF-", "VSSA/VREF-", "EP") if n in names}
    pins.update({n: vdd for n in ("VDD", "VBAT", "VDDIO2", "VDDUSB") if n in names})
    va = "+3V3A" if analog else ""
    if analog:
        b.rail(va, b.nets[vdd].v, 0.02, drop=0.05)
        pins.update({n: va for n in analog})
    pins[reset] = "NRST"
    b.net("NRST", kind="analog", weight=0.4)
    u = add(b, "U", key, pins, gap=1.1, draws={vdd: k["amps"]})
    u.watts = k["amps"] * 3.3
    b.calc(f"{key} junction", calc.junction(b.ambient[1] + b.board_rise, u.watts, k["theta"]), "C", None, 105, "T_ambient + board rise + P theta_JA", k["about"])
    for num in names.get("VDD", []) + names.get("VBAT", []):
        C(b, "100n", vdd, near=at(u, num, 2.6, 10, why="one per VDD pin"))
    C(b, "4.7u", vdd, near=at(u, names["VDD"][0], 6, 3, why="bulk"))
    if analog:
        fb = add(b, "FB", "BLM18AG601SN1D", {"1": vdd, "2": va}, value="600R")
        fb.draws[vdd] = 0.02
        b.nets[va].source = (fb.ref, "2")
        fb.near.append(at(u, names[analog[0]][0], 8, 2, mine="2"))
        for n in analog:
            C(b, "100n", va, near=at(u, names[n][0], 2.8, 9, why="analogue supply"))
        C(b, "1u", va, near=at(u, names[analog[0]][0], 4.5, 5))
    for i, n in enumerate(vcap, 1):
        b.net(f"VCAP{i}", kind="power", v=(1.2, 1.3), weight=2)
        b.connect(u, n, f"VCAP{i}")
        C(b, "2.2u", f"VCAP{i}", near=at(u, n, 3.0, 12, why="core regulator"))
    # reset and boot
    b.group("Reset and boot", sheet)
    C(b, "100n", "NRST", near=at(u, reset, 8, 2))
    add(b, "SW", BUTTON, {"1": "NRST", "2": "GND"}, value="RESET")
    _wetting(b, "RESET", vdd, 55e3, "the pull-up inside the chip at its highest")
    if boot0 and boot0 in names:
        b.connect(u, boot0, "BOOT0")
        b.net("BOOT0", weight=0.4)
        R(b, "10k", "BOOT0", "GND")
        if boot == "usb":
            add(b, "SW", BUTTON, {"1": "BOOT0", "2": vdd}, value="BOOT")
            _wetting(b, "BOOT", vdd, 10e3)
            b.note("Hold BOOT, tap RESET: ST's ROM bootloader answers over USB (DFU).")
            if "PA10" in names:                       # the bootloader listens on this serial input too, and takes the first interface that moves
                b.connect(u, "PA10", "BOOT_RX")
                b.net("BOOT_RX", weight=0.4)
                R(b, "10k", vdd, "BOOT_RX")
                b.note("PA10 is held high: a floating serial input can make the bootloader choose the wrong interface (ST AN2606).")
        else:
            b.note("Programmed over SWD. No port of the ROM bootloader reaches a connector, so there is no BOOT button.")
    if re.search(r"STM32F[1247]", k["symbol"]) and "PB2" in names:        # BOOT1 shares PB2 on these families
        b.connect(u, "PB2", "BOOT1")
        b.net("BOOT1", weight=0.4)
        R(b, "10k", "BOOT1", "GND")
        b.note("BOOT1 (PB2) is held low. Left floating, the chip may start from SRAM instead of the bootloader when BOOT is pressed.")
    if hse:
        crystal(b, u, *hse_pins, hse, gm=k.get("gm"), critical=k.get("gm_crit_max"))
    swd(b, u, vdd, "NRST")
    m = Mcu(b, u, avoid=[n for n in ("PC13", "PC14", "PC15", "PB2", *(["PA10"] if boot == "usb" else []), *avoid) if n in names])
    m.vdd = vdd
    return m


def rp2040(b, vdd, sheet="MCU", flash="W25Q16JVSSIQ"):
    """RP2040 with flash, 12 MHz crystal, core supply, USB series resistors left to the USB block, BOOTSEL and SWD."""
    k = catalogue.part("RP2040")
    b.group("RP2040", sheet)
    b.rail("+1V1", (1.05, 1.16), 0.1, drop=0.03)
    q = {f"QSPI_{n}": f"QSPI_{n}" for n in ("SCLK", "SD0", "SD1", "SD2", "SD3", "SS")}
    for n in q.values():
        b.net(n, kind="clock" if "SCLK" in n else "signal", edge_ns=2, max_mm=25, weight=1.6)
    pins = {"IOVDD": vdd, "USB_VDD": vdd, "ADC_AVDD": vdd, "VREG_VIN": vdd, "VREG_VOUT": "+1V1", "DVDD": "+1V1", "GND": "GND", "TESTEN": "GND", "RUN": "RUN"}
    pins.update({"~{QSPI_SS}" if n == "QSPI_SS" else n: n for n in q})
    u = add(b, "U", "RP2040", pins, gap=1.0, draws={vdd: k["amps"]})
    u.watts = 0.3
    b.nets["+1V1"].source = (u.ref, "VREG_VOUT")
    for p in u.sym.pins:
        if p.name in ("IOVDD", "USB_VDD", "ADC_AVDD"):
            C(b, "100n", vdd, near=at(u, p.number, 2.8, 9, why="one per supply pin"))
        if p.name == "DVDD":
            C(b, "100n", "+1V1", near=at(u, p.number, 2.8, 9, why="core supply"))
    C(b, "1u", vdd, near=at(u, "VREG_VIN", 2.8, 10, why="regulator input"))
    C(b, "1u", "+1V1", near=at(u, "VREG_VOUT", 2.8, 10, why="regulator output"))
    b.group("QSPI flash and BOOTSEL", sheet)
    f = add(b, "U", flash, {"~{CS}": "QSPI_SS", "DO/IO_{1}": "QSPI_SD1", "~{WP}/IO_{2}": "QSPI_SD2", "GND": "GND", "DI/IO_{0}": "QSPI_SD0",
                            "CLK": "QSPI_SCLK", "~{HOLD}/~{RESET}/IO_{3}": "QSPI_SD3", "VCC": vdd}, draws={vdd: 0.025},
            near=at(u, "QSPI_SCLK", 12, 2, mine="6"))
    C(b, "100n", vdd, near=at(f, "VCC", 2.6, 8))
    R(b, "10k", vdd, "QSPI_SS", near=at(f, "1", 5, 2, mine="2"))
    _wetting(b, "BOOTSEL", vdd, 11e3)
    b.net("BOOTSEL", weight=0.4)
    R(b, "1k", "QSPI_SS", "BOOTSEL", near=at(f, "1", 6, 2))
    add(b, "SW", BUTTON, {"1": "BOOTSEL", "2": "GND"}, value="BOOTSEL")
    b.net("RUN", kind="analog", weight=0.4)
    R(b, "10k", vdd, "RUN")
    _wetting(b, "RESET", vdd, 10e3)
    add(b, "SW", BUTTON, {"1": "RUN", "2": "GND"}, value="RESET")
    crystal(b, u, "XIN", "XOUT", "ABM8-272-T3", series="1k", name="XTAL")
    b.note("Crystal and 1 k in series with XOUT are those of Raspberry Pi's hardware design guide. Another crystal needs its own test over temperature.")
    add(b, "J", "PZ254V-11-03P", {"1": "SWCLK", "2": "GND", "3": "SWDIO"}, labels={"1": "CLK", "2": "GND", "3": "DIO"}, value="SWD")
    b.connect(u, "SWCLK", "SWCLK")
    b.connect(u, "SWDIO", "SWDIO")
    m = Mcu(b, u)
    m.vdd = vdd
    return m


def esp32s3(b, vdd, key="ESP32-S3-WROOM-1-N8R2", edge="N", slide=(), sheet="MCU"):
    """ESP32-S3 module on a board edge with its antenna outside the copper. Programs over its own USB."""
    k = catalogue.part(key)
    b.group("ESP32-S3 module", sheet)
    u = add(b, "U", key, {"3V3": vdd, "GND": "GND", "EN": "EN", "IO0": "BOOT"}, edge=edge, slide=slide, overhang=0.0, draws={vdd: k["amps"]}, gap=0.4)
    u.watts = 0.8
    b.net("EN", kind="analog", weight=0.5)
    b.net("BOOT", weight=0.5)
    C(b, "22u", vdd, near=at(u, "3V3", 4, 8, why="transmit bursts of 0.5 A"))
    C(b, "100n", vdd, near=at(u, "3V3", 3, 10))
    R(b, "10k", vdd, "EN", near=at(u, "EN", 6, 3, mine="2"))
    _wetting(b, "RESET", vdd, 10e3)
    C(b, "1u", "EN", near=at(u, "EN", 5, 4))
    b.calc("Reset delay", calc.rc_delay(10e3, 1e-6, 0.75 * 3.3, 3.3) * 1000, "ms", 1, 100, "-R C ln(1 - V_IH / V_CC)", "Espressif: EN rises after the supply is stable")
    add(b, "SW", BUTTON, {"1": "EN", "2": "GND"}, value="RESET")
    R(b, "10k", vdd, "BOOT")
    _wetting(b, "BOOT", vdd, 10e3)
    add(b, "SW", BUTTON, {"1": "BOOT", "2": "GND"}, value="BOOT")
    b.note("Strapping pins IO3, IO45 and IO46 are left alone. Hold BOOT and tap RESET to force the USB bootloader.")
    m = Mcu(b, u)
    m.vdd = vdd
    return m
