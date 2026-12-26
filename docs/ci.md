# Continuous integration

Copy [pcb.yml](../skills/pcb-by-hand/assets/pcb.yml) to `.github/workflows/` in a board's repository.
Every push then runs `pcbgate check` in KiCad's official container.

The library table step matters. On a machine where KiCad has never been started, ERC warns that the configuration
"does not include the symbol library" for every part. Copying KiCad's template tables fixes it:

```sh
mkdir -p ~/.config/kicad/10.0
cp /usr/share/kicad/template/{sym,fp}-lib-table ~/.config/kicad/10.0/
```
