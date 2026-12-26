---
name: pcb-bringup
description: Plan and run the first power-up of a new PCB, and debug one that does not work. Use when planning a first power-up, when boards arrive, or when a new board is dead, hot or misbehaving.
---

# Bring up a board

Write `bringup.md` before ordering (template in `skills/pcb-by-hand/assets`). For a generated board `fab/BRINGUP.md` already holds the expected readings. If a step in it cannot be
done because there is no test point or header, the board is not ready to order.

When boards arrive, the user has the hands and you have the plan. Give one step at a time, with
the expected reading, and wait for the real one.

1. Unpowered: look at polarity and pin 1, then measure resistance from each rail to ground. Do this on
   a bare board too, if there is one, to separate a design fault from an assembly fault.
2. Bench supply, with the current limit just above the expected idle current. If it hits the limit, switch off.
3. Rails in order: voltage, then ripple, then temperature by touch or camera. `report.html` predicts the drop on each supply and the warmest spot: compare.
4. Clock, reset and boot straps. Then the debugger. Then a program that only blinks.
5. One peripheral at a time, using the header from `boardc pins` or `pcbgate pins`.

A reading that surprises you is information about the design. Write it down before changing
anything, and change one thing at a time. When it works, or when the cause is found, run the
`pcb-retro` skill.
