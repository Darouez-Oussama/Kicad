"""Pin planning. You say what a signal must do ("encoder on any timer"); the placer decides which pins, because the best pin
depends on where the connector ends up. The table of alternate functions comes from the KiCad symbol, which for STM32
is generated from ST's own CubeMX database, so any STM32 in the library works."""
import itertools
import re

from .model import DesignError

ENCODER_TIMERS = (1, 2, 3, 4, 5, 8, 20)          # STM32 timers with an encoder interface
RESERVED = "used only if nothing else is left"


class Mcu:
    def __init__(self, board, part, avoid=()):
        self.b, self.part = board, part
        self.funcs = {}                           # function -> pad numbers
        self.gpio = []
        self.names = {}
        self.taken = {}
        for p in part.sym.pins:
            self.names[p.number] = p.name
            for f in functions(part.symbol, p):
                self.funcs.setdefault(f, []).append(p.number)
                if f == "GPIO":
                    self.gpio.append(p.number)
        self.avoid = {self._pad(a) for a in avoid}
        self.plan = {}                            # net -> function, for the pin report
        board.after_placement.append(self.finish)

    def _pad(self, name):
        for num, n in self.names.items():
            if name in (n, num):
                return num
        raise DesignError(f"{self.part.ref}: no pin {name}")

    def _free(self, pads):
        return [p for p in pads if p not in self.part.pins and p not in self.taken]

    def fix(self, wiring):
        """{pin or function: net} for signals that can live in one place only, such as SWD, crystal and USB."""
        for key, net in wiring.items():
            pads = self.funcs.get(key) or [self._pad(key)]
            pads = self._free(pads)
            if not pads:
                raise DesignError(f"{self.part.ref}: {key} for {net} is already used")
            self.b.connect(self.part, pads[0], net)
            self.plan[str(net)] = key

    def need(self, name, signals, instances=("",), exclusive=True, swap=False):
        """signals: {net: "TIM{n}_CH1"}. Any instance n will do. swap: the signals may trade places (quadrature A and B)."""
        nets, options = [str(n) for n in signals], []
        for n in instances:
            wants = [w.replace("{n}", str(n)) for w in signals.values()]
            orders = list(itertools.permutations(wants)) if swap else [tuple(wants)]
            for order in orders:
                pads = [[p for p in self._free(self.funcs.get(f, [])) if p not in self.avoid] for f in order]
                for combo in itertools.product(*pads):
                    if len(set(combo)) == len(combo):
                        res = {f"{name_of(order[0])}"} if exclusive else set(order)
                        options.append((combo, frozenset(res), order))
        self._add(name, nets, options, f"{list(signals.values())} on instances {list(instances)}")

    def _add(self, name, nets, options, what):
        if not options:
            raise DesignError(f"{self.part.ref}: nothing on this chip can do {name}: {what}")
        self.b.choose(self.part.ref, nets, options, name)

    # --- the everyday cases -----------------------------------------------------
    def encoder(self, name, a, b):
        """Quadrature decoder: CH1 and CH2 of one timer. A and B may be exchanged, that only reverses the count."""
        self.need(name, {a: "TIM{n}_CH1", b: "TIM{n}_CH2"}, ENCODER_TIMERS, swap=True)

    def pwm(self, name, nets, timers=range(1, 21), complementary=False, trip=None):
        """Channels of one timer, so that all outputs share a frequency and update together.

        trip: a net that must reach the break input of the same timer, which switches the outputs off without firmware."""
        if "ESP32" in self.part.symbol and not trip:          # its matrix leads every channel to every pin: independent choices, not a million combinations
            for i, net in enumerate(nets):
                self.need(f"PWM {net}", {net: f"TIM1_CH{i % 4 + 1}"}, exclusive=False)
            return
        nets, options = [str(n) for n in nets] + ([str(trip)] if trip else []), []
        count = len(nets) - bool(trip)
        for t in timers:
            chans = [(c, self._free(self.funcs.get(f"TIM{t}_CH{c}", []))) for c in range(1, 5)]
            chans = [(c, [p for p in pads if p not in self.avoid]) for c, pads in chans if pads]
            stops = [p for p in self._free(self.funcs.get(f"TIM{t}_BKIN", [])) if p not in self.avoid] if trip else [None]
            for pick in itertools.permutations(chans, count):
                for *combo, stop in itertools.product(*[pads for _, pads in pick], stops):
                    combo = (*combo, stop) if trip else tuple(combo)
                    if len(set(combo)) == len(combo):
                        options.append((combo, frozenset({f"TIM{t}"}), (*(f"TIM{t}_CH{c}" for c, _ in pick), *([f"TIM{t}_BKIN"] if trip else []))))
        self._add(name, nets, options, f"{count} PWM channels of one timer" + (" with a break input" if trip else ""))

    def adc(self, nets, unit=1):
        """One conversion input each, all on the same converter."""
        for net in nets:
            options = [((p,), frozenset({f}), (f,)) for f, pads in self.funcs.items()
                       if re.fullmatch(rf"ADC{unit}_IN\d+", f) for p in self._free(pads) if p not in self.avoid]
            self._add(f"ADC {net}", [str(net)], options, f"ADC{unit}")

    def io(self, *nets, quiet=False):
        """Plain inputs and outputs: any free pin. quiet: this output starts something, so not a pin that moves by itself at power-up."""
        from .bench import card
        bad = {self._pad(n) for n in (card(self.b, self.part) or {}).get("restless", [])} if quiet else set()
        for net in nets:
            options = [((p,), frozenset(), ("GPIO",)) for p in self._free(self.gpio) if p not in self.avoid | bad]
            self._add(f"GPIO {net}", [str(net)], options, "GPIO")

    def uart(self, name, tx, rx, instances=range(0, 11)):
        options = []
        for kind in ("USART", "UART", "LPUART"):
            for n in instances:
                for t in self._free(self.funcs.get(f"{kind}{n}_TX", [])):
                    for r in self._free(self.funcs.get(f"{kind}{n}_RX", [])):
                        if not {t, r} & self.avoid:
                            options.append(((t, r), frozenset({f"{kind}{n}"}), (f"{kind}{n}_TX", f"{kind}{n}_RX")))
        self._add(name, [str(tx), str(rx)], options, "UART")

    def i2c(self, name, sda, scl, instances=range(0, 5)):
        self.need(name, {sda: "I2C{n}_SDA", scl: "I2C{n}_SCL"}, instances)

    def finish(self, why="spare"):
        """Whatever is still free after placement is left open on purpose."""
        for p in self.part.sym.pins:
            if p.number not in self.part.pins and p.number not in self.part.nc:
                self.part.nc[p.number] = why


