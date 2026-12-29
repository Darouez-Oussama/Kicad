# How it works

```
board.py ─► calculate ─► bench ─► place + assign pins ─► route ─► KiCad files ─► judge ─► report.html, fab/
                                      ▲                                          │
                                      └── a net is open or a limit is broken: ───┘
                                          try the next placement
```

`layout.py` replaces the middle of this picture. When it is there, nothing is searched: the designer has drawn the board, and the same judge names what does not fit. See [drawing a board](draw-a-board.md).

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

Reviewers have looked at finished boards of this tool 44 times. They found 23 serious faults, and every one was in the circuit. None was in the placement or in the copper, although
13 remarks about the copper called it untidy. So the circuit now has to be finished before anything is placed, while a change costs a minute:

```
request ─► datasheets read once, facts on cards ─► circuit ─► virtual bench ─► one independent check of all of it ─► layout, once
```

**Cards.** [`cards.toml`](../boardc/cards.toml) holds what the datasheets say, with page numbers: the limits of every pin, what a pin does before firmware runs, and what the part demands around it. A
demand that nothing meets stops the build. A part without a card does too.

`boardc cards` compares every figure with the page that the card names, and notices when it stands in the column of typical values. On its first day it found a limit that no datasheet gives: 5.5 V for a pin
that stands 3.63. It cannot tell whether somebody read the right row.

**What will be connected.** [`expect.toml`](../examples/greenhouse/expect.toml) has one entry for each connector: which pump, with which current while it runs and at the start, whether it has a coil, and who
said so. A connector without an entry stops the build. An assumption that leaves less than a fifth of its limit keeps the order sheet closed until the user has confirmed it, because the board stands or falls
with it.

**The virtual bench.** [`bench.py`](../boardc/bench.py) turns the circuit into a simulation, with the ngspice that comes with KiCad. First it uses the board as intended: each load starts, gets what it needs at
the lowest supply, stands still in reset, and is switched off with the current of its coil still flowing. Then it mistreats it:

- every combination of supplies, lowest and highest, in reset, running and switched off
- a supply connected the wrong way round, with and without the others
- the highest supply, or ground, on every wire of every connector, and across every pair
- motor leads that touch ground or each other while they are driven
- a live cable that is plugged in, whose inductance rings with the capacitors
- the battery's plug in a wider socket of the same series, on every pair of its pins, and the wires of a supply in every other screw terminal. A supply with any other kind of plug is not tried elsewhere
- a slide switch on its way, with all contacts bridged, unless its datasheet promises that it opens first

Every pin, resistor, diode, transistor and capacitor is then compared with its limits. That takes about a second. All 18 kinds of faults that the reviews had found are put back into the
circuits in [`tests/test_bench.py`](../tests/test_bench.py), and the bench sees each one. It was written with those faults in mind, so that proves less than it seems. But on its first day it also
found one that six reviewers had left open: a live USB plug rings to 8.2 V, and the regulator behind it stood 6.5 V.

**What it had not asked.** An agent that was told to look for weaknesses in this method built a new board with it, a greenhouse controller, and then nine wrong versions of it. All nine passed: a pump without a
flyback diode, a pump that runs in reset, a transistor that never switches on, a fuse that melts at the start. The bench had only asked how a board fails, never whether it does its job, and its rules were tied to
the blocks of this library, so a circuit from outside had none. Now they look at the nets. The wrong boards are kept in [`tests/test_mistakes.py`](../tests/test_mistakes.py), with others since, and each has to be
stopped. A mistake that somebody finds later is added there first.

Five of those mistakes were then hidden in one board, with one planted fault more, and given to a new reviewer who saw the tool's old verdict that all was well. That reviewer found all six in four minutes. So the
check by a stranger does see what is missing. The numbers of a green build do not: "163 of 163" says that 163 questions were answered well, and nothing about the question that nobody asked.

**What nobody looks at.** So the tool asks that question itself. [`blind.py`](../boardc/blind.py) makes mistakes in the finished circuit, one at a time: a part that was forgotten, a diode turned round, a value ten
times too large or too small, two wires exchanged. What every check lets through is a list for the designer, printed at the end of each build and put in front of the reviewer. On its first day it made 445 mistakes
on four finished circuits, and 306 of them went through: every LED could be turned round, and so could the electrolytic capacitor at the supply. The rules in [`habits.py`](../boardc/habits.py) came out of that
list. Of the same 445, the tool now notices 273. Many of the others do no harm, for example a pull-down of 100 k instead of 10 k. Which ones do is for the designer to say.

Those rules look at wires and pins and never at blocks. Before, a circuit that the designer had invented was hardly checked, and that made the library the safe choice instead of the best one.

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

**And on the next one.** [`greenhouse`](../examples/greenhouse) was made after the bench had learned to ask whether a board does its job. All of this happened before anything was placed:

- The bench stopped the first draft in a second: the wires of the supply would have fitted into the pump terminal. The board got a round plug for its adapter.
- Two checks of the whole circuit and two of what had changed. All four found their planted fault. The first three also found something that mattered, each time something else:
  - two pump wires that touch destroy the transistor, which then stays on, and the pump runs for ever
  - adapters for 19 and 24 V have the same plug. The surge clamp burns, and no fuse melts
  - in the circuit that cures this, a hand calculation had left out a path
  - the plus wire of the pump on ground pulls the adapter down, and with it the gates of the input transistors
- The fourth found nothing that mattered. Pump and fan now have switches that limit their current and tell it, and a second transistor keeps a wrong supply out. Then came the layout, and the third placement
  passed every check.
- The question about the wrong supply went to the other boards by itself. All three with such an input had the gap, after a dozen reviews each. While that was being cured, a reviewer of
  the largest board saw that its two motors never start alone: together they could have tripped the protection.

So a board is still not right at the first thought. It is right before the layout, and what it taught is a rule for every board after it. The wrong versions of this one are kept as tests, more than twenty of them.

When a fault has become a rule of the bench (`--answer 3.1 fixed "..." --rule "a short to ground"`), the bench answers for the other boards, and no agent has to be asked.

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
  through the ground plane under a fast signal. In the check of a circuit it can also be a part that is not there at all. [`plant.py`](../boardc/plant.py) draws it into every document, so comparing them with each other does not find it.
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

- `boardc learn` reads tables, and understands nothing. Scans, summaries and unusual tables give an empty draft.
- `boardc blind` tries one mistake at a time, and only those that it knows. It says nothing about a wrong idea.
- The placer and the router use the two outer layers. A third one for signals, on six layers, is for tracks that are drawn.
- Two, four and six layers.
- Parts on both sides need JLCPCB's Standard PCBA, which costs more. The order sheet says so. The automatic placer never chooses the bottom: `side="bottom"` is your decision.
- `boardc adopt` prints the new shape of an area that was changed in KiCad, and does not write it into `layout.py` by itself.
- The current solver is DC. It says nothing about ringing, loop inductance, EMC or crosstalk. Layout rules stand in for those.
- Heat is a flat board in still air with an assumed 11 W/m²K. Expect 20 % either way, more in an enclosure.
- The gap round an island is the one that you name. The tool measures it and does not know the standards: not for mains.
- Gate drivers and transistors are modelled as switches. Ringing, dead time and switching loss are not simulated.
