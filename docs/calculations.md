# The arithmetic, and where it comes from

Everything is in [`calc.py`](../boardc/calc.py), [`field.py`](../boardc/field.py) and [`physics.py`](../boardc/physics.py), and is tested against exact solutions
or a calculation by hand in [`tests/test_calc.py`](../tests/test_calc.py) and [`tests/test_boardc.py`](../tests/test_boardc.py).

| Question | Method | Source |
|---|---|---|
| How wide for this current? | I = 0.048 ΔT^0.44 A^0.725 outside, 0.024 inside, A in square mils | IPC-2221. Conservative on boards with planes |
| How wide for this voltage drop? | ρ L I / (t ΔV), copper at 40 °C | |
| How many vias? | barrel area with 18 µm plating, the same chart, halved | IPC-2221 |
| What current melts it? | Onderdonk | |
| How far apart for this voltage? | table 6-1, functional spacing only | IPC-2221 |
| Which width for 50, 90 or 100 Ω? | Laplace's equation on the cross-section, two grids, extrapolated | tested against Cohn's exact stripline |
| When does length matter? | edge / 6 x velocity | the echo is back before the edge has passed |
| Buck ripple, peak, capacitance under bias | worst corner of the input range, inductor at 80 % | X5R/X7R bias curve is a rough fit: use the maker's for tight cases |
| Junction temperature | ambient + board rise + P θ | datasheet θ, board rise checked against the heat solution |
| Crystal capacitors and start-up | 2 (CL - stray), gm / (4 ESR ω² (C0 + CL)²) ≥ 5 | ST AN2867 |
| I²C pull-ups | (V - 0.4) / 3 mA to t_r / (0.8473 C) | NXP UM10204 |
| Dividers | every tolerance corner, not the nominal | |
| Voltage in the finished copper | resistor network of tracks, vias and pours, solved exactly | sheet resistance 0.5 mΩ per square at 35 µm |
| Board temperature | 2-D conduction in copper and FR-4, 11 W/m²K to still air on both faces | average agrees with P / (2 h A) |

## Two rules of the house

- A limit has a source. "Because it felt right" is not one, and a limit is never moved to make a board pass.
- A number from memory is a claim. Parts carry `seen = "jlc"`, `"web"` or `"memory"`, and the report shows which were confirmed.
