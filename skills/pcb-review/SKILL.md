---
name: pcb-review
description: Adversarial review of a KiCad board before ordering. Runs pcbgate, then hunts for what automatic checks cannot see, against datasheets. Use when a board is said to be finished, before sending it to a fab, or when asked to check someone's PCB.
---

# Review before ordering

Work in a fresh session, not the one that designed the board. The author, human or AI, reads
what they meant instead of what is there.

**A board with `board.py`:** run `boardc build` and stop if it fails. Then read `expect.toml` against the user's request, not against the design: is every signal
that was asked for there? Read each `accept(...)` reason and each part marked `seen = "memory"`. Then do steps 3 to 5.

**A board drawn by hand:**

1. `pcbgate check`. Stop if it fails.
2. `pcbgate mutate`. The survivors at the bottom are mistakes nothing automatic would notice.
   Check each one against the datasheet or the mating part, or add a rule to the contract.
3. Export the netlist, and rebuild each chip's connections from its datasheet *before* reading the
   contract. Then compare. This is the only step that catches a shared wrong idea.
4. Go through `docs/review-checklist.md` (two folders above this skill), item by item.
5. Render every copper layer and both 3D sides, and look at them. For generated boards the pictures are in `report.html`.

Report each finding as: what, where, evidence (document and page), consequence, and how sure you
are. Sort by whether the board would be dead, degraded or merely untidy. Do not write "looks
good" about something you did not check: list what you did not check.

Do not run `pcbgate sign`. Those statements are the user's to make. Give them the list from
`pcbgate sign`, with the documents opened at the right pages, so that each takes a minute.
