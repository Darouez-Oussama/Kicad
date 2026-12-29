---
name: pcb-review
description: Independent review by new agents that did not design the board. One checks the whole circuit before the layout, and later what has changed. Two can review the finished board. Use before the layout, before ordering, or when asked to check, criticise or approve a PCB.
---

# Review before ordering

The designer, human or AI, reads what they meant instead of what is there. So a reviewer is always a **new agent**: not you, not a fork of this conversation, and
never the same one twice.

## Before the layout: one agent, the whole circuit

`boardc review <board> --circuit` packs the whole circuit of a new board and prints one prompt. Then steps 4 to 7 below. Blocks that passed on other boards are in it on purpose:
serious faults have been found in such blocks later. Afterwards the same command packs only what has changed since, with its neighbours. More load on an unchanged block is a change.

## The finished board

A layout that you drew yourself: `boardc review <board> --copper` makes one pack, and the order sheet stays closed until that reviewer is through.
Two agents, without `--copper`, for a board that must not fail.

1. `boardc build <board>` passes.
2. `boardc review <board>` makes a pack for each review that is still missing, normally two, and prints one prompt per pack.
3. Start a new agent for each prompt, at the same time, with that prompt and nothing else. Do not say what you changed, what you suspect or what others found.
   If you cannot start agents, ask the user to paste each prompt into its own new session.
4. `boardc review <board> --findings <file>` for each. If it says that the file is incomplete, send that message to the same reviewer. Read the sentence that
   counted as finding the planted fault. If it is about something else, treat it as a real finding.
5. Check each finding yourself against the datasheet before you touch the design, then answer it:
   `boardc review <board> --answer 1.2 fixed "10 k from CAN_TX to 3.3 V, SN65HVD233 datasheet"`. If the bench finds this fault now, add `--rule "words of its demand"`:
   it then answers for the other boards.

   | Answer | Meaning | For `dead` and `degraded` |
   |---|---|---|
   | `fixed` | it was right, and the design has changed | |
   | `wrong` | it was mistaken, with the evidence | a judge decides: step 6 |
   | `accepted` | it is right and stays | only the user. Ask them, and pass their own words with `--user-said "..."`. Never write those words yourself |

6. `boardc review <board> --judge` packs what you called wrong for one more new agent. `--verdict <file>` reads the ruling. If the claim is right, fix it.
7. For each real fault, ask what would have caught it without a reviewer: a rule of the bench, a calculation, a line in `expect.toml`. Add that. The tool passes the
   fault on to the boards beside this one that share the part or the block. A board that had already finished needs only one short question: `boardc review <that board> --ask`
   prints the prompt for one new agent, `--answers <file>` reads the reply. A "yes" opens the board again.
8. The same `untidy` remark from two reviewers is a limit that is missed on every board.
9. Build again, and start at 2.

**When it ends.** When two reviewers of exactly this design and copper found their planted fault, accounted for every part, and found nothing `dead` or `degraded`. A
single reviewer misses about three faults in ten. After four designs with real faults, stop and tell the user what the findings have in common.

`review/REVIEW.md` keeps the record. `fab/ORDER.md` stays closed until the loop has ended, and names the parts that nobody could check and what the reviewers would have
asked. Tell the user in plain words what they found, and read them both lists.

## A board drawn by hand

The same loop with packs you make: the request, the netlist, the schematic and layer plots as PDF, both 3D sides, the datasheets. First `pcbgate check`, and
`pcbgate mutate`, whose survivors are the mistakes nothing automatic would notice. The reviewers rebuild each chip's connections from its datasheet *before* reading
the contract, then go through `docs/review-checklist.md` (two folders above this skill).

Do not run `pcbgate sign`. Those statements are the user's to make.

## If you are the reviewer or the judge

Read `BRIEF.md` in the folder you were given, and nothing outside it but datasheets. Keep every file that you make in that folder: another reviewer may be at work beside you. Do not write "looks good" about something you did not check.
