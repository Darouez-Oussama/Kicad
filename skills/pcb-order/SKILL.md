---
name: pcb-order
description: Prepare and check a JLCPCB order (Gerbers, BOM, CPL, part stock, placement preview) for a finished board. Use when someone wants to order, upload files, or asks why JLCPCB shows a part rotated, missing or unconfirmed.
---

# Order from JLCPCB

`boardc build` and `boardc check` write `fab/` only for a board that passed, from exactly the copper they judged. If `ORDER.md` begins with "Do not order", the files belong to an older state. For a hand-drawn board use `pcbgate release`.

0. `boardc review <board> --status` must say that the board was reviewed. If not, run the `pcb-review` skill first.
1. Commit, build again without `--offline`, and read `fab/ORDER.md`. It lists the form fields and what to look at.
2. `boardc parts <board>`: every order code read from JLCPCB's records. Anything "not measured" has a guessed rotation and must be looked at in their preview.
3. The user uploads the files and pays. You cannot see their screen: ask for a screenshot of the placement preview and compare it with the render in `report.html`.
4. Check together, in this order: board size and layer count as read from the Gerbers, the stackup name, "unconfirmed" BOM lines, then pin 1 of each chip and the
   cathode of each diode and LED.

| Symptom | Cause |
|---|---|
| part shown rotated by 90 or 180 degrees | its record was not measured: `boardc parts`, build again, upload the CPL again |
| part beside its pads | origin of a through-hole part: same cure |
| line "unconfirmed" with quantity 0 | the code appears on two BOM lines, or is out of stock |
| no part drawn | JLCPCB has no footprint for that code. The board is unaffected |
| surprising price | via size below 0.3 mm, filled vias on four layers (free from six up: `boardc quote`), many extended parts, or a hand-soldering fee |

Recommend five boards, two assembled. Never say that a board will work. Say what was checked, and that the first power-up follows `fab/BRINGUP.md`.
