# Rules for this board

`expect.toml` is what was asked for. `board.py` is how it is done. `kicad/`, `report.html` and `fab/` are generated: change `board.py` and run `boardc build .`

- Never raise a limit, remove an `expect` line or accept a finding to get a pass. Changing the request is the user's decision.
- Facts come from a datasheet that is open, or are marked `seen = "memory"`.
- "Done" means `boardc build` passed in this session and you looked at the pictures. Report what was not checked.
- What will be connected is in `expect.toml` under `[[outside]]`, in numbers. `said = "user"` only for what the user really said.
- One new agent checks the whole circuit before anything is placed (`boardc review . --circuit`, skill `pcb-review`), and after a later change only what has changed. Nothing is ordered before that.
- Never write the user's words for `--user-said`. Only the user accepts a serious fault.
