# Keep and drop: working with an AI on a PCB

Each row says what it rests on:

- **Lived**: seen in the private project history that led to this repository: twelve generated boards and one six-layer controller, a month of sessions with their
  handoff notes, routing logs and reviews. Details that would identify a client are left out.
- **Tested**: reproduced here on real KiCad. See [silent-failures.md](silent-failures.md).
- **Reported**: described by other projects. See [prior-art.md](prior-art.md).
- **Judgement**: engineering reasoning. Challenge it.

## What limited the AI

| What was done | What happened | What replaces it here | Basis |
|---|---|---|---|
| 20 skills and 7.7 MB of notes mined from books, videos and forums | Asked whether it had read them all, the AI answered no. A later review against those same notes found 18 faults, three of them blockers | Knowledge as code that runs on every board, and seven playbooks of 17 KB | Lived |
| Placement decided by hand or by rules of thumb, then "let the router work it out" | A crystal 45 mm from its chip, USB of 186 mm through 18 vias, capacitors 47 mm from their pins. One board went from 3 h 56 min and 3 open nets to 8 min and none after its placement was fixed | Placement and pins solved together, and proven by routing before being accepted | Lived |
| Pins of a buffer or PHY in the opposite order to the connector | No rotation fixes a mirror. 17 Ethernet nets stayed open however long the router ran | The placer may choose pins, timers and gates | Lived |
| Freerouting for hours, detached | A laptop that slept was taken for a hang, killed runs lost everything, and results differed each time | A router that finishes in seconds to minutes and gives the same answer twice | Lived |
| Trusting a green report | A "four-layer" board was two-layer in every file for a day while the reports said it worked: a template had been copied from its predecessor | The layers and thickness are read back from the file that will be ordered | Lived |
| Custom rules written once and never tried | One bad line had switched off every custom rule, on every board made from the template | Each rule must be seen to fire | Lived, Tested |
| Long design documents before the first schematic, rewritten after each change | Numbers in the document, the design file and the board drifted apart | One source, `board.py`. The report is generated | Lived |
| Inserting a part in the middle of the design | Every later R and C was renumbered, and more than 100 nets had to be routed again | References are numbered per block | Lived |
| CPL from KiCad's origins, corrected with a rotation table | Diodes, headers and connectors turned or shifted in the preview, found one at a time over several uploads | Each part's rotation measured on JLCPCB's own footprint | Lived |
| Tools, caches, autosaves and archives in the same git repository | 15 GB of history, files over GitHub's limit, stuck adds | Tools are installed, not committed | Lived |
| A team of AI agents handing work to each other | Useful as an independent reviewer. As a designer it repeated work and lost state when a session ended | One designer. Two new reviewers for each round, with a planted fault to prove that they looked, a judge for disputes, and state in files | Lived |

## What worked, and was kept

| Habit | Why | Basis |
|---|---|---|
| One Python file as the source of the whole board | Every rebuild is complete and comparable | Lived |
| Calculation before layout | On one robot board five faults were found by arithmetic and none by a prototype | Lived |
| Checking the finished copper, not the plan | Rails that passed DRC lost 12.9 % of their voltage in thin tracks | Lived |
| An independent review from zero | It found two supplies feeding everything through a single via each, on a board that had passed all its gates | Lived |
| Measuring rotation against JLCPCB's own data | 522 placements, no wrong one left | Lived |
| Writing down every lesson with its cause | It made this page possible | Lived |
| Writing intent before the schematic, in a form a program can check | Nothing in KiCad knows what you wanted | Tested |
| Making the AI open the datasheet | Models invent plausible pinouts | Reported |
| Looking at renders | A report does not see a connector that faces inwards | Lived |

## Still true for boards drawn by hand

| Habit | What goes wrong | Do instead | Basis |
|---|---|---|---|
| Taking "ERC and DRC pass" as done | A crossed bus and a 47 Ω pull-up both pass | `pcbgate check`, then `mutate` | Tested |
| Running DRC without `--schematic-parity` | Schematic and board can disagree in silence | Always ask for parity | Tested |
| Looking only at errors | KiCad reports a net that disagrees with the schematic as a *warning* | `--severity-all` | Tested |
| Silencing or excluding findings to get a clean report | The check is gone for every future mistake too | A narrow exception with a reason | Tested |
| Writing the check after the design | It describes the design, mistakes included | The contract, or `expect.toml`, first | Judgement |
| Editing files while KiCad has them open | The next save destroys one side's work | Close KiCad | Lived |
| Saving a board from a script without its project file beside it | Net classes and limits return to defaults | Keep `.kicad_pro` beside it | Lived, Tested |
| Trying a fourth fix for the same error | Each patch hides the last one | Go back to the last good commit | Judgement |
| One endless session | Early decisions fall out of context | Decisions live in files; new session per phase | Lived |
