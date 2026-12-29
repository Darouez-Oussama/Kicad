# Describing a board

`board.py` is ordinary Python that creates one `Board`. It says what the board does and under which conditions. Widths are results. Positions, pins and tracks
are drawn in `layout.py` ([drawing a board](draw-a-board.md)), or found by the tool if there is none.

```python
from boardc import Board
from boardc.blocks import buck, encoder, entry, l298, stm32, Schmitt

b = Board("diffdrive", size=(92, 74), stackup="JLC04161H-7628", ambient=(0, 40))
vm  = entry(b, "VMOT", v=(9.0, 12.6), amps=2.8, edge="W")    # terminal, fuse, TVS, reverse polarity
v5  = buck(b, vm, "+5V", amps=0.3)
v33 = buck(b, vm, "+3V3", amps=0.45, key="AP63203WU-7")
mcu = stm32(b, "STM32F407VGT6", v33, vcap=("VCAP_1", "VCAP_2"))
l298(b, mcu, vm, v5, amps=1.0, edge="N")
buf = Schmitt(b, v33)
encoder(b, mcu, buf, "LEFT", v5, edge="S")
```

## Board

| Argument | Meaning |
|---|---|
| `size` | millimetres, width and height |
| `stackup` | `JLC04161H-7628`, `JLC04161H-3313` (4 layers), `JLC06161H-7628`, `JLC06161H-3313` (6 layers) or `JLC2-1.6` (2 layers). With 2 oz of outer copper for heavy currents: `JLC2-1.6-2oz`, `JLC4-1.6-2oz`, without controlled impedance |
| `ambient` | lowest and highest air temperature round the board |
| `holes` | `M3`, `M2.5`, `M2` or `None` |
| `rise_limit` | hottest spot allowed above ambient, K |
| `board_rise` | average board temperature above ambient that the junction estimates assume, K. The heat solution checks it |

## Blocks

| Block | Gives you | Decides by itself |
|---|---|---|
| `entry(b, out, v, amps, edge)` | screw terminal, fuse, TVS, reverse-polarity MOSFET, bulk capacitor. Sources up to 30 V | TVS voltage, fuse rating by current and inrush, which transistor, whether the gate needs a zener. Up to 14.5 V also a cut-off for a source that is too high |
| `buck(b, vin, out, amps, key)` | synchronous buck, 5 V or 3.3 V | checks ripple, saturation, capacitor bias, duty, junction |
| `wide(b, vin, out, volts, amps)` | 3.3, 5 or 12 V out of up to 60 V, 0.7 A. 3.3 V from up to 44 V: from more, make 5 V first | the same checks, and the shortest on time |
| `ldo(b, vin, out, amps)` | 3.3 V linear regulator | refuses when headroom or heat do not close |
| `diode_or(b, out, sources, amps)` | two supplies, neither feeding the other | |
| `stm32(b, key, vdd, ...)` | capacitor per supply pin, analogue filter, crystal, reset, boot, SWD | load capacitors, oscillator margin |
| `rp2040(b, vdd)`, `esp32s3(b, vdd)` | the same for those families | |
| `usb_c`, `ethernet`, `can`, `rs485`, `qwiic` | from the chip to the connector | impedances, terminations with a jumper, surge protection, pull-ups, straps |
| `l298`, `encoder`, `Schmitt` | motor bridge, quadrature input, buffer | heatsink, a fuse in each motor lead, ripple current, filter, which gate and which timer |
| `analog_in` | two 0-10 V inputs that survive 30 V | divider corners, filter, clamp |
| `probe` | a sensor with an analog output on a cable | range of the converter, load on the sensor, clamp |
| `load_switch`, `supply_sense` | pumps, fans, valves, lamps, and whether their supply is there | a current limit above the start and below what the source gives, a blocked motor, the current of the coil, and it tells the current |
| `cell`, `charger`, `switch`, `buckboost`, `cell_sense` | one Li-ion cell: a plug that may be wired backwards, charging from USB while the board runs, on/off, 3.3 V from 3.0 to 4.2 V, its voltage | charge current, safety timer, heat, what the motors may take |
| `drv8833` | two small gear motors with encoders | current limit, plugs that the battery does not fit into |
| `imu` | motion sensor on I2C | |
| `led`, `test_points` | | LED resistor |

