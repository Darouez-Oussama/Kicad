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

## What is added here

- Intent, KiCad's checks and human sign-off in one gate that treats "could not check" as failure
- Mutation testing of the design, *including mistakes shared by the schematic and the contract*, to produce the human review list
- Proof that each custom design rule can fire
- Signatures that lapse when the design changes

None of the first three READMEs describes these in this form. Others may have done them elsewhere.
Three ideas come directly from the projects above: "a rule that has never failed has not been tested"
(ultima6-tw), exemptions by name only (jvanderberg), and comparing an intended netlist with the real one (both, and CircuitDK).
