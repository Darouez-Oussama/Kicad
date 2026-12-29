# Rules for this board

`expect.toml` is what was asked for. `board.py` is the circuit. `layout.py`, if there is one, is the drawing. `kicad/`, `report.html` and `fab/` are generated: change these three and run `boardc build .`

- `boardc next .` says where this board stands and what comes next.
- What was changed in KiCad is lost at the next build, unless `boardc adopt .` has written it into `layout.py`.
- The designer decides, the tool measures. A rule of thumb may be set aside with `b.overrule(check, why)`. A datasheet, KiCad and the request may not.
- Never raise a limit, remove an `expect` line or accept a finding to get a pass. Changing the request is the user's decision.
- Facts come from a datasheet that is open. `boardc learn PART .` drafts a card for a new part, and somebody compares it with the pages.
- Choose parts with `boardc find`, not out of the library, and write down with `b.chose()` what you compared.
- A pass is silent about what nobody asked. `boardc blind .` lists it.
- "Done" means `boardc build` passed in this session and you looked at the pictures. Report what was not checked.
- What will be connected is in `expect.toml` under `[[outside]]`, in numbers. `said = "user"` only for what the user really said.
- One new agent checks the whole circuit before anything is placed (`boardc review . --circuit`, skill `pcb-review`), and after a later change only what has changed. Nothing is ordered before that.
- Never write the user's words for `--user-said`. Only the user accepts a serious fault.
