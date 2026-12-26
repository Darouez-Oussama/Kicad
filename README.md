# Designing PCBs with Claude, without ordering the mistakes

A process, a set of Claude Code skills and a small tool, for people who design KiCad boards with an AI and
are not PCB experts. It was started by a firmware engineer, so it borrows from firmware:
**write the test first, and never trust a test you have not seen fail.**

## The problem in one table

We took a small working board, crossed SDA and SCL at the connector in both schematic and layout, and fitted
a 47 Ω pull-up instead of 4.7 kΩ. Then we ran KiCad 10's own checks at their strictest:

| | ERC | DRC | Schematic parity | `pcbgate` |
|---|---|---|---|---|
| Good board | pass | pass | pass | pass |
| SDA and SCL crossed | **pass** | **pass** | **pass** | stopped |
| 47 Ω pull-up | **pass** | **pass** | **pass** | stopped |

KiCad is not at fault. It checks that a design is consistent, and a design can be consistently wrong. An AI that
draws the schematic, updates the board and reports "0 errors" will do exactly this, politely.
[More silent failures, with the scripts to reproduce them.](docs/silent-failures.md)

## The idea

1. **Say what you want before drawing it.** `contract.toml` lists every net, value, rail and pinout, taken
   from datasheets. Claude drafts it, you challenge it, and only then does a schematic exist.
2. **One gate, and it fails closed.** `pcbgate check` compares the design with the contract, runs ERC, DRC and
   parity, proves that each custom rule can fire, and refuses to run if a file is missing.
3. **Break it on purpose.** `pcbgate mutate` plants mistakes, including ones the schematic and contract
   *share*, and prints those that nothing would notice. That is your review list:

   ```
   Nothing automatic would notice these. A person must check each against the datasheet,
   or add a [[calc]], [[i2c]] or [[decouple]] rule that does:
     [ ] missing part: R3 deleted
     [ ] swapped pins: J1.3 and J1.4 exchanged
     [ ] wrong value: R3 10k -> 100
     ...
   ```
4. **Some things only you can sign.** `pcbgate release` writes no Gerbers until a person has signed the pinouts,
   connectors and footprints. If the design changes, those signatures lapse.

## Start

You need KiCad 10, Python 3.12 or newer, and git.

```sh
pipx install git+https://github.com/Darouez-Oussama/Kicad.git
```

In Claude Code:

```
/plugin marketplace add Darouez-Oussama/Kicad
/plugin install pcb@kicad-process
```

Then open an empty project folder and say *"start a new board"*. The skills follow the work:

| Skill | When |
|---|---|
| `pcb-start` | Interview, requirements, datasheets, contract |
| `pcb-build` | Every schematic or layout edit |
| `pcb-review` | Before ordering, in a fresh session |
| `pcb-bringup` | When boards arrive |
| `pcb-retro` | Afterwards, to turn mistakes into guards |

To see the gate work first:

```sh
git clone https://github.com/Darouez-Oussama/Kicad.git && cd Kicad
python3 -m pcbgate check  examples/i2c-sensor
python3 -m pcbgate mutate examples/i2c-sensor
```

If KiCad is not on your PATH, set `KICAD_CLI`. For example: `export KICAD_CLI="flatpak run --command=kicad-cli org.kicad.KiCad"`.

## Read

- [The process](docs/process.md): eight steps, who leads each, and what ends it
- [Keep and drop](docs/keep-and-drop.md): which habits help an AI design boards, and which hurt
- [contract.toml](docs/contract.md): every key and command
- [Review checklist](docs/review-checklist.md): only what the tools cannot prove
- [Lessons](LESSONS.md): each one tied to the thing that now stops it
- [Prior art](docs/prior-art.md): what others built, and when to use theirs instead
- [Running it in CI](docs/ci.md)

## What this does not promise

It cannot promise that no board will ever fail. It removes a class of mistakes, and tells you which ones are
left for you to look at. It does not simulate, does not judge signal integrity, EMC or heat, and does not know your cable.
If the contract and the schematic share a wrong idea, only the rules you added and your own eyes will find it.

The [example](examples/i2c-sensor) has never been built. Its LM75B data was written from memory by the AI that
made it and has not been compared with the datasheet, so `release` refuses it. That is the process working.

![Render of the example board](docs/example-board.png)

MIT licence. No warranty: you are responsible for what you order and power.
