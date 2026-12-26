---
name: pcb-review
description: Independent review of a KiCad board in rounds, each by a new agent that did not design it, until a round finds nothing that matters. Use when a board passes its checks, before ordering, or when asked to check, criticise or approve a PCB.
---

# Review before ordering

The designer, human or AI, reads what they meant instead of what is there. So the reviewer is always a **new agent**: not you, not a fork of this
conversation, not the agent of the round before.

## The loop, for a board with `board.py`

1. `boardc build <board>` passes.
2. `boardc review <board>` packs the round and prints the prompt for the reviewer.
3. Start a new agent with that prompt and nothing else. Do not tell it what you changed, what you suspect, or what earlier rounds found. If you cannot start
   agents, ask the user to paste the prompt into a new session.
4. `boardc review <board> --findings <file>`. One fault was planted in the pack. If the reviewer missed it, the round proves nothing: use its findings, and go on
   with another agent. Read the sentence that counted as finding it. If that sentence is about something else, treat it as a real finding.
5. Check each finding yourself against the datasheet before you touch the design. Reviewers invent faults too. Then answer it:
   `boardc review <board> --answer 1.2 fixed "10 k from CAN_TX to 3.3 V, SN65HVD230 datasheet, layout guidelines"`
   - `fixed`: it was right, and the design has changed
   - `wrong`: it was mistaken, with the evidence
   - `accepted`: it is right and stays. For anything but `untidy` this is the user's decision
6. For each real fault, ask what would have caught it without a reviewer: a calculation, a line in `expect.toml`, a rule in the block. Add that, so that the
   next board is safe for free.
7. Build again, and start at 2.

**When it ends.** At the first round that finds the planted fault and nothing `dead` or `degraded`. That can be round one. If problems keep coming, go through at
least four rounds. If the fourth still finds real ones, stop and tell the user what they have in common: the request, a block or a datasheet was misread.

`review/REVIEW.md` keeps the record, and `fab/ORDER.md` says "do not order yet" until the loop has ended. A change to circuit, parts or placement starts it again.
Tell the user in plain words what each round found, and what no reviewer could check.

## A board drawn by hand

The same loop with a pack you make: the request, the netlist, the schematic and layer plots as PDF, both 3D sides, the datasheets. First `pcbgate check`, and
`pcbgate mutate`, whose survivors are the mistakes nothing automatic would notice. The reviewer rebuilds each chip's connections from its datasheet *before* reading
the contract, then goes through `docs/review-checklist.md` (two folders above this skill).

Do not run `pcbgate sign`. Those statements are the user's to make.

## If you are the reviewer

Read `BRIEF.md` in the folder you were given, and nothing outside it but datasheets. Do not write "looks good" about something you did not check: list it under
`not_checked`.
