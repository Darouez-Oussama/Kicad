---
name: pcb-retro
description: Turn a finished or failed PCB project into lessons that cannot be forgotten. Mines git history and past Claude sessions, separates habits that helped from habits that hurt, and gives each lesson an automatic guard. Use after a board is ordered or brought up, or to review an older project.
---

# Learn from a board

## 1. Collect evidence

- `git log --stat` on the project. Look for the same file fixed again and again, reverts, and
  commits named fix, again, really, final.
- `pcbgate diff --rev <old>` between milestones: which pins and values kept changing?
- Past Claude Code sessions, in `~/.claude/projects/<project path>/*.jsonl`: the user correcting Claude,
  "done" followed by a failure, long stretches with no commit.
- Bench notes and fab emails. Ask the user what cost them the most time.

## 2. Judge each habit

For every working habit you find, fill in: what was done, what happened next (cite the commit
or session), and a verdict of keep, change or drop. If there is only one example, say so. Do not credit a
habit merely because the board worked in the end.

## 3. Write lessons with guards

A lesson is finished only when something will stop the mistake next time: a wrong board in
`tests/test_mistakes.py` and the rule that stops it, a rule in `pcbgate`, a contract entry, a line in a skill, in
that order. Ask which principle was broken, not which part: the rule has to hold for circuits that nobody has
drawn yet. Watch it fail first. Then add the lesson to `LESSONS.md`.

## 4. Before publishing

This repository is public and client boards are not. Lessons may contain the mistake and the
generic circuit. They may not contain client or product names, schematics, order codes tied
to a client, prices, or quotes from private sessions. Show the user the exact text and get a
clear yes before pushing.
