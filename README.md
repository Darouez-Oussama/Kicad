# A board compiler for KiCad and JLCPCB, driven by Claude

You describe the situation. Claude designs the board, from the first question to the last track. The tool does the arithmetic, tries to break the circuit in a simulator, draws what it is told, lets KiCad judge
the result, solves the finished copper for voltage drop and heat, and writes the order folder.

> *"A card for differential drive control: two quadrature encoder inputs on timers in encoder mode, a timer for controlling the L298N,
> with Ethernet and USB on the board."*

![The board made from that sentence](docs/img/diffdrive-eth.png)

That request became [31 lines](examples/diffdrive-eth/board.py) for the circuit and [a drawing](examples/diffdrive-eth/layout.py) in which every part has its place for a reason. Claude wrote both.
[Its KiCad project](examples/diffdrive-eth/kicad), [order folder](examples/diffdrive-eth/fab) and [report](examples/diffdrive-eth/report.html) are in this repository.

It was started by a firmware engineer, so it works like firmware: the source is text, the build is repeatable, the tests come first, and a failed
check stops the release.

## Start

You need KiCad 10 with its libraries, Python 3.12 or newer, and git.

```sh
pip install git+https://github.com/Darouez-Oussama/Kicad.git
boardc doctor
```

In Claude Code:

```
/plugin marketplace add Darouez-Oussama/Kicad
/plugin install pcb@kicad-process
```

Then say what you need, in your own words. Claude asks in one message what will be plugged into each connector, in numbers, with an assumption beside each question. It writes two short
files, and runs `boardc`. Without Claude: `boardc new boards/mine`, edit, `boardc build boards/mine`.

## The examples

<!-- TABLE -->
| Board | | Parts | Layers | Description | Checks passed | Reviews |
|---|---|---|---|---|---|---|
| [diffdrive-eth](examples/diffdrive-eth) | STM32F407, L298N, two encoders, Ethernet, USB-C | 184 | 4 | 31 lines | 289 of 289 | 16 |
| [esp32s3-rs485](examples/esp32s3-rs485) | ESP32-S3, RS-485, Qwiic, USB-C, 9-14.5 V or USB | 61 | 2 | 20 lines | 122 of 122 | 15 |
| [rp2040-can](examples/rp2040-can) | RP2040, CAN, USB-C | 53 | 4 | 15 lines | 103 of 103 | 14 |
| [stm32g4-sensor](examples/stm32g4-sensor) | STM32G431, four 0-10 V inputs, CAN, Qwiic | 78 | 2 | 16 lines | 132 of 132 | 13 |
| [pocket-robot](examples/pocket-robot) | ESP32-S3, one Li-ion cell with USB-C charging, two motors with encoders, motion sensor | 89 | 4 | 44 lines | 183 of 183 | 8 |
| [greenhouse](examples/greenhouse) | ESP32-S3, two soil probes, air sensor, 12 V pump and fan, adapter | 92 | 2 | 28 lines | 148 of 148 | 4 |
<!-- /TABLE -->

No check warns on any of them.

| ![Greenhouse controller](docs/img/greenhouse.png) | ![Pocket robot controller](docs/img/pocket-robot.png) | ![ESP32-S3 gateway](docs/img/esp32s3-rs485.png) |
|---|---|---|
| greenhouse | pocket-robot | esp32s3-rs485 |
| ![RP2040 USB to CAN](docs/img/rp2040-can.png) | ![STM32G4 sensor node](docs/img/stm32g4-sensor.png) | |
| rp2040-can | stm32g4-sensor | |

A build takes one to five minutes on four cores, checks included. **None of these boards has been manufactured yet.** They pass everything described
below, which is a great deal more than "DRC is clean", and still less than a measurement on the bench.

## What is different here

**The circuit is finished before it is drawn.** Reviewers looked at finished boards of this tool 44 times and found 23 serious faults. Every one was in the circuit and none
in the copper. So the circuit now goes on a virtual bench first. A simulator starts every motor and pump that you said you would connect, at the lowest supply, and switches it off again. Then it tries every combination of supplies, turns the battery round, connects each wire to
the wrong thing, shorts the motors and plugs in a live cable. Every pin is compared with limits that were read from its datasheet, with the page. That takes seconds. Then one new agent
checks the whole circuit, also the blocks that have passed on another board. It is told where they passed, what they had to stand there and how such blocks have failed. Later changes to the board bring back
only what has changed and what is connected to it.

**It says what it did not look at.** "81 checks passed" is silent about the question that nobody asked. So `boardc blind` makes mistakes in your circuit, one at a time, and lists those that every check lets
through. The first time, 306 of 445 went unnoticed, on circuits that had passed everything. New rules came out of that list, for every circuit and not only for the blocks of this tool, and 172 are left. Many
of those do no harm. Each build prints the list for your own circuits.

**Any part, not only those in the library.** `boardc find` shows what JLCPCB has in stock. `boardc learn DRV8871DDAR` finds symbol, footprint and order code, and reads the limits out of the datasheet, with
pages, as a draft that has to be compared by hand. [A board with three chips that this tool had never seen](tests/boards/motor-one/board.py) is among the
tests: it passes everything, up to the order folder.

**Not only small boards of one kind.** Parts on both sides, inputs and relays with a ground of their own behind a gap, supplies up to 30 V, 2 oz copper, half
bridges with a gate driver: [isolated inputs and relays](tests/boards/field-io/board.py), [a three-phase motor driver](tests/boards/foc-one/board.py) and [sensors on the bottom](tests/boards/line-follower/board.py) are
among the tests.

**It knows where it stands.** `boardc next` looks at the files of a board and names what is finished, the first thing that is missing, and the next command. It is right after a break, after an edit in KiCad, and for an
agent that has never seen the board.

