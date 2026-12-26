---
name: pcb-start
description: Start a new KiCad board with Claude. Interviews the user, writes requirements.md, reads the datasheets and writes contract.toml before any schematic exists. Use when someone wants a new PCB, hands over a brief or an empty KiCad project, or asks where to begin.
---

# Start a board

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
Next is the `pcb-build` skill.
