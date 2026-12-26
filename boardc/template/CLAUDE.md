# Rules for this board

`expect.toml` is what was asked for. `board.py` is how it is done. `kicad/`, `report.html` and `fab/` are generated: change `board.py` and run `boardc build .`

- Never raise a limit, remove an `expect` line or accept a finding to get a pass. Changing the request is the user's decision.
- Facts come from a datasheet that is open, or are marked `seen = "memory"`.
- "Done" means `boardc build` passed in this session and you looked at the pictures. Report what was not checked.
- After the build passes, two new agents review the board (`boardc review .`, skill `pcb-review`), again after each fix, until both find nothing that matters. Nothing is ordered before that.
- Never write the user's words for `--user-said`. Only the user accepts a serious fault.
