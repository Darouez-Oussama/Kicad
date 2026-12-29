---
name: pcb-block
description: Add a new part or circuit block (sensor, driver, regulator, MCU, interface) to boardc, with datasheet evidence, calculations and a planted fault. Use when a board needs a circuit that boardc/blocks does not have, or a part that is not in parts.toml.
---

# Add a part or a block

A block is a note to yourself, not a rule: when it does not fit, change it or write the circuit directly in `board.py`. It is a function that adds parts, sizes them from the situation, and records its arithmetic. Put it in the board's own `board.py` first. Move it to
`boardc/blocks` when a second board needs it.

## The part

In `parts.toml` beside `board.py`:

```toml
["TMP117AIDRVR"]
symbol = "Sensor_Temperature:TMP117xxDRV"
lcsc = "C2677534"
seen = "memory"        # until boardc parts has compared it, or you have the datasheet page open
about = "0.1 C I2C sensor, 1.8-5.5 V"
```

1. Open the datasheet. If you cannot, say so and leave `seen = "memory"`.
2. Symbol and footprint from KiCad's libraries if they exist. If not, `easyeda2kicad` can convert JLCPCB's (`pip install easyeda2kicad`, it is AGPL and separate from
   this project). Put the result in `lib/` beside `board.py`, compare every pin with the datasheet, and do not publish it: the drawings belong to EasyEDA.
3. `boardc parts <board>` lays JLCPCB's pads over the footprint and compares the pin names. Read the differences it prints.

## The card

`cards.toml` beside `board.py`, or `boardc/cards.toml`. The bench judges every situation by it, and the circuit is not finished while a demand on it is open.

```toml
[DRV8833PWPR]
doc = "TI SLVSAR1E, p. 3 to 7 and 16"
model = "bridge"
abs = { VM = [-0.3, 11.8], "*" = [-0.5, 7.0] }          # absolute maximum per pin
quiet = { "~{SLEEP}" = ["low", "0.5"] }                # level it needs while nobody drives it
asks = [{ id = "vcp", text = "10 nF from VCP to VM, p. 3", between = { pins = ["VCP", "VM"], min = "10n" } }]
```

Every figure needs its page, and is the end of the range that the maker guarantees, never the typical value. `boardc cards <board>` compares them with the PDF. A figure that you work
out goes into `computed = { "abs VCP" = "VM + 7 V, p. 5" }`. The head of `boardc/cards.toml` explains all fields.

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

A check that has never failed has not been tested. In `tests/`: build the block with one wrong input (too much current, wrong resistor, swapped pins) and assert that
`b.problems()` or `expect` objects. Then with the right input, and that it passes.
