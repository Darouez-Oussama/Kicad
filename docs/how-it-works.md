# How it works

```
board.py ─► calculate ─► bench ─► place + assign pins ─► route ─► KiCad files ─► judge ─► report.html, fab/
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

A small change to a finished board keeps its placement: up to eight new small parts get the best free spots, and everything else stays where it was proven.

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

## The circuit first

Reviewers have looked at finished boards of this tool 44 times. They found 23 serious faults, and every one was in the circuit. None was in the placement or in the copper. So the circuit
now has to be finished before anything is placed, while a change costs a minute:

```
request ─► datasheets read once, facts on cards ─► circuit ─► virtual bench ─► one independent check of all of it ─► layout, once
```

**Cards.** [`cards.toml`](../boardc/cards.toml) holds what the datasheets say, with page numbers: the limits of every pin, what a pin does before firmware runs, and what the part demands around it. A
demand that nothing meets stops the build. A part without a card does too.

**The virtual bench.** [`bench.py`](../boardc/bench.py) turns the circuit into a simulation, with the ngspice that comes with KiCad, and mistreats it:

- every combination of supplies, lowest and highest, in reset, running and switched off
- a supply connected the wrong way round, with and without the others
- the highest supply, or ground, on every wire of every connector, and across every pair
- motor leads that touch ground or each other while they are driven
- a live cable that is plugged in, whose inductance rings with the capacitors
- the battery's plug in a wider socket of the same series, on every pair of its pins
- a slide switch on its way, with all contacts bridged, unless its datasheet promises that it opens first

Every pin, resistor, diode, transistor and capacitor is then compared with its limits. That takes about a second. All 18 kinds of faults that the reviews had found are put back into the
circuits in [`tests/test_bench.py`](../tests/test_bench.py), and the bench sees each one. It was written with those faults in mind, so that proves less than it seems. But on its first day it also
found one that six reviewers had left open: a live USB plug rings to 8.2 V, and the regulator behind it stood 6.5 V.

**What no layout can change.** Before the placement the build also compares the heat with the size of the board, walks the wiring that `expect.toml` asks for with all pins still open, and lays
JLCPCB's pads over the footprints. A placement then gets a heat map before it is routed. On five routed boards that estimate was 0.4 to 2.5 K too high, never too low.

**One look at the whole circuit, then only at changes.** Every new board is checked once as a whole by a new agent, who has to find a planted fault, so that "looks good" does not count. That includes blocks
which passed on other boards. They were left out at first, and it was the wrong idea: a power switch, a battery input and the supply input of three boards had passed, and each had a serious fault that somebody
found later with a question nobody had asked. So the past of a block is information and not an exemption. The reviewer reads where it passed, under which current, voltage and temperature, what it has to stand
here, and which faults such blocks have had. The planted fault can be in an old block as well as in a new one.

After that, a change to the same board brings back the changed block and what is connected to it. Every block has a fingerprint of its parts, values and wiring. A block that has to carry more current, more voltage or
more heat than when it was checked counts as changed, although not a single part is different.

A serious fault that is found in a block goes as a question to every other board with such a block or part, and from there to the next, once.

**What it is worth, seen on one board.** [`pocket-robot`](../examples/pocket-robot) was the first board made this way: a battery, a charger, a buck-boost converter and motors, all new to the tool.

- Five small checks of its circuit. They found one fault that mattered, a cable that fits and destroys an encoder, and several untidy things.
- Then two new reviewers got the finished board. Both found their planted faults, and neither found anything serious. Both saw that two cooling pads had no vias, which is now a check.
- One of them listed as unverified whether the power switch opens before it closes. Its datasheet does not say, so the bench now assumes the worst, and there the battery fuse blew. Nobody had graded that.
- The check of that change missed its planted fault, so it did not count. But it asked what a reversed cell does on a board that is still charged. The answer was 29.6 A through a transistor that stands 27.
  The battery input has other transistors now, and a new reviewer passed them.
- That question then went to the other boards by itself. Three of them, finished and reviewed twice before, had the same gap at their supply input. Two resistors closed it.
- Then the rule changed: a new agent looked at the whole circuit, old blocks included. The planted fault was in a block that had passed twice, and was found. Nothing else was. It took six minutes. On two other
  boards the same rule brought up two figures of a diode that were typical and not guaranteed.

So the circuit was not right the first time, and the two reviewers of the finished board had not seen the last two faults either. What did change: each of these cost minutes and one block, not a new round for the
whole board, and each is a rule now that every later board is held to. The layout took several rounds, because heat, the edge of the board and names in the request test were judged after the routing.
They are judged before it now, and supply areas are computed as they will be poured, so the first or second placement usually passes. The copper has not had a full review since the last changes, only the circuit has. One board is little
evidence, and none of it is a measurement.

## Review by strangers

None of the rules notices a wrong idea that the board follows perfectly. For a finished board that must not fail, [`review.py`](../boardc/review.py) runs a loop with two reviewers:

```
boardc review ─► two packs, a different fault planted in each ─► two new agents ─► findings ─► answers ─► fix, build ─┐
      ▲                                                                                                               │
      └────────────── a real fault was found, or a planted one was missed, or a part was not accounted for ───────────┘
```

- The reviewers are new agents each time. They get the request, pin tables, schematic, copper plots, pictures, and the datasheet of every part by its order code. They
  do not get the design conversation, other reviews or the project folder, because those would tell them what the designer believed.
- Each pack contains one planted fault: a part turned round, a value wrong by ten, a part that fits the pads and does something else, two labels exchanged, or a cut
  through the ground plane under a fast signal. [`plant.py`](../boardc/plant.py) draws it into every document, so comparing them with each other does not find it.
- Every part needs an answer. What nobody could check is printed on the order sheet.
- The designer cannot close a serious finding alone. If they call it wrong, a neutral agent rules on it. Only the user can accept a fault, and their words are printed
  on the order sheet, where they will notice words they never said. The tool cannot check who typed them.
- The loop ends when two reviewers of exactly this design and this copper found nothing that matters. After four failed designs the question is what the findings have in
  common.
- A real fault is passed on to the boards beside this one that share the part or the circuit block. Their next reviewers are asked about it. A board that had already
  finished gets one short question instead of a full review.

What it is worth: the four example boards had passed every automatic check, 353 of them, when the first reviewers came. In 12 reviews they found 15 faults that matter:
analog inputs above the absolute maximum of the chip, an Ethernet PHY released from reset too early, a crystal without start-up margin, a bus that a chip in reset could
block, and a motor bridge without protection against a shorted lead. A single reviewer found only 10 of the 14 faults that were already there, so the loop now asks two.

With the rules as they are now, 32 more reviews found all 32 planted faults and four more real ones, each on a board that an earlier version of the loop had passed:

| Found | Where | What stops it now |
|---|---|---|
| A bus clamp for 12 V where 14.5 V can touch the wire | three boards | the clamp must stand the supply beside it, and the chip what the clamp lets through |
| Fuses too slow to save the motor bridge | flagship | a shunt switches the timer off in 20 us, without firmware |
| Buttons below the smallest current their contacts need | four boards | a contact current for every button |
| A 0.1 W termination that a wire in the wrong clamp turns into 1.75 W | three boards | the highest supply is put on every wire of every terminal |

Three of them sat in a circuit block that several boards share, so one finding corrected them all. Several "untidy" remarks came from two reviewers independently. Those became measurements too:
the charge behind a USB plug, how far a pair runs apart, and whether a surge clamp really lies in the way of the surge.

A review takes an agent four to eight minutes and about 200,000 tokens, 350,000 for the largest board. One question about a finished board takes about 100,000.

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
