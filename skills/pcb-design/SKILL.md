---
name: pcb-design
description: Turn a situation ("a card that reads two encoders and drives two motors, with Ethernet") into a finished, checked KiCad board and a JLCPCB order folder with boardc. Use when someone describes a device, asks for a PCB, wants parts sized or calculations done, or wants to change a board that has a board.py.
---

# Design a board from a situation

You are the designer, from the first question to the last track. `boardc` is your calculator, your simulator, your pen and your judge: it measures, and it never decides.

**`boardc next <board>` says where the board stands, what is missing and which command comes next.** Begin with it, after every break too. It follows this order: think, circuit, blind spots, one stranger, draw, judge, one
stranger, order. A fault costs a minute in the circuit and a new board after the order.

Not installed? `pip install git+https://github.com/Darouez-Oussama/Kicad.git`, then `boardc doctor`.

## 1. Think the whole board through, then answer once

In one message, before any file:

- **Questions**, each with your assumption, so that "yes to all" is an answer: what plugs into every connector, in numbers (voltage range, running and starting current, coil or not, wire order), what
  else may power the board, what must never happen by itself, size, height, temperature.
- **Your plan**: where things stand and why, the supplies with their currents, what is dangerous, the number of layers, the hardest part.

If no answer comes, go on with your assumptions and mark them. **Never fit an assumption to a part that you have already chosen.** It has happened here.

Mains voltage, medical, or anything else that can hurt someone: a qualified person must design that part, so stop there. Lithium charging: only one cell with its own protection, only with the
`charger` block, and the order sheet stays closed until the user quotes who released it.

## 2. Tests first

`boardc new boards/<name>`, then `expect.toml`: one `[[path]]` for every signal in the request, from connector pin to chip function, naming nothing in between, and one `[[outside]]` for each connector.
`said` is `user` only for what the user really said. Written after `board.py`, it only repeats the design's mistakes.

## 3. Circuit

**Choose the parts before you look into the library.** It is small, so what is in it is seldom the best. `boardc find "Brushed DC Motor Drivers"` shows what JLCPCB has in stock, with figures.
Write down what you compared: `b.chose("motor bridge", "DRV8871DDAR", {"L298N": "loses 2 V at 1 A"})`. A part that nobody has described takes a minute: `boardc learn DRV8871DDAR <board>`
drafts its card (`pcb-block` skill). Ask four questions of every chip and connector:

1. What does the datasheet demand that I have not drawn?
2. What if a user does it wrong: polarity, wrong clamp, a short, a live plug, an empty battery?
3. What happens in reset, in the bootloader, on the other supply, while it is switched off?
4. Will it do its job in the real system: other boards on the bus, the real motor, what the firmware cannot see?

Then write `board.py` (`docs/describe-a-board.md`, and the closest example). A block in `boardc/blocks` is a colleague's circuit: use it when it fits. Your own circuit gets the same checks. In `tests/boards`:
`motor-one` (chips that no block knows), `field-io` (isolated grounds, relays), `foc-one` (half bridges), `line-follower` (both sides).

- `boardc stock`: order codes for resistor and capacitor values.
- `boardc bench`: the arithmetic, the request, and every load, supply and wrong wire in ngspice. If a line fails, change the design, never the limit. What the board honestly cannot do goes into `b.limit(situation, reason)`.
- `boardc cards`: every figure on your cards against the page of the datasheet.
- `boardc blind`: **a pass is no reason to stop thinking.** This makes mistakes in your circuit and lists those that nothing noticed. Compare each with the datasheet, or write a `[[measure]]` into `expect.toml`.
- `boardc review <board> --circuit`: one new agent, before anything is placed. Follow the `pcb-review` skill.

## 4. Draw

Write `layout.py` beside `board.py`: one function `draw(p)`. The tools are listed in `docs/draw-a-board.md`, and `examples/diffdrive-eth/layout.py` is a whole board of 184 parts. Do not start from an empty page:
`boardc sketch <board>` writes the automatic placement down as `layout.py`, whole and without a reason. Take over one group after the other, the most delicate first, and replace each "found by the placer".

1. **Pin geometry first.** List every part with its pads. Decide on paper which side of each chip faces what, turn it until the wires leave in the right order, and choose the pins of the processor so that no bundle has to cross itself.
2. **Place in the order of the current**: connectors, big currents, converters, processor, then everything that belongs to a pin. One `p.step(title, why)` for each group. If you cannot say why a part stands there, it does not stand right.
3. **`boardc draw`** after every group. It takes seconds, names each fault with its place, and ends with the weakest spots: cure those next. Look at the picture too.
4. **Copper, the most delicate first**: big currents as `area`, switch nodes, pairs, clocks, fast buses, then the rest. Avoid a crossing by turning a part or changing a pin.
5. **Dull work** goes to helpers: `taps`, `cool`, `stitch`, and `route` for slow wires. The router goes round what you drew and never moves it.

**A fault is fixed where it is.** Nothing is searched again. If the same spot fails three times, the plan is wrong there: turn or move the part.

Without a `layout.py` the tool places and routes by itself: fine for a small board. `boardc build` says when a board deserves more.

## 5. The judge

`boardc build`: KiCad, the request, the copper as a resistor network, return paths, heat, JLCPCB's own pads.

| It is | You may |
|---|---|
| a finding of KiCad, a limit of a datasheet, a part of the request | only cure it |
| a rule of thumb (a distance, a drop, a ripple, a length without a timing) | cure it, or `b.overrule("name of the check", "why it does not matter here")`. The user and the reviewer read your reason |

Then look at the pictures as an engineer. What would you be ashamed of? How does the maker's own layout differ, and why?

## 6. A stranger looks at your copper

`boardc review <board> --copper`: one new agent. You drew it, so you cannot see it.

## 7. Four or six layers

Four unless something speaks for six: small pads that need vias in them, a chip that cannot be left on two layers, fast wires that must dive for long. JLCPCB fills vias for free from six layers up, and charges for it below. That
alone made a four-layer board dearer once. `boardc quote <board>` makes the same drawing on the other number, complete and judged. The user reads both prices.

Then `pcb-order`. Show the user the render, what surprised you, what is assumed and what was not checked. Commit each good state.

## Never

- change a limit, or delete an `expect` line, to get a pass
- write a pinout, order code or rating from memory: `seen = "memory"` and a card without a page stop the board
- edit files in `kicad/` and build again without `boardc adopt`, which writes the change into `layout.py`. The build would undo it
- say "done" without a build in this session
