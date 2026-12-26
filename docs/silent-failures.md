# What KiCad passes without a word

KiCad's checks are good and this process depends on them. But they answer "does this break a rule?",
not "is this the board you wanted?", and in some cases the command line answers "no violations" when it
did not check at all.

Measured on **KiCad 10.0.9** with `kicad-cli` at its strictest: `--severity-all --exit-code-violations`, and
for DRC also `--schematic-parity --refill-zones`. Exit code 0 means pass and 5 means violations.
Reproduce it with `python3 experiments/silent_failures.py`.

| Fault planted in the example board | ERC | DRC + parity | `pcbgate check` |
|---|---|---|---|
| None | 0 | 0 | pass |
| *Control:* impossible 50 mm clearance rule | 0 | 5 | |
| *Control:* minimum track wider than the tracks | 0 | 5 | |
| SDA and SCL crossed at the connector, drawn and routed | **0** | **0** | stops |
| 47 Ω I2C pull-up instead of 4.7 kΩ | **0** | **0** | stops |
| 50 mm rule, plus a typo in a *different* rule | 0 | **0** | stops |
| 50 mm rule with an unknown property in its condition | 0 | **0** | stops |
| 50 mm rule with a missing bracket | 0 | **0** | stops |
| Track limit broken, project file missing | 0 | **0** | stops |
| Track limit broken, check set to "ignore" | 0 | **0** | stops |
| Parity requested, schematic file missing | | **0** | stops |

Also seen on the same version:

- Without `--exit-code-violations`, the exit code is 0 even with violations. A CI job without it is always green.
- A net that differs between schematic and board is a **warning** (`net_conflict`). `--severity-error` hides it.
- A violation type stops being listed at 199 entries. "199" means "199 or more".
- `pcbnew.LoadBoard` from a folder without the `.kicad_pro`, then `SaveBoard` into a folder that has one, replaces that
  project's limits with defaults.

## ERC against wiring mistakes

`experiments/erc_catch_rate.py` draws 63 broken versions of the example schematic and runs ERC on each.
Any ERC message at all counts as caught.

```
mistake              KiCad ERC    contract
open pin              21/21       21/21   
swapped pins           1/8         8/8    
shorted nets           5/10       10/10   
wrong value            0/12       12/12   
wrong footprint        0/6         6/6    
missing part           0/6         6/6    
all                   27/63       63/63   
```

This is one small board, so the percentages are not a law. The pattern matters more: ERC finds electrical
contradictions such as an open pin or two outputs joined. It cannot find a plausible connection to the wrong place.

The contract's score comes from mistakes made only in the schematic. If the contract holds the same wrong idea, far
less is caught: 15 of 24 on this board. `pcbgate mutate` lists the rest by name for a person to check.
