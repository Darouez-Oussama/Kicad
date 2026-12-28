---
name: pcb-design
description: Turn a situation ("a card that reads two encoders and drives two motors, with Ethernet") into a finished, checked KiCad board and a JLCPCB order folder with boardc. Use when someone describes a device, asks for a PCB, wants parts sized or calculations done, or wants to change a board that has a board.py.
---

# Design a board from a situation

Think once, lay out once. Of 23 serious faults that reviewers found in finished boards, all were in the circuit and none in the copper. So the circuit is finished, tried and
checked before anything is placed. You do the thinking and write two short files. `boardc` does the arithmetic, simulation, placement, pin assignment, routing and fab files.

- `expect.toml`: what must be connected to what, end to end, taken **from the request**
- `board.py`: the design, built from blocks

If `boardc` is not installed: `pip install git+https://github.com/Darouez-Oussama/Kicad.git`, then `boardc doctor`.

## 1. Settle what changes the board

Ask only what you cannot default, in one message, and say what you will assume otherwise:

- the source: lowest, highest and surge voltage, and what else may power the board
- worst continuous current of each load, and stall or inrush current if it moves or glows
- each connector: what plugs in, and its pin order
- size, fixed positions, height, ambient temperature

Mains voltage, medical, or anything else that can hurt someone: say that a qualified person must design that part, and stop there. Lithium charging: only one cell with its
own protection, only with the `charger` block. Say that a qualified person has to release it, and that the order sheet stays closed until the user quotes that release.

## 2. Write the tests first

`boardc new boards/<name>`, then `expect.toml`: one `[[path]]` for every signal in the request, from connector pin to chip function, naming nothing in between.
Write it before `board.py`. Written afterwards it only repeats the design's mistakes.

## 3. Read, then design

For each new part, read its datasheet once as a whole, not by keyword: pins, limits, and the application pages. Write what you learn on its card (`pcb-block` skill). Then ask
these four questions of every chip and every connector. They cover every serious fault so far.

1. What does the datasheet demand that I have not drawn?
2. What if a user does it wrong: polarity, wrong clamp, a short, a live plug, an empty or missing battery?
3. What happens in reset, in the bootloader, on the other supply, while it is switched off?
4. Will it do its job in the real system: other boards on the bus, the real motor, what the firmware cannot see?

## 4. Describe the board

Read `docs/describe-a-board.md` and the closest example in `examples/`. They are in the repository of this skill, two folders above this file. Use blocks from `boardc/blocks`. If one is missing, use the `pcb-block` skill.
Never choose MCU pins yourself unless the user fixed them: `mcu.encoder(...)`, `mcu.pwm(...)`, `mcu.io(...)` leave the choice to the placer, which needs that freedom to avoid crossings.
`b.floor({"Power entry": (x0, y0, x1, y1), ...})` when position matters for a reason that wire length does not show: heat, noise, an antenna, the hand that plugs a cable.
`b.heat("driving on the cell", {...})` for each state the board stays in, when the worst cases of its parts exclude each other. Write the states down before you say that two never meet.

## 5. `boardc calc`

Seconds. A failing line is information about the design: change the design, never the limit. Tell the user which decisions the numbers forced
("an LDO would sit at 143 °C, so this is a buck").

## 6. `boardc bench`

Seconds. It plugs the circuit in with every combination of supplies, connects every wrong wire, shorts the motors, plugs in a live cable, and compares every pin with its card.
What it finds is cheap now. What the board honestly cannot do goes into `b.limit(situation, reason)`, in words a user understands. Then ask yourself which situation is missing.
What a datasheet does not say counts as the worse case. For a pulse of microseconds write a small transient simulation, as in `experiments/reversed_cell.py`, and try the
corners of the part before you choose the cure: a stronger transistor can make it worse.

## 7. One stranger checks the circuit

`boardc review <board> --circuit` packs the whole circuit, also blocks that passed on other boards. Start one new agent with the printed prompt, and follow the `pcb-review` skill for its
findings. Pass its questions on to the user. Do not place anything before this is through. After a later change the same command packs only that change and its neighbours.

## 8. `boardc build`

One to five minutes, longer when it has to search for another placement, so run it in the background. It stops at the first stage that does not hold.

| It says | Do |
|---|---|
| parts do not fit | a larger board, or a wider `slide` for the connectors |
| connections open after every placement | 5 to 10 mm more board, then `gap=` round the crowded chip, then four layers |
| a part is far from its pin | too many parts want the same spot: move a neighbour's `near`, or raise `gap` |
| no plane under a fast net | `b.net(name, layers=("F.Cu",))`, or move what splits the plane |
| voltage drop, hot track, busy via | the current in `amps=` is right? then a pour, a second connector pin, or a shorter path |
| board too hot | less loss first, more copper second |
| order code not found or does not fit | another code in `parts.toml`, checked with `boardc parts` |

After two attempts at the same finding, stop and tell the user what you believe is wrong.

## 9. Look, then show

Open the pictures in `report.html`. A clean report can sit on a board with a connector facing inwards. Show the user the render, the numbers that surprised you,
what is assumed, and what was not checked. Commit each good state.

Then `pcb-order`. A change afterwards brings back only the check of the block that changed. For a board that must not fail, the full review of the finished board by two agents
is there too: `pcb-review`.

## Never

- raise a limit, delete an `expect` line, or `accept` a finding to get a pass
- write a pinout, order code or rating from memory without marking it `seen = "memory"`
- edit files in `kicad/` of a generated board and build again: the build overwrites them. Move parts in KiCad, then `boardc adopt`; route by hand last, then `boardc check`
- say "done" without having run the build in this session
