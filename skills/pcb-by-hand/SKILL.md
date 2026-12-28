---
name: pcb-by-hand
description: Work on a board that is drawn in KiCad by a person (or came from elsewhere) instead of generated from board.py. Writes requirements.md and contract.toml from datasheets, then edits schematic and layout one block at a time under pcbgate. Use for existing .kicad_sch or .kicad_pcb projects.
---

# A board drawn by hand

# Part 1: before the schematic

The result is two files the user has agreed to: `requirements.md` and `contract.toml`. A contract written
after the schematic only repeats its mistakes.

## 1. Interview

Copy `assets/requirements.md` into the project and fill it with the user. Do not fill gaps with guesses:
write "OPEN". Always settle these, because changing them later means a new board:

- where power comes from, its worst-case voltage, and what happens on reverse polarity
- every external connector: the exact mating part, its pin order, who defined that order
- current of each load, at start-up as well as steady state
- size, mounting holes, enclosure, height limits
- who fabricates and assembles, how many, and the latest useful delivery date
- how firmware gets in, and what can be measured if it does not boot

## 2. Choose parts, then get the documents

For each chip, get the maker's datasheet and its layout guide or reference schematic. Check that the exact
order code is in stock and that its package matches. If you cannot open a datasheet, say so and stop on that
part. Do not recall a pinout from memory.

## 3. Write the contract

Copy `assets/contract.toml`. The keys are explained in `docs/contract.md`, two folders above this skill.

- Copy `pins` from the datasheet's table for the chosen package, never from the KiCad symbol: the gate
  compares the two.
- Put the page or table in `pinout`.
- For each strap, enable, boot and address pin, say in the net's `why` what level it selects.
- For each value that matters, a `[[calc]]` with the datasheet's formula and limits.

Show the user the contract as a table of nets to challenge. Commit it. Copy `assets/CLAUDE.md`, `assets/bringup.md` and `assets/pcb.yml` (to `.github/workflows/`).

# Part 2: build or change it

## Before every edit

1. Ask the user to close the project in KiCad: an open editor overwrites your change.
2. `git status` must be clean. Commit first if it is not.
3. If the change alters what the board *is*, change `contract.toml` first and tell the user. Never change it
   to make a failing check pass.

## The loop

One functional block per turn.

1. Make the edit, with KiCad's own symbols and footprints where they exist.
2. `pcbgate diff` and read it. Every line must be something you meant to do.
3. `pcbgate check` fails while the board is unfinished: what remains must belong to blocks not drawn yet.
4. Render and look: `kicad-cli sch export pdf`, `kicad-cli pcb render`.
5. Commit with the reason.

## Layout

Place before routing: connectors and mounting holes, the switching regulator loop, decoupling capacitors,
crystal, then the rest. Have the user approve it from a render. Follow the layout figure in each datasheet, and
keep one unbroken ground plane under signals. Fab limits belong in the board setup and `.kicad_dru`.

## When a check fails

Fix the design. If the finding is truly harmless, add one `[[accept]]` with the exact type, a narrow `match`
and a reason, and tell the user. If the same problem survives three attempts, return to the last good commit,
explain what you now believe is wrong, and ask.