`usb_c(..., sense=mcu)` adds the divider that lets the chip see whether a cable is plugged in. A board that does not run from USB needs it.

Parts without a block: `b.part(ref, symbol, value, footprint, pins, nc=..., near=..., draws=..., watts=...)`, or `add(b, ref, key, pins)` for something in
`parts.toml`. Every pin must be connected or listed in `nc`. The build stops on a forgotten one.

## Your own circuit

The library is small. Nothing speaks against a circuit of your own: it stands under the same checks as a block. [`tests/boards/motor-one`](../tests/boards/motor-one/board.py) has a converter, a processor and a
motor bridge that no block knows.

| Step | With |
|---|---|
| What is there to choose from? | `boardc find "Brushed DC Motor Drivers"`: JLCPCB's stock, prices and figures. A name, the beginning of one, or the name of a shelf |
| Why this one? | `b.chose("motor bridge", "DRV8871DDAR", {"L298N": "loses 2 V at 1 A"})`. It is printed for the reviewer and on the order sheet |
| Describe it | `boardc learn DRV8871DDAR DIR`: symbol, footprint, order code, a comparison of the pads, and a draft of its card with the page of each figure. A part that KiCad has not drawn is converted from JLCPCB's drawing, if `easyeda2kicad` is installed |
| Compare the draft | with the pages that it names. Then remove `draft = true`: the circuit is not finished with it |
| Resistors and capacitors | any value. `boardc stock DIR` finds the order codes |
| What nobody looks at | `boardc blind DIR` |

These are asked of every circuit, whoever drew it. `b.answer("U3", "decouple", "why it does not apply here")` settles one that does not fit:

| Demand | |
|---|---|
| `decouple` | 47 nF or more at each chip's supply, with `near=` at this chip. At a processor, one for each supply pin |
| `load` | the two capacitors of a crystal give the load that it was cut for, `cl` in `parts.toml` |
| `pull-up` | SDA and SCL have a pull-up between 3 mA and 1 us |
| `names` | the pins on a wire do not contradict each other: SDA on SCL, CANH on CANL, SWDIO on reset |
| `debug` | the wires of the debugger reach the pins that listen to it |
| LEDs | each can light up, can be dark, and is not overdriven |
| supplies | the processor wakes up on each supply alone |
| `source`, `figures` | every card names its pages, and nothing comes from memory |

## More than one side, more than one ground

```python
add(b, "U", "QRE1113GR", pins, side="bottom")                          # a sensor that looks at the floor
b.net("GND_F", kind="ground")                                          # GND_*, GNDA, 0V_* and COM_* are grounds by their name
b.island("Field", ["GND_F"], box=(0, 0, 32, 80), gap=2.0, why="...")   # everything that hangs on GND_F stands in this box
```

An island gets its own ground areas, on every layer, with the gap round it. What hangs on its wires belongs to it by itself. Optocouplers, relays and digital isolators stand across the gap, and
nothing else may: a resistor from one side to the other stops the board. The gap is measured on the finished copper. `gap` is your figure, from the standard that applies. For voltages that can hurt somebody, use `b.hazard()` too.

| Model on a card | For | Fields |
|---|---|---|
| `opto` | optocouplers, reflective sensors | `channels = [[anode, cathode, collector, emitter]]`, `vf`, `ctr` (the lowest), `amps`, `vce`, `vr` |
| `relay` | coil and contacts | coil resistance, pick-up voltage, contact current |
| `sink` | driver arrays such as ULN2003 | `channels`, `com`, `on`, `ohm`, `input` |
| `driver` | gate drivers | `channels = [{ in, out, ref, boot, pair }]`, `supply`, `on`, `interlock` |

With a gate driver the bench finds the half bridges by itself. It runs a motor between two of them in both directions, and asks for three things: that both transistors hang on the same half of the driver, that they are
never on together, and that something ends a short: `b.guard("SHUNT", 0.2, 3e-6)`.

A net with `amps=` and no part that says `draws=` is measured with the whole current at every part that could take it. A wire that gets too warm becomes an area along its way, with more vias.