def name_of(func):
    return func.split("_")[0]


def functions(symbol, pin):
    """Every job a pin can do."""
    n = pin.name
    if "RP2" in symbol:
        return _rp2040(n)
    if "ESP32-S3" in symbol:
        return _esp32s3(n)
    if "ESP32-C3" in symbol:
        return _esp32c3(n)
    out = list(pin.alternates)
    if re.fullmatch(r"P[A-K]\d+(-.*|_.*)?", n):
        out.append("GPIO")
    return out


def _rp2040(name):
    m = re.fullmatch(r"GPIO(\d+)(/ADC(\d))?", name)
    if not m:
        return [name]
    g = int(m[1])
    out = ["GPIO", f"GPIO{g}", f"UART{(g + 4) // 8 % 2}_{('TX', 'RX', 'CTS', 'RTS')[g % 4]}",
           f"I2C{g // 2 % 2}_{('SDA', 'SCL')[g % 2]}", f"SPI{g // 8 % 2}_{('MISO', 'CS', 'SCK', 'MOSI')[g % 4]}",
           f"TIM{g // 2 % 8}_CH{g % 2 + 1}"]
    return out + ([f"ADC1_IN{m[3]}"] if m[3] else [])


def _esp32s3(name):
    m = re.fullmatch(r"(?:IO|GPIO)(\d+)(.*)", name) or {"RXD0": (0, "44", ""), "TXD0": (0, "43", "")}.get(name)
    if not m:
        return [name]
    g = int(m[1])
    out = [f"IO{g}"]
    if g in (19, 20):
        out.append({19: "USB_D-", 20: "USB_D+"}[g])
    if g in (0, 3, 45, 46):                       # strapping pins: usable, but never handed out automatically
        return out
    if 35 <= g <= 37:                             # octal PSRAM on R8 modules
        return out
    if g not in (19, 20, 43, 44):
        out += ["GPIO"] + [f"{p}{i}_{s}" for p, i, s in _MATRIX]
    if 1 <= g <= 10:
        out.append(f"ADC1_IN{g - 1}")
    return out


def _esp32c3(name):
    m = re.fullmatch(r"(?:IO|GPIO)(\d+)(.*)", name)
    if not m:
        return [name]
    g = int(m[1])
    out = [f"IO{g}"] + ({18: ["USB_D-"], 19: ["USB_D+"]}.get(g, []))
    if g in (2, 8, 9, 18, 19):
        return out
    out += ["GPIO"] + [f"{p}{i}_{s}" for p, i, s in _MATRIX]
    return out + ([f"ADC1_IN{g}"] if g <= 4 else [])


# Espressif parts route nearly every peripheral to any pin through the GPIO matrix.
_MATRIX = [("UART", 1, "TX"), ("UART", 1, "RX"), ("UART", 2, "TX"), ("UART", 2, "RX"), ("I2C", 0, "SDA"), ("I2C", 0, "SCL"),
           ("SPI", 2, "SCK"), ("SPI", 2, "MOSI"), ("SPI", 2, "MISO"), ("SPI", 2, "CS"), ("CAN", 1, "TX"), ("CAN", 1, "RX"),
           *[("TIM", 1, f"CH{c}") for c in range(1, 5)]]
