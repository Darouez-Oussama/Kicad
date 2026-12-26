# Rules for working on this board

`contract.toml` says what the board must be. The schematic and PCB must meet it.

- Pin numbers, limits and formulas come from a datasheet you have open. If you cannot open it, say so.
- Never edit `contract.toml` to make a check pass. Changing it is a design decision: explain it first.
- Never write `signoff.json` or get round the prompt of `pcbgate sign`. Those are the user's statements.
- Never disable, ignore or exclude a check. Use `[[accept]]` with a reason, and tell the user.
- One block at a time: edit, `pcbgate diff`, `pcbgate check`, look at a render, commit.
- KiCad must be closed while you edit its files.
- "Done" means you ran the check in this session. Report what you did not check.
