# How it works

```
board.py ─► calculate ─► place + assign pins ─► route ─► KiCad files ─► judge ─► report.html, fab/
                              ▲                                          │
                              └── a net is open or a limit is broken: ───┘
                                  try the next placement
```

Each stage must hold before the next one starts. KiCad is the referee: its own netlist, ERC and DRC read the files that were written.

## Calculate

Blocks turn voltages and currents into parts and record each number with its limit, formula and source. The build stops when one is outside its limit.
Impedances are not taken from closed formulas: [`field.py`](../boardc/field.py) solves the cross-section (prepreg, etched copper, solder mask) and extrapolates
from two grids. The tests compare it with the exact solution of a stripline and with Hammerstad and Jensen for a microstrip, both within 3 %.

Track widths come from [`rules.py`](../boardc/rules.py): the wider of heating (IPC-2221) and voltage drop, impedance only when the track is longer than its edge
allows. The report prints the reason beside each class.

## Place, and choose pins at the same time

Whether a pin is the right one depends on where its connector ends up, and the other way round. So [`place.py`](../boardc/place.py) solves both together, by simulated
annealing over one cost in millimetres of track:

| Term | Why |
|---|---|
| length of a minimum spanning tree, weighted by what the net carries | |
| crossings | each one costs a via or a detour |
| facing | a signal that leaves a chip on the far side must wrap round it |
| escape | the space in front of a working pin belongs to that pin |
| near | this capacitor to that pin |
| lane | a straight, empty corridor between the two ends of a differential pair |
| trunk | supply current by the ampere, from source to consumer |
| overlap, apart | courtyards, legends, noise, heat |

A move can shift, turn or swap parts, carry a chip along with everything that belongs to it, or give a peripheral different pins: another timer, another ADC input,
another gate of the same buffer. Two functions can never share a pin or a timer.

## Route

[`route.py`](../boardc/route.py) uses negotiated congestion (PathFinder, McMurchie and Ebeling 1995): every net takes its best path, overlaps grow dearer
each round, and nets give way until none are left. What it adds for boards:

- widths per net, necking down only beside pads
- ground and supply pads drop straight into their plane, with as many vias as the current needs
- a differential pair travels as one wide track and is split afterwards
- a last mile that pushes aside only the neighbours of an open net, and keeps the result only if fewer nets are open

If a connection stays open, or the finished copper breaks a limit (DRC, distance to a pin, voltage drop, return path, length, heat), the fault is usually the
placement. So the next best one is tried, and new ones are searched when those run out. The placement that gets saved has passed on real copper.
A placement you adopted from KiCad is yours: its faults are reported and nothing is moved.

## Judge

| | |
|---|---|
| KiCad | ERC, DRC with refilled zones and schematic parity. Every custom rule is made impossible once, to prove that it can fire |
| Request | `expect.toml`, walked through KiCad's netlist |
| Copper | the `.kicad_pcb` read back, every supply solved as a resistor network of tracks, vias and pours |
| Signals | unbroken plane under each fast track, ground via beside each layer change, length, skew |
| Heat | the board as a cooling fin in still air |
| Parts | JLCPCB's own pads laid over ours: package, pin 1, rotation |

A check that cannot run counts as a failure.

## Review, in rounds, by strangers

Everything above checks a board against rules. None of it notices a wrong idea that the board follows perfectly. So [`review.py`](../boardc/review.py) runs a loop:

```
boardc review ─► pack, with one planted fault ─► a new agent ─► findings.json ─► answers ─► fix, build ─┐
      ▲                                                                                                 │
      └────────────────────────── a real problem was found, or the planted fault was missed ────────────┘
```

- The reviewer is a new agent each time. It gets the request, pin tables, schematic, copper plots and pictures. It does not get the design conversation, the earlier
  rounds or the project folder, because those would tell it what the designer believed.
- The pack contains one planted fault that would kill the board: two pins exchanged, a diode turned round, an enable pin on the wrong level, a resistor ten times too
  large. It is made on a copy, before the schematic is drawn. A round that misses it proves nothing.
- Each finding needs evidence and gets an answer: `fixed`, `wrong` with the evidence, or `accepted` by the user. Reviewers invent faults too.
- The loop ends at the first round that finds the planted fault and nothing that matters, which can be the first. A board that keeps failing goes through at least four
  rounds before anyone gives up on it, and then the question is what the findings have in common.
- A change to the circuit, a part or the placement voids the result. A reroute does not: the copper is judged again in every build.

What it is worth: the four example boards had passed every automatic check, 339 of them, when the first reviewers came. They found analog inputs above the absolute maximum
of the chip, an Ethernet PHY released from reset too early, a crystal without start-up margin, a bus that a chip in reset could block, and a motor bridge without protection
against a shorted lead. Each one is now fixed in the block that every board uses, and has a test. A round takes an agent four to eight minutes and 170,000 to 320,000 tokens.

It is still a reading by a language model. It finds more than the designer finds in their own work, and it does not replace the first five boards on a bench.

## The pictures

Parts are drawn from KiCad's own 3D library. Where it is not installed, the few files a board needs are fetched from KiCad's server. For some footprints KiCad names a
model that does not exist. Those get a simple body from [`shapes.py`](../boardc/shapes.py). A part without any body is a warning, because nobody sees it sit the
wrong way round.

## Limits

- Signals use the two outer layers. Two and four layer boards only.
- Parts on the top side only. That is also the cheap way to assemble.
- The current solver is DC. It says nothing about ringing, loop inductance, EMC or crosstalk. Layout rules stand in for those.
- Heat is a flat board in still air with an assumed 11 W/m²K. Expect 20 % either way, more in an enclosure.
- No creepage rules: not for mains.
