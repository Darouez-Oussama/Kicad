# The process for a board drawn by hand

A board described in `board.py` has the same steps, but the machine does most of them: see [how it works](how-it-works.md).

Eight steps. Each one ends at a gate that somebody or something can actually check.

| | Step | Who leads | Gate |
|---|---|---|---|
| 1 | Requirements | You, interviewed by Claude | No OPEN items left |
| 2 | Parts and datasheets | Claude finds, you choose | A PDF for every chip, exact order code in stock |
| 3 | **Contract, before any schematic** | Claude drafts, you challenge | You agree with the net table; committed |
| 4 | Schematic, one block at a time | Claude | `pcbgate diff` shows only what was intended |
| 5 | Placement, then routing | You and Claude | You approve a render of the placement before routing starts |
| 6 | Proof | The machine | `pcbgate check` passes; `pcbgate mutate` survivors are reviewed |
| 7 | Sign-off and release | You | `pcbgate sign`, then `pcbgate release` |
| 8 | Bring-up and retro | You, with Claude reading the plan | Measurements written down; lessons given guards |

## Why the contract comes before the schematic

ERC and DRC compare a design with rules, and parity compares the board with the schematic. None of
them knows what you *wanted*. If the schematic is wrong, the board copies the mistake and every
report is clean.

The contract is a second statement of the design, taken straight from the datasheets. An error now has to be
made twice, the same way, to get through. In firmware terms: the contract is the test, the schematic is
the implementation, and you write the test first.

This only works while the two stay independent. `pcbgate` therefore has no command that
generates a contract from a schematic, and it should not gain one.

## Who does what

**Claude is good at:** reading long datasheets, writing the contract, repetitive schematic work, scripts,
comparing two lists of 200 pins, and drafting the bring-up plan.

**Claude is unreliable at:** pinouts from memory, judging a layout from coordinates, knowing whether a
connector faces the right way, and saying that something is not finished.

**Only you can:** hold the part against a 1:1 print, know the cable, decide what risk is acceptable,
and sign.

**Get an experienced engineer** for mains or other dangerous voltages, lithium battery charging, radio layouts
without a certified module, high-speed memory, and anything where a failure can hurt somebody. The process
helps them. It does not replace them.

## Spend your attention where it pays

`pcbgate mutate` lists the mistakes that nothing automatic would notice on *your* board. Those lines,
the pinout sign-offs and the connectors are where ten careful minutes prevent a respin.
Re-reading what a machine already proves does not.

## Before paying for boards

1. `pcbgate release` writes `fab/` from the same copy that passed DRC, with a manifest of checksums and the commit.
2. Open the Gerbers in a viewer, then in the fab's own preview. Check layer order, outline, drills and slots.
3. For assembly, check the rotation and pin 1 of every chip, diode and connector in the assembler's preview.
   Footprint rotations often differ between KiCad and assemblers, and `pcbgate` cannot see this.
4. Order the smallest quantity. The first batch is a test.
