"""The arithmetic of a board. Millimetres, amps, volts, ohms, watts, kelvin unless a name says otherwise.

Every function is small enough to check by hand, and tests/test_calc.py does."""
import itertools
import math

RHO = 1.724e-5            # ohm mm, copper at 20 C
ALPHA = 0.00393
OZ = 0.035                # mm
PLATING = 0.018           # mm, the thinnest JLCPCB promises in a hole (they quote 18 um average)
C_MM = 299.792458         # mm/ns


# --- copper ---------------------------------------------------------------------

def track_amps(w, dT=10.0, t=OZ, inner=False):
    """IPC-2221 chart as a formula. Conservative on boards with planes."""
    mil2 = w * t / 0.0254 ** 2
    return (0.024 if inner else 0.048) * dT ** 0.44 * mil2 ** 0.725


def track_width(amps, dT=10.0, t=OZ, inner=False):
    mil2 = (amps / ((0.024 if inner else 0.048) * dT ** 0.44)) ** (1 / 0.725)
    return mil2 * 0.0254 ** 2 / t


def track_ohm(length, w, t=OZ, temp=40.0):
    return RHO * (1 + ALPHA * (temp - 20)) * length / (w * t)


def fuse_amps(w, seconds=1.0, t=OZ, start=40.0):
    """Onderdonk: the current that melts a track in this time."""
    circular_mils = w * t / 0.0254 ** 2 * 4 / math.pi
    return circular_mils * math.sqrt(math.log10(1 + (1083 - start) / (234 + start)) / (33 * seconds))


def via_area(drill, plating=PLATING):
    return math.pi * (drill + plating) * plating


def via_ohm(drill, length=1.6, temp=40.0):
    return RHO * (1 + ALPHA * (temp - 20)) * length / via_area(drill)


def via_amps(drill, dT=10.0):
    """Barrel as an external track of the same area, halved, as IPC-2221 suggests for safety."""
    return 0.5 * 0.048 * dT ** 0.44 * (via_area(drill) / 0.0254 ** 2) ** 0.725


def vias_for(amps, drill, dT=10.0):
    return max(1, math.ceil(amps / via_amps(drill, dT) - 1e-9))


def via_kpw(drill, length=1.6, n=1):
    """Thermal resistance of n unfilled vias, K/W."""
    return length / (0.390 * via_area(drill)) / n


SPACING = ((15, .05, .1, .05), (30, .05, .1, .05), (50, .1, .6, .13), (100, .1, .6, .13), (150, .2, .6, .4),
           (170, .2, 1.25, .4), (250, .2, 1.25, .4), (300, .2, 1.25, .4), (500, .25, 2.5, .8))


def clearance(volts, where="coated"):
    """IPC-2221 table 6-1 in mm: inner (B1), bare outer (B2), coated outer (B4). Functional spacing, not safety insulation."""
    i = {"inner": 1, "bare": 2, "coated": 3}[where]
    for row in SPACING:
        if volts <= row[0]:
            return row[i]
    return SPACING[-1][i] + (volts - 500) * {1: .0025, 2: .005, 3: .00305}[i]


# --- speed ------------------------------------------------------------------------

def delay_ns(length, er_eff=3.2):
    return length * math.sqrt(er_eff) / C_MM


def critical_mm(edge_ns, er_eff=3.2):
    """Longer than this, a track is a transmission line: the echo returns after the edge has passed (t_rise = 6 x one-way delay)."""
    return edge_ns / 6 * C_MM / math.sqrt(er_eff)


def knee_hz(edge_ns):
    return 0.35 / (edge_ns * 1e-9)


# --- parts --------------------------------------------------------------------------

E24 = (1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0, 3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1)
E96 = tuple(round(10 ** (i / 96), 2) for i in range(96))
E12 = E24[::2]
ONE_PERCENT = tuple(sorted(set(E24) | set(E96)))     # 1 % chip resistors are stocked in both series


def nearest(x, series=E24):
    d = 10 ** math.floor(math.log10(x))
    return min((m * k for m in series for k in (d, d * 10)), key=lambda v: abs(math.log(v / x)))


def divider(vin, vout, total, series=ONE_PERCENT):
    """Best (top, bottom) in the series for a ratio, close to a wanted total resistance."""
    best = None
    d = 10 ** math.floor(math.log10(total * vout / vin))
    for bot in (m * k for m in series for k in (d / 10, d, d * 10)):
        if not 0.4 < bot * vin / vout / total < 2.5:
            continue
        top = nearest(bot * (vin / vout - 1), series)
        err = abs(vin * bot / (top + bot) / vout - 1)
        score = err + 0.0005 * abs(math.log((top + bot) / total))
        if best is None or score < best[0]:
            best = (score, top, bot)
    return best[1], best[2]


def corners(fn, *ranges):
    """Lowest and highest result over every combination of (lo, hi) inputs."""
    r = [fn(*c) for c in itertools.product(*[x if isinstance(x, (tuple, list)) else (x,) for x in ranges])]
    return min(r), max(r)


def x7r_left(volts, rated, case="0603"):
    """Rough share of an X5R/X7R capacitor's value left under DC bias. Real curves vary: use the maker's for tight cases."""
    k = {"0402": 1.5, "0603": 1.15, "0805": 0.85, "1206": 0.6, "1210": 0.45}.get(case, 1.0)
    return max(0.15, 1 / (1 + k * (volts / rated) ** 1.6 * 1.6))


# --- power ------------------------------------------------------------------------------

def buck(vin, vout, amps, freq, L, cout, esr=0.003):
    """Worst case of a synchronous buck over the input range."""
    vmin, vmax = vin
    d = vout / vmax
    ripple = vout * (1 - d) / (L * freq)
    return dict(duty_max=vout / vmin, ripple=ripple, peak=amps + ripple / 2,
                vripple=ripple * (esr + 1 / (8 * freq * cout)),
                cin_rms=amps * max(math.sqrt(x * (1 - x)) for x in (vout / vmin, d, min(max(0.5, d), vout / vmin))))


def ldo_watts(vin, vout, amps, iq=0.0):
    return (vin - vout) * amps + vin * iq


def junction(ambient, watts, theta):
    return ambient + watts * theta


def copper_theta(area_cm2, h=11.0):
    """Board to still air for one side of copper this large (both faces radiate), K/W. A ceiling for how good copper can get."""
    return 1 / (h * area_cm2 * 1e-4 * 2)


def led_ohm(rail, vf, amps):
    return (rail - vf) / amps


# --- signals -------------------------------------------------------------------------------

def i2c_pullup(rail, cap_pf, khz):
    """(lowest, highest) pull-up. NXP UM10204: 3 mA sink at 0.4 V, rise time 1000/300/120 ns."""
    rise = 1000e-9 if khz <= 100 else 300e-9 if khz <= 400 else 120e-9
    sink = 0.003 if khz <= 400 else 0.020
    return (rail - 0.4) / sink, rise / (0.8473 * cap_pf * 1e-12)


def crystal_caps(cl_pf, stray_pf=4.0):
    return 2 * (cl_pf - stray_pf)


def crystal_gm(freq, esr, c0_pf, cl_pf):
    """Transconductance the oscillator needs just to start, in mA/V. Ask for five times this (ST AN2867)."""
    return 4 * esr * (2 * math.pi * freq) ** 2 * ((c0_pf + cl_pf) * 1e-12) ** 2 * 1000


def rc_corner(r, c):
    return 1 / (2 * math.pi * r * c)


def rc_delay(r, c, vih, vcc):
    """Time to reach vih on an RC rise."""
    return -r * c * math.log(1 - vih / vcc)