## Pins that stay open

```python
mcu.encoder("left", "ENC_A", "ENC_B")          # CH1 and CH2 of one timer that has an encoder interface
mcu.pwm("motors", ["PWM_L", "PWM_R"])          # channels of one timer, so they share a frequency
mcu.adc(["CURRENT_L", "CURRENT_R"])
mcu.uart("console", "TX", "RX")
mcu.io("LED", "DIR_L", "DIR_R")                # any free pin
mcu.need("x", {"NET": "TIM{n}_CH3"}, (2, 5))   # anything else
mcu.fix({"PA13": "SWDIO"})                     # it must be this one
```

The placer tries them against the positions of the parts. The table of functions comes from KiCad's symbol, which for STM32 is made from ST's CubeMX data.
`boardc pins <board>` prints the result as a C header. Read it before you write the driver: A and B of an encoder may be exchanged when that saves a crossing. It
turns the count direction round, which is one polarity bit in the timer.

## Your own 3D models

Put `<footprint name>.step` or `.wrl` into a folder `3d/` beside `board.py`. It wins over every other source.

## Telling the layout what matters

| Say | With |
|---|---|
| this capacitor belongs to that pin | `near=at(chip, "VDD", 2.5, 8, why="...")`, or `at(chip, "@NET", ...)` for a pin that is still being chosen |
| this connector is on that edge | `edge="N"`, `slide=(10, 80)` (where its pin 1 or origin may be along that edge, in mm), `overhang=0.4`, `face="S"` (side of the footprint where the cable enters) |
| exactly here | `fixed=(x, y, rotation)` |
| leave room round this chip | `gap=1.0` |
| keep these apart | `b.apart.append(("U1", "U7", 25, 1.0))` |
| this block goes there | `b.floor({"USB-C": (0, 8, 14, 25), ...})`, areas in mm by the first words of a block's title. For reasons that wire length does not show |
| what a net carries | `b.net(name, kind=, v=, amps=, dT=, edge_ns=, z0=, max_mm=, layers=)`, `b.rail(...)`, `b.pair(p, n, 90)` |

`kind` is `signal`, `power`, `ground`, `switch`, `clock` or `analog`. `amps` sets the width. `edge_ns` decides whether length, impedance and return path matter.

## Numbers

```python
b.calc("LED current", 2.1, "mA", lo=0.3, hi=8, formula="(V - Vf) / R", source="datasheet p. 3", why="...")
```

Outside its limits the build stops, unless you pass `level="warn"`. `rule=True` marks good practice: `b.overrule("LED current", "why it does not matter here")` may then set it aside, and the reason is printed on the order
sheet. The same goes for distances, voltage drops, return paths and lengths without a timing. What KiCad finds, what a datasheet limits and what was asked for cannot be set aside. The formula, limit and source appear in the report and must be enough for someone else to check.

## What the bench cannot know

`boardc bench` tries the circuit by itself. Tell it what only you know:

| Say | With |
|---|---|
| this net ends a short, in time | `b.guard("SENSE_L", 0.5, 20e-6)`: above 0.5 V it switches off within 20 us |
| this wire may go from a plug to a chip without protection | `b.stands("I2C_SDA", "a keyed plug on a short cable inside the box")` |
| this output is limited, and gives at least so much | `b.gives("LEFT_M+", 0.286, "0.16 V across 0.56 ohm")` |
| this demand of a datasheet is met, but no check can see how | `b.answer("U7", "reset", "R73 and C75 hold it for 30 ms")` |
| the board cannot do this, and may not have to | `b.limit("no BATT, VBUS", "On USB without a cell a Wi-Fi burst may restart it.")`. It is printed for the reviewer and for the user |
| two worst cases exclude each other | `b.heat("driving on the cell", {"BQ24074RGTR": 0.31})`: a state, and what a part burns in it when that is not its worst case. `ends="..."` for an accident that nobody stays in |
| this can hurt somebody | `b.hazard("Lithium charging can start a fire.")`. The order sheet stays closed until the user quotes who released it |

## expect.toml

End-to-end tests, written from the request and before `board.py`:

