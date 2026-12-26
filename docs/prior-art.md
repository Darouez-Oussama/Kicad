# What already exists

Searched in December 2026. Read these before building more: several go further than this repository in
their own area.

| Project | Strong at | Use it with this repository for |
|---|---|---|
| [jvanderberg/kicad-skills](https://github.com/jvanderberg/kicad-skills) (MIT) | Deep engineering analysis: voltage drop, planes, EMC, heat, decoupling, part sourcing | Step 5 and the review |
| [Novin3dp/claude-KiCad-pcb-designer-skill](https://github.com/Novin3dp/claude-KiCad-pcb-designer-skill) (MIT) | Generating schematics from Python, autorouting dense boards | Step 4 and slow nets in step 5 |
| [ultima6-tw/claude-kicad-pcb-workflow](https://github.com/ultima6-tw/claude-kicad-pcb-workflow) (MIT) | An honest log of a large design, with silent pitfalls. States that its board is unbuilt | Its pitfalls list |
| [Greg3001/kicad-claude-mcp](https://github.com/Greg3001/kicad-claude-mcp) (Apache-2.0) | Many KiCad tools for Claude over MCP | Driving KiCad, if you prefer MCP |
| [CircuitDK](https://pypi.org/project/circuitdk/) | Python as the source of intent, compared with KiCad's netlist | An alternative to the contract |
| [SKiDL](https://github.com/devbisme/skidl) | Circuits written as Python | An alternative to drawing |

We read the README files and parts of the documentation of the first three, and only descriptions of the others.
We have not tested any of them.

Research points the same way. [HWE-Bench](https://arxiv.org/abs/2603.18102), [PCBSchemaGen](https://arxiv.org/abs/2602.00510) and
[CircuitLM](https://arxiv.org/abs/2601.04505) all check generated circuits against datasheet or library data instead of
trusting the model. We know these from search summaries and have not read the papers in full.

Routers and part tools, which this project does not include but knows about:

| Project | Licence | Relation to this one |
|---|---|---|
| [easyeda2kicad.py](https://github.com/uPesy/easyeda2kicad.py) | AGPL-3.0 | Converts JLCPCB's symbols and footprints for KiCad. Use it, installed separately, for a part KiCad does not have. `boardc parts` reads the same public records for a different purpose: as an independent witness that a footprint, its pin 1 and its rotation are right |
| [Freerouting](https://github.com/freerouting/freerouting) | GPL-3.0 | The usual open autorouter. Stronger on boards with many layers, slower, and it does not know currents or planes |
| [KiCadRoutingTools](https://github.com/drandyhaas/KiCadRoutingTools) | MIT | Fast A* router and helpers for KiCad 9 and 10 |
| [JLCKicadTools](https://github.com/matthewlai/JLCKicadTools) | see repository | A table of rotations by package name. Measuring each part replaces the table |

## What is added here

- The MCU's pins, timers and buffer gates chosen by the placer, together with the positions
- A placement accepted only after it has been routed
- The finished copper read back and solved for voltage drop, current and heat, in an open tool, on every build
- End-to-end wiring tests written from the request

- Intent, KiCad's checks and human sign-off in one gate that treats "could not check" as failure
- Mutation testing of the design, *including mistakes shared by the schematic and the contract*, to produce the human review list
- Proof that each custom design rule can fire
- Signatures that lapse when the design changes

None of the first three READMEs describes these in this form. Others may have done them elsewhere.
Three ideas come directly from the projects above: "a rule that has never failed has not been tested"
(ultima6-tw), exemptions by name only (jvanderberg), and comparing an intended netlist with the real one (both, and CircuitDK).
