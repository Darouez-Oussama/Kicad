---
name: pcb-retro
description: Turn a finished or failed PCB project into lessons that cannot be forgotten. Mines git history and past Claude sessions, separates habits that helped from habits that hurt, and gives each lesson an automatic guard. Use after a board is ordered or brought up, or to review an older project.
---

# Learn from a board

## 1. Collect evidence

- `git log --stat` on the project. Look for the same file fixed again and again, reverts, and
  commits named fix, again, really, final.
- `pcbgate diff --rev <old>` between milestones: which pins and values kept changing?
- Past Claude Code sessions, in `~/.claude/projects/<project path>/*.jsonl`. Look for the user correcting
  Claude, for "done" followed by a failure, and for long stretches with no commit.
- Bench notes and fab emails. Ask the user what cost them the most time.

## 2. Judge each habit

For every working habit you find, fill in: what was done, what happened next (cite the commit
or session), and a verdict of keep, change or drop. If there is only one example, say so. Do not credit a
habit merely because the board worked in the end.

## 3. Write lessons with guards

A lesson is finished only when something will stop the mistake next time. In order of preference:
a rule in `pcbgate`, a `[[calc]]` or other contract entry in the template, a sign-off question,
a line in a skill. Prove the guard by planting the mistake and watching it fail. Then add the
lesson to `LESSONS.md` in the format used there.

## 4. Before publishing

This repository is public and client boards are not. Lessons may contain the mistake and the
generic circuit. They may not contain client or product names, schematics, order codes tied
to a client, prices, or quotes from private sessions. Show the user the exact text and get a
clear yes before pushing.
