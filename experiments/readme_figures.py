"""Pictures and the table of the README, made from the example boards as they are in this repository.

    python3 experiments/readme_figures.py            # needs KiCad; run after `boardc build` on each example"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from PIL import Image  # noqa: E402

from boardc import build, physics, report  # noqa: E402
from pcbgate import kicad  # noqa: E402

OUT = ROOT / "docs" / "img"
WHAT = {"diffdrive-eth": "STM32F407, L298N, two encoders, Ethernet, USB-C", "esp32s3-rs485": "ESP32-S3, RS-485, Qwiic, USB-C, 9-14.5 V or USB", "rp2040-can": "RP2040, CAN, USB-C",
        "stm32g4-sensor": "STM32G431, four 0-10 V inputs, CAN, Qwiic",
        "pocket-robot": "ESP32-S3, one Li-ion cell with USB-C charging, two motors with encoders, motion sensor",
        "greenhouse": "ESP32-S3, two soil probes, air sensor, 12 V pump and fan, adapter"}


def main():
    OUT.mkdir(exist_ok=True)
    rows = ["| Board | | Parts | Layers | Description | Checks passed | Reviews |", "|---|---|---|---|---|---|---|"]
    for name, what in WHAT.items():
        b = build.load(ROOT / "examples" / name)
        build.from_kicad(b)
        pro = kicad.Project(b.folder / "kicad", b.name)
        im = report.render(pro, "angle")
        im.thumbnail((1400 if name == "diffdrive-eth" else 800, 1200), Image.LANCZOS)
        im.save(OUT / f"{name}.png", optimize=True)
        v = json.loads((b.folder / "fab" / "manifest.json").read_text())["verdict"]
        lines = len([l for l in (b.folder / "board.py").read_text().splitlines() if l.strip()])
        rows.append(f"| [{name}](examples/{name}) | {what} | {len(b.parts)} | {len(b.layers)} | {lines} lines | {v['pass']} of {sum(v.values())} | {sum('findings' in r for r in json.loads((b.folder / 'review' / 'log.json').read_text())['rounds'])} |")
        if name == "diffdrive-eth":
            cu = physics.Copper(pro.file("pcb"))
            names = {n: next((k for k in cu.pads if k == n or k.endswith("/" + n)), n) for n in b.nets}
            r = next(r for r in physics.supplies(b, cu, names) if r["net"] == "VMOT")
            report.drop_map(b, cu, r).save(OUT / "drop.png", optimize=True)
            T, g = physics.heat(b, cu)
            report.heat_map(b, T, g).save(OUT / "heat.png", optimize=True)
            drop = f"Voltage lost along VMOT: {r['drop'] * 1000:.1f} mV at {r['where']} with {r['amps']:.1f} A. Dark is none, yellow is most"
            heat = f"{T.max():.0f} K above ambient at the warmest spot, with the L298N's own heat going into its heatsink"
    p = ROOT / "README.md"
    s = p.read_text(encoding="utf-8")
    for key, text in (("TABLE", "\n".join(rows)), ("DROP", drop), ("HEAT", heat)):
        s = re.sub(rf"(?s)<!-- {key} -->.*?<!-- /{key} -->", lambda m: f"<!-- {key} -->{text}<!-- /{key} -->" if key != "TABLE" else f"<!-- {key} -->\n{text}\n<!-- /{key} -->", s)
    p.write_text(s, encoding="utf-8")
    print("\n".join(rows))


if __name__ == "__main__":
    main()
