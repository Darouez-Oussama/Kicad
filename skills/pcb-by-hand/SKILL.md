---
name: pcb-by-hand
description: Work on a board that is drawn in KiCad by a person (or came from elsewhere) instead of generated from board.py. Writes requirements.md and contract.toml from datasheets, then edits schematic and layout one block at a time under pcbgate. Use for existing .kicad_sch or .kicad_pcb projects.
---

# A board drawn by hand

For a new board described in words, `pcb-design` is faster and checks more. This is for projects that live in KiCad.

# Part 1: before the schematic

The result is two files the user has agreed to: `requirements.md` and `contract.toml`.
Do not create or edit a schematic during this skill. A contract written after the
schematic only repeats the schematic's mistakes.

## 1. Interview

Copy `assets/requirements.md` into the project and fill it with the user. Ask in small
groups, and do not fill gaps with guesses: write "OPEN" and list the open items at the end.
Always settle these, because changing them later means a new board:

- where power comes from, its worst-case voltage, and what happens on reverse polarity
- every external connector: the exact mating part, its pin order, who defined that order
- current of each load, at start-up as well as steady state
- size, mounting holes, enclosure, height limits
- who fabricates and assembles, how many, and the latest useful delivery date
- how firmware gets in, and what can be measured if it does not boot

## 2. Choose parts, then get the documents

For each chip, download the manufacturer's datasheet PDF, plus its layout guide or
reference schematic if one exists. Check that the exact order code is in stock and that its
package matches. If you cannot open a datasheet, say so and stop on that part. Do not
recall a pinout from memory.

## 3. Write the contract

Copy `assets/contract.toml`. The keys are explained in `docs/contract.md`, two folders above this skill.

- Copy `pins` from the datasheet's pin table for the chosen package, never from the KiCad symbol.
  The gate compares the two, and that comparison is worthless if both came from the symbol.
- Put the page or table in `pinout`, so that a person can open it in ten seconds.
- For each strap, enable, boot and address pin, say in the net's `why` what level it selects.
- For each value that matters, add a `[[calc]]` with the datasheet's formula and limits.

Show the user the contract as a table of nets and ask them to challenge it. Commit it.

## 4. Set up the project

Copy `assets/CLAUDE.md`, `assets/bringup.md` and `assets/pcb.yml` (to `.github/workflows/`).
Then continue with part 2.

# Part 2: build or change it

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
