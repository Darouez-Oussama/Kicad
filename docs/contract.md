# contract.toml

The file sits beside the `.kicad_pro`. A misspelt table or key is an error, because a
check that silently does not run is worse than none.
There is a complete, working one in [examples/i2c-sensor](../examples/i2c-sensor/contract.toml).

Pins are written `U1.8`: reference, dot, pin number.

| Table | Keys | What is checked |
|---|---|---|
| `[board]` | `name`, `ground` (list, default `["GND"]`), `derate` (default 0.8) | Every pin whose symbol name is GND, VSS, AGND, DGND or similar is on a ground net |
| `[[part]]` | `ref` (one or a list), `value`, `footprint`, optional `mpn`, `why` | Exact match. Parts missing from either side fail. `4k7`, `4.7k` and `4.7 kΩ` are equal; `100nF 50V` and `100nF 10V` are not |
| `[[part]]`, more than 2 pins | also `datasheet`, `pinout`, `pins` | Datasheet pin names against the symbol's. Write `"VCC=+Vs"` when they only differ in naming. Connectors are exempt |
| `[[part]]` | `supply = { pins, min, max }` | The rail on those pins is within limits, and the part appears in the rail's `loads` |
| `[[net]]` | `name`, `pins`, optional `why` | Exactly these pins are connected together, no more and no fewer. `name` is yours; KiCad's may differ |
| `[[nc]]` | `pins`, `why` | Really unconnected. The reason is compulsory |
| `[[rail]]` | `net`, `volts`, `source_ma`, `loads` | Sum of loads is under `source_ma` × `derate` |
| `[[decouple]]` | `pin`, `cap`, `max_mm` | Same net, and centre-to-centre pad distance. This is a straight line, so look at the real loop too |
| `[[i2c]]` | `sda`, `scl`, `rail`, `khz`, `bus_pf`, `devices` | Pull-ups in the window given by the I2C specification (100 and 400 kHz modes), SDA/SCL pin names, address clashes |
| `[[calc]]` | `name`, `expr`, `min`, `max`, optional `tol`, `why` | Arithmetic on part values, at every tolerance corner. `R1` is its value in ohms, `C1` in farads, `V["+3V3"]` a rail |
| `[[accept]]` | `check` (`erc` or `drc`), `type`, `match`, `why` | Lets one KiCad finding through. Fails when it no longer matches anything |

Every pin on the schematic must appear in one `[[net]]` or `[[nc]]`. Forgotten pins are how boot straps
get left floating.

## Useful calcs

```toml
[[calc]]
name = "regulator output, 0.8 V reference"
expr = "0.8 * (1 + R1/R2)"
min = 3.2
max = 3.4
tol = 0.01

[[calc]]
name = "LED current in mA, 2 V LED"
expr = "(V['+3V3'] - 2.0) / R5 * 1000"
min = 1
max = 8
tol = 0.05

[[calc]]
name = "24 V input at the ADC pin at 30 V"
expr = "30 * R8 / (R7 + R8)"
min = 0
max = 3.2
tol = 0.01
```

## Commands

| Command | Does |
|---|---|
| `pcbgate check` | Contract, ERC, disabled checks, custom rules, DRC and parity |
| `pcbgate mutate` | Breaks the design on purpose. Lists the mistakes nothing would notice |
| `pcbgate diff --rev HEAD~3` | Parts, values and pins changed since a git revision |
| `pcbgate sign`, `pcbgate sign --item NAME` | Lists or records what only a person can check. Signatures lapse when the design changes |
| `pcbgate release` | Writes `fab/`, only if everything passes, everything is signed and the project is committed |
| `pcbgate pins U1` | C header with the nets of one chip, for the firmware |

Exit codes: 0 passed, 1 the design failed, 2 the gate could not run.
All work happens in a temporary copy beside the project. Only `sign` and `release` write to the project.

A signature is a promise, not a lock. `pcbgate sign` refuses to run without a terminal, which
stops an agent from signing by habit, but anyone who can edit `signoff.json` can forge it.