**You may draw in KiCad.** `boardc adopt` reads back what you moved, drew or deleted there, writes it into `layout.py` as lines, and proves that nothing was lost.

**What no layout can change is settled before the layout.** Heat, the wiring that the request asks for, order codes, JLCPCB's pads, how far a plug sits back from the edge.

**The designer draws, the tool measures.** Claude decides where each part stands, turns chips until their wires leave in the right order, and draws the copper, with a reason for every step. It is a text file, so nothing is lost
when the board is built again. `boardc draw` answers in seconds with the place of each fault, and the fault is cured where it is. On the board above, the worst motor path loses 3 mV. The automatic layout of the same circuit lost 48. `boardc sketch` makes the first drawing, so that nobody starts from an empty page. See
[drawing a board](docs/draw-a-board.md).

**Limits are of two kinds.** What KiCad finds, what a datasheet limits and what you asked for stops the board, always. A rule of thumb may be set aside by the designer, and the order sheet tells you why.

**There is an automatic layout too.** Without a drawing the tool places and routes by itself. You ask for "an encoder" or "two PWM channels of one timer". The placer moves parts, turns them, and tries other
timers, ADC inputs and buffer gates against one cost, until each interface leaves the chip on the side that faces its connector.
It works for any STM32 in KiCad's library, and for RP2040 and ESP32-S3.

An automatic placement is accepted only when its finished copper passes. It is routed, written, and judged by KiCad and by the checks below. If a connection stays open
or one limit is broken, the next placement is tried. The router takes seconds to a few minutes, so it can.

**The copper is judged, not the plan.** The finished `.kicad_pcb` is read back and every supply is solved as a network of its real tracks, vias and pours.
Here is the motor supply of the board above, and its temperature:

| ![Voltage lost along the motor supply](docs/img/drop.png) | ![Board temperature](docs/img/heat.png) |
|---|---|
| <!-- DROP -->Voltage lost along VMOT: 6.6 mV at D401.2 with 2.4 A. Dark is none, yellow is most<!-- /DROP --> | <!-- HEAT -->17 K above ambient at the warmest spot, with the L298N's own heat going into its heatsink<!-- /HEAT --> |

**The request is a test.** [`expect.toml`](examples/diffdrive-eth/expect.toml) is written before the design and says what must reach what: "pin A of the left
encoder connector reaches a timer channel". The check walks KiCad's own netlist through every resistor and buffer on the way. It also says in numbers what you will connect, and who said so.
What was only assumed and leaves no margin keeps the order sheet closed until you confirm it.

**JLCPCB is a witness.** For every order code, their pads are laid over ours and their part name is read. That gives the right rotation for the CPL, and it catches
the wrong part: while making these examples, an order code the AI remembered as a 12 V zener turned out to be a 3.3 V one with the same package.

**Strangers criticise it before you pay.** The agent that checks the circuit has never seen the design conversation. A fault is planted in what it gets. A reviewer who misses
it does not count, so "looks good" cannot pass a board. The designer cannot wave a serious finding away: a neutral agent rules on it, or you accept it. For a board that must not
fail, two more agents attack the finished one. What they found in the examples is in each board's `review/REVIEW.md`, and `ORDER.md` says "do not order yet" until they are through.

**A limit is never moved to make a board pass.** The first version of the example above failed three calculations. The 3.3 V regulator would have run at 143 °C, so it
became a switching one. The encoder filters were too slow, so their capacitors changed.

## Read

- [Describing a board](docs/describe-a-board.md): `board.py`, blocks, commands
- [Drawing a board](docs/draw-a-board.md): `layout.py`, the pen, six layers and two quotes
- [How it works](docs/how-it-works.md): placement, routing, checks, and what it cannot do
- [Keep and drop](docs/keep-and-drop.md): what a month of designing boards with an AI taught, with the evidence
- [The arithmetic](docs/calculations.md) and its sources
- [Lessons](LESSONS.md), each tied to the check that now stops it, and [the wrong boards](tests/test_mistakes.py) that every version of this tool has to stop
- [Prior art](docs/prior-art.md), and when to use it instead

## Already have a board in KiCad?

`pcbgate` checks boards that people draw. It compares them with a contract written from the datasheets, proves that each custom rule can fire, and breaks the design on
purpose to list the mistakes that nothing would notice. In a small test board with SDA and SCL crossed and a 47 Ω pull-up, KiCad's ERC, DRC and parity all pass. `pcbgate`
stops it. See [silent failures](docs/silent-failures.md), [the contract](docs/contract.md) and [the process](docs/process.md).

## What this does not promise

It cannot promise that no board will ever fail. It removes many of the ways, and says which ones are left:

- It does not simulate switching noise, EMC, crosstalk or loop stability. It follows layout rules for them.
- Two, four and six layers, no antennas other than certified modules. No mains: it can keep two circuits apart by a gap that you name, and it does not know which gap the law asks for. Lithium charging only for one protected cell, and the order sheet stays
  closed until a qualified person has released it.
- A block is as good as its datasheet reading. Figures not yet confirmed are marked `seen = "memory"` in [`parts.toml`](boardc/parts.toml).
- A passed check answers one question. Nine wrong versions of a board once passed them all, because nobody had asked whether its pump would run. They are [tests](tests/test_mistakes.py) now, and there will be a tenth.
- The first batch is a test. Order five, assemble two, and follow the bring-up sheet in the order folder: it says what each supply should read, where to
  measure it, and which current limit to start with.

MIT licence. No warranty: you are responsible for what you order and power. KiCad's libraries are CC-BY-SA 4.0 with an exception for designs that use them.
