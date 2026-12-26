# Keep and drop: working with Claude on a PCB

Each row says what it rests on:

- **Tested**: reproduced here, on real KiCad. See [silent-failures.md](silent-failures.md).
- **Reported**: other projects describe it. See [prior-art.md](prior-art.md).
- **Judgement**: engineering practice and reasoning. Challenge it.

This list is not yet based on the project that led to this repository. The `pcb-retro` skill exists to
do that review, and its results belong here with a fourth label, **Lived**.

## Keep

| Habit | Why | Basis |
|---|---|---|
| Write intent before the schematic, in a file a program can check | Nothing in KiCad knows your intent | Tested |
| Make Claude open the datasheet and cite the page | Models invent plausible pinouts, and research tools that do better feed them datasheet data | Reported |
| Small steps: edit, diff, check, look, commit | You can always return to the last good state | Judgement |
| Commit before each AI edit | Undo in a chat is not undo in a file | Judgement |
| Net labels on pins for AI-drawn schematics | Reads and diffs like a netlist, and avoids wires that almost touch | Reported |
| Plant a fault to prove that a check works | A custom rule with a typo looks the same as a rule that passes | Tested |
| Look at renders | Reports do not see silkscreen under a part or a connector facing inwards | Reported |
| Review in a fresh session | The author sees what they meant | Judgement |
| Let Claude write the bring-up plan before ordering | That is when a missing test point is still free | Judgement |

## Drop

| Habit | What goes wrong | Do instead | Basis |
|---|---|---|---|
| "Design me a board that does X" | Hidden decisions, found at bring-up | Interview, then contract | Judgement |
| Taking "ERC and DRC pass" as done | A crossed bus and a 47 Ω pull-up both pass | `pcbgate check`, then `mutate` | Tested |
| Running DRC without `--schematic-parity` | Schematic and board can disagree in silence | Always ask for parity | Tested |
| Looking only at errors | KiCad reports a board net that disagrees with the schematic as a *warning* | `--severity-all` | Tested |
| Letting Claude silence, exclude or "ignore" findings to get a clean report | The check is gone for every future mistake too | `[[accept]]`, narrow, with a reason | Tested |
| Letting Claude write the check after the design | It describes the design, mistakes included | Contract first | Judgement |
| Editing files while KiCad has them open | The next save destroys one side's work | Close KiCad | Judgement |
| Saving a board from a script without its project file beside it | Net classes and limits return to defaults | Keep `.kicad_pro` beside it, then compare | Tested |
| Autorouting everything and accepting it at 0 DRC errors | DRC does not judge loops, return paths or heat | Route critical nets by hand first | Reported |
| Trying a fourth fix for the same error | Each patch hides the last one | Go back to the last good commit | Judgement |
| One endless session | Early decisions fall out of context | Decisions live in files; new session per phase | Judgement |
