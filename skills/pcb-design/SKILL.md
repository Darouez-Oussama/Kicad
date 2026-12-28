---
name: pcb-design
description: Turn a situation ("a card that reads two encoders and drives two motors, with Ethernet") into a finished, checked KiCad board and a JLCPCB order folder with boardc. Use when someone describes a device, asks for a PCB, wants parts sized or calculations done, or wants to change a board that has a board.py.
---

# Design a board from a situation

Think once, lay out once. Every serious fault that reviewers found was in the circuit, none in the copper. So the circuit is finished, tried and checked before anything is placed.
You do the thinking and write two short files: `expect.toml`, what was asked for, and `board.py`, the design, built from blocks. `boardc` does the rest.

If `boardc` is not installed: `pip install git+https://github.com/Darouez-Oussama/Kicad.git`, then `boardc doctor`.

## 1. Settle in numbers what will be connected

Before you design, write down for every connector what plugs in. Ask the user what you do not know in **one** message, with your assumption beside each question, so that "yes to all" is an answer:

- the source: lowest and highest voltage, how much it delivers, and what else may power the board
- each load: which one exactly, or its running and starting current, for how long, and whether it has a coil. Each sensor: supply, range of its output, cable
- the order of the wires in each plug
- what must never happen by itself, also when the program hangs
- size, fixed positions, height, ambient temperature, indoors or not

If no answer comes, go on with your assumptions, and mark them. **Never fit an assumption to a part that you have already chosen.** It has happened here.

Mains voltage, medical, or anything else that can hurt someone: say that a qualified person must design that part, and stop there. Lithium charging: only one cell with its
own protection, only with the `charger` block. Say that a qualified person has to release it, and that the order sheet stays closed until the user quotes that release.

## 2. Write the tests first

`boardc new boards/<name>`, then `expect.toml`: one `[[path]]` for every signal in the request, from connector pin to chip function, naming nothing in between.
Then one `[[outside]]` for each connector, from step 1. `said` is `user`, `datasheet`, `standard` or `assumed`. Only what the user really said is `user`.
Write all of it before `board.py`. Written afterwards it only repeats the design's mistakes.

What is only assumed and leaves no margin keeps the order sheet closed until the user has confirmed it.

## 3. Read, then design

For each new part, read its datasheet once as a whole, not by keyword, and write what you learn on its card (`pcb-block` skill). Then ask four questions of every chip and connector:

1. What does the datasheet demand that I have not drawn?
2. What if a user does it wrong: polarity, wrong clamp, a short, a live plug, an empty or missing battery?
3. What happens in reset, in the bootloader, on the other supply, while it is switched off?
4. Will it do its job in the real system: other boards on the bus, the real motor, what the firmware cannot see?

These hold for every circuit, whoever drew it, and the bench tests them:

- Nothing acts by itself: not in reset, not in the bootloader, not with an empty chip. Say what happens when the program hangs.
- No wire goes from a plug straight into a chip. A resistor and a clamp, or `b.stands(net, why)`.
- Every coil has a way for its current when it is switched off.
- A supply fits into other connectors of the same kind. Choose another kind for it, or stand it.
- Each load gets what it needs at the lowest supply, also when all of them start at once, and a motor may stay blocked.
- No supply leaves the board without a limit: a short outside must not pull the source down.

Then go through "Power", "Chips" and "Outside world" in `docs/review-checklist.md`, and compare each chip with its maker's evaluation board: what they have and you do not needs a reason.

## 4. Describe the board

Read `docs/describe-a-board.md` and the closest example in `examples/`, two folders above this file. Use blocks from `boardc/blocks`. If one is missing: `pcb-block`.
Never choose MCU pins yourself unless the user fixed them: `mcu.encoder(...)`, `mcu.pwm(...)`, `mcu.io(...)` leave the choice to the placer, which avoids crossings with it.
`b.floor({"Power entry": (x0, y0, x1, y1), ...})` when position matters for a reason that wire length does not show: heat, noise, an antenna, the hand that plugs a cable.
`b.heat("driving on the cell", {...})` for each state the board stays in, when the worst cases of its parts exclude each other. Write the states down before you say that two never meet.

## 5. `boardc calc`

Seconds. If a line fails, change the design, never the limit. Tell the user what the numbers forced ("an LDO would sit at 143 °C, so this is a buck").

`boardc cards` compares every figure on your cards with the page of the datasheet, and finds typical values that were taken for limits.

## 6. `boardc bench`

Seconds. It runs every load of the request, then mistreats the board: it plugs it in with every combination of supplies, connects every wrong wire, shorts the motors, plugs in a live cable, and compares every pin with its card.
What it finds is cheap now. What the board honestly cannot do goes into `b.limit(situation, reason)`, in words a user understands. Then ask yourself which situation is missing.
What a datasheet does not say counts as the worse case. For a pulse of microseconds write a transient simulation like `experiments/reversed_cell.py`.

## 7. One stranger checks the circuit

`boardc review <board> --circuit` packs the whole circuit, also blocks that passed on other boards. Start one new agent with the printed prompt, and follow the `pcb-review` skill for its
findings. Its questions go to the user, now and on the order sheet. Do not place anything before this is through. After a later change the same command packs only that change and its neighbours.

## 8. `boardc build`

One to five minutes, longer when it has to search for another placement, so run it in the background. It stops at the first stage that does not hold.

| It says | Do |
|---|---|
| parts do not fit | a larger board, or a wider `slide` for the connectors |
| connections open after every placement | read which nets it names. Always the same part: its footprint forbids tracks, or it stands too close. Different ones: 5 to 10 mm more board, then `gap=` round the crowded chip, then four layers |
| a part is far from its pin | too many parts want the same spot: move a neighbour's `near`, or raise `gap` |
| no plane under a fast net | `b.net(name, layers=("F.Cu",))`, or move what splits the plane |
| voltage drop, hot track, busy via | the current in `amps=` is right? then a pour, a second connector pin, or a shorter path |
| board too hot | less loss first, more copper second |
| order code not found or does not fit | another code in `parts.toml`, checked with `boardc parts` |

After two attempts at one finding, tell the user what you believe is wrong.

## 9. Look, then show

Open the pictures in `report.html`: connectors can face inwards. Show the user the render, what surprised you, what is assumed and what
was not checked. Commit each good state.

Then `pcb-order`. For a board that must not fail, two agents can review the finished board too: `pcb-review`.

## Never

- raise a limit, delete an `expect` line, or `accept` a finding to get a pass
- write a pinout, order code or rating from memory without `seen = "memory"`
- edit files in `kicad/` of a generated board and build again: the build overwrites them. Move parts in KiCad, then `boardc adopt`; route by hand last, then `boardc check`
- say "done" without a build in this session
