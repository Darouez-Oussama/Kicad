---
name: pcb-design
description: Turn a situation ("a card that reads two encoders and drives two motors, with Ethernet") into a finished, checked KiCad board and a JLCPCB order folder with boardc. Use when someone describes a device, asks for a PCB, wants parts sized or calculations done, or wants to change a board that has a board.py.
---

# Design a board from a situation

You write two short files. `boardc` does the arithmetic, placement, pin assignment, routing, checks and fab files.

- `expect.toml`: what must be connected to what, end to end, taken **from the request**
- `board.py`: the design, built from blocks

If `boardc` is not installed: `pip install git+https://github.com/Darouez-Oussama/Kicad.git`, then `boardc doctor`.

## 1. Settle what changes the board

Ask only what you cannot default, in one message, and say what you will assume otherwise:

- the source: lowest, highest and surge voltage, and what else may power the board
- worst continuous current of each load, and stall or inrush current if it moves or glows
- each connector: what plugs in, and its pin order
- size, fixed positions, height, ambient temperature

Mains voltage, lithium charging, medical, or anything that can hurt someone: say that a qualified person must design that part, and stop there.

## 2. Write the tests first

`boardc new boards/<name>`, then `expect.toml`: one `[[path]]` for every signal in the request, from connector pin to chip function, naming nothing in between.
Write it before `board.py`. Written afterwards it only repeats the design's mistakes.

## 3. Describe the board

Read `docs/describe-a-board.md` and the closest example in `examples/`. They are in the repository of this skill, two folders above this file. Use blocks from `boardc/blocks`. If one is missing, use the `pcb-block` skill.
Never choose MCU pins yourself unless the user fixed them: `mcu.encoder(...)`, `mcu.pwm(...)`, `mcu.io(...)` leave the choice to the placer, which needs that freedom to avoid crossings.

## 4. `boardc calc`

Seconds. A failing line is information about the design: change the design, never the limit. Tell the user which decisions the numbers forced
("an LDO would sit at 143 °C, so this is a buck").

## 5. `boardc build`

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

## 6. Look, then show

Open the pictures in `report.html`. A clean report can sit on a board with a connector facing inwards. Show the user the render, the numbers that surprised you,
what is assumed, and what was not checked. Commit each good state.

## 7. Let a stranger attack it

A passing build is the start of the review, not the end of the work. Run the `pcb-review` skill now: new agents criticise the board in rounds until one of them finds
nothing that matters. Then `pcb-order`.

## Never

- raise a limit, delete an `expect` line, or `accept` a finding to get a pass
- write a pinout, order code or rating from memory without marking it `seen = "memory"`
- edit files in `kicad/` of a generated board and build again: the build overwrites them. Move parts in KiCad, then `boardc adopt`; route by hand last, then `boardc check`
- say "done" without having run the build in this session
