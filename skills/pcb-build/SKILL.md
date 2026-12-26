---
name: pcb-build
description: Draw or change a KiCad schematic or PCB safely with Claude, one block at a time, checking each step with pcbgate. Use for any edit to .kicad_sch, .kicad_pcb, .kicad_pro or .kicad_dru files.
---

# Build or change a board

## Before every edit

1. Ask the user to close the project in KiCad. An open editor overwrites your change when it saves.
2. `git status` must be clean. Commit first if it is not.
3. If the change alters what the board *is*, change `contract.toml` first, and tell the user what
   changed in it and why. Never change the contract to make a failing check pass.

## The loop

One functional block per turn: power input, regulator, MCU core, one interface.

1. Make the edit. Use KiCad library symbols and footprints where they exist. For a generated
   schematic, change the generator and never its output.
2. `pcbgate diff` and read it. Every line must be something you meant to do.
3. Schematic: `pcbgate check` will fail while the board is unfinished. The failures that remain
   must all belong to blocks not drawn yet.
4. Render and look: `kicad-cli sch export pdf`, `kicad-cli pcb render`. A clean report on
   an unreadable sheet is not done.
5. Commit with the reason.

## Layout

Place before routing, and have the user approve placement from a render. Order: connectors and
mounting holes, then the switching regulator loop, decoupling capacitors, crystal, then the rest.
Follow the layout figure in each datasheet. Keep one unbroken ground plane under signals.
Let the user route in KiCad, or use an autorouter for slow signals. Route switching loops, USB, RF and
sense lines by hand.

Fab limits belong in the board setup and `.kicad_dru`, not in your head. After you write a custom
rule, `pcbgate check` proves that it can fire.

## When a check fails

Fix the design. If the finding is truly harmless, add one `[[accept]]` with the exact type, a
narrow `match` and a reason, and tell the user. Do not set checks to "ignore" or exclude them
in the GUI: the gate treats both as failures.

If the same problem survives three attempts, stop editing. Return to the last good commit, explain
what you now believe is wrong, and ask.
