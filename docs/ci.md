# Continuous integration

A board with a `board.py` can be rebuilt and judged on every push. [This repository's own workflow](../.github/workflows/test.yml) does it in KiCad's official container.
The saved `placement.json` is used, so the run takes about a minute. `--offline` keeps it independent of EasyEDA: commit `jlc.lock.json`, which holds the measured facts.

For a board drawn by hand, copy [pcb.yml](../skills/pcb-by-hand/assets/pcb.yml) to `.github/workflows/`. Every push then runs `pcbgate check`.

The library table step matters. On a machine where KiCad has never been started, ERC warns that the configuration
"does not include the symbol library" for every part. Copying KiCad's template tables fixes it:

```sh
mkdir -p ~/.config/kicad/10.0
cp /usr/share/kicad/template/{sym,fp}-lib-table ~/.config/kicad/10.0/
```
