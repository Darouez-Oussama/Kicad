---
name: pcb-block
description: Add a new part or circuit block (sensor, driver, regulator, MCU, interface) to boardc, with datasheet evidence, calculations and a planted fault. Use when a board needs a circuit that boardc/blocks does not have, or a part that is not in parts.toml.
---

# Add a part or a block

A block is a note to yourself, not a rule: when it does not fit, change it or write the circuit directly in `board.py`. It is a function that adds parts, sizes them from the situation, and records its arithmetic. Put it in the board's own `board.py` first. Move it to
`boardc/blocks` when a second board needs it.

## The part and its card

`boardc learn <order name> <board>` looks the part up at JLCPCB, finds KiCad's symbol (or converts theirs into `lib/`), lays their pads over the footprint, reads the datasheet and writes a draft into
`parts.toml` and `cards.toml` beside `board.py`. The draft was typed by a machine that understands nothing, so:

1. Read what it printed. "**It does not speak of** ..." means that the shop linked another part's sheet: get the right one.
2. Compare every line with its page. What the machine could not place, and what the maker asks for in words, stands below the card as comments.
3. Turn that into `asks`: each capacitor, resistor and strap that the datasheet demands. The head of `boardc/cards.toml` explains all fields, and the DRV8871 in `tests/boards/motor-one/cards.toml` is a finished one.
4. A bridge, a regulator or a transistor needs `outputs`, `pins` and `fb`, or `vth` and `rds`, or the bench cannot run it.
5. Remove `draft = true`. Then `boardc cards <board>` compares the figures with the PDF.

Every figure needs its page, and is the end of the range that the maker guarantees, never the typical value. One that you work out goes into `computed = { "abs VCP" = "VM + 7 V, p. 5" }`.

Then list every part of the maker's typical circuit or evaluation board that your block leaves out, with the reason. Nothing else finds an omission: there is nothing to look at.

## The block

Copy the shape of a short one, such as `ldo` in `boardc/blocks/power.py`:

- take voltages and currents as arguments, never as constants
- `b.calc(...)` for every limit in the datasheet's recommended operating conditions, at the worst corner, with the page in `source`
- `near=at(chip, pin, mm, weight, why=...)` for everything the datasheet's layout figure shows close together
- `draws={rail: amps}` and `watts` for each part, so that the copper and heat solutions include it
- pins of a flexible chip stay open: `mcu.need(...)` or `mcu.io(...)`. The layout chooses them
- `rule=True` in `b.calc` for good practice that a designer may set aside. Without it the limit is a maker's, and nobody can
- `b.note(...)` for what a reader of the schematic must know

## Prove it

A check that has never failed has not been tested. `boardc blind <board> --all` breaks your block in every way it can think of: what is on its list needs an `ask`, a `b.calc` or a `b.measure`.
In `tests/`: build the block with one wrong input and assert that something objects. Then with the right input, and that it passes.