```toml
[[path]]
name = "Left encoder A reaches a timer"
from = "LEFT ENC:A"
to = "STM32F407VGT6:TIM?_CH[12]"
```

and what will be connected, in numbers:

```toml
[[outside]]
at = "PUMP"                  # one connector, or a list of equal ones
what = "brushed 12 V pump"
between = ["+", "-"]
amps = 1.0                   # running
start = 3.0                  # at the start, for 0.2 s
seconds = 0.2
coil = true
said = "assumed"             # user, datasheet, standard or assumed
```

A supply says `volts = [11.4, 12.6]` and how many `amps` it delivers. A sensor says `signal = [0, 3.0]`. `least = 9.0` is the lowest voltage at which a load still works, 85 % if it is not given.
The bench runs these loads, and the order sheet repeats them.

What only you know, as a reading. It is the way to close a line of `boardc blind`:

```toml
[[measure]]
name = "12.6 V at the battery"
net = "VBAT_SENSE"                        # in volts. Or through = "D801", in mA
with = { "+12V" = 12.6, "SOIL 1:OUT" = 3.0, "PUMP_ON" = "high" }     # supplies that are not named are at their lowest
between = [1.10, 1.20]
```

A block says the same with `b.measure(name, net, (lowest, highest), {...})`.

The check walks KiCad's own netlist from pin to pin through resistors, fuses, buffers and ESD arrays. `[[same]]`, `[[never]]` and `[[volts]]` are in
[the flagship's file](../examples/diffdrive-eth/expect.toml).

## Commands

| | |
|---|---|
| `boardc next DIR` | where the board stands, what is missing, and the next command |
| `boardc new DIR` | template |
| `boardc calc DIR` | arithmetic and consistency, in seconds |
| `boardc cards DIR` | every figure of the cards against its page in the datasheet, and typical values taken for limits |
| `boardc find WORDS` | what JLCPCB has in stock, with prices and figures |
| `boardc learn PART DIR` | describe a new part: symbol, footprint, order code, and a draft of its card from the datasheet |
| `boardc stock DIR` | order codes for resistor and capacitor values that the library does not have |
| `boardc bench DIR` | everything that can be known before the layout: arithmetic, request, and the circuit plugged in and mistreated in a simulator, in seconds. `--all` lists every demand of the datasheets and how it is met |
| `boardc blind DIR` | makes mistakes in your circuits, one at a time, and lists those that every check lets through. `--all`: in the blocks of the library, too |
| `boardc review DIR --circuit` | before the layout: the whole circuit, packed for one independent reviewer. Later: what has changed, and what is connected to it. `--again` for one more look at all of it |
| `boardc build DIR` | everything, and `fab/` when it passes: Gerbers, BOM, CPL, `ORDER.md`, `BRINGUP.md`. `--seconds 150` searches longer, `--replace` looks for a new placement |
| `boardc build DIR --easyeda-models` | the same, with JLCPCB's detailed 3D models where KiCad has none. Needs `pip install easyeda2kicad`. EasyEDA owns the models, so they go into a folder that git ignores: use them for yourself, do not publish them |
| `boardc sketch DIR` | the automatic placement as a `layout.py` that you can improve |
| `boardc draw DIR` | the drawing in `layout.py`, in seconds: what does not fit, and where, and its weakest spots |
| `boardc quote DIR` | the same drawing on four or six layers, for a second price |
| `boardc review DIR --copper` | one new reviewer for a layout that was drawn by hand |
| `boardc review DIR` | packs for two new reviewers. `--findings FILE` reads what one found, `--answer ID fixed "why"` answers it, `--judge` and `--verdict FILE` settle what the designer calls wrong, `--ask` and `--answers FILE` settle faults of other boards with one short question, `--status` says whether the board may be ordered |
| `boardc check DIR` | judge the KiCad files as they are now, and write `fab/` from them when they pass |
| `boardc adopt DIR` | keep what you changed in KiCad: places, and with a `layout.py` also wires, vias and areas. `--copper` makes a `layout.py` out of a board that has none |
| `boardc parts DIR` | compare order codes with JLCPCB's records |
| `boardc pins DIR` | C header |
| `boardc doctor` | is everything installed? |
