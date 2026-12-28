"""Every lesson's guard, and every relative link, must exist."""
import json
import re
import unittest
from pathlib import Path

from pcbgate import contract, signoff

ROOT = Path(__file__).resolve().parent.parent


class Docs(unittest.TestCase):
    def test_every_lesson_has_a_guard(self):
        tests = "".join(p.read_text() for p in (ROOT / "tests").glob("test_*.py"))
        gates = "".join((ROOT / "boardc" / f).read_text() for f in ("gates.py", "cli.py"))
        rows = re.findall(r"^\| (\d+) \|.*\| (\w+):(.+?) \|$", (ROOT / "LESSONS.md").read_text(), re.M)
        self.assertEqual([int(n) for n, *_ in rows], list(range(1, len(rows) + 1)))
        for number, kind, name in rows:
            exists = {"test": f"def {name}(" in tests, "contract": name in contract.SCHEMA, "gate": name in gates,
                      "sign": name in signoff.BOARD or name == "pinout"}[kind]
            self.assertTrue(exists, f"lesson {number}: no guard {kind}:{name}")

    def test_links(self):
        for page in (p for p in ROOT.rglob("*.md") if ".git" not in p.parts):
            for link in re.findall(r"\]\((?!https?:|#)([^)#]+)", page.read_text()):
                self.assertTrue((page.parent / link).exists(), f"{page.relative_to(ROOT)} -> {link}")

    def test_everything_the_tool_reads_is_in_the_package(self):
        """Installed with pip, the tool had no cards and stopped at every board. In the repository nobody noticed."""
        import fnmatch
        import tomllib
        pats = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["setuptools"]["package-data"]["boardc"]
        data = [str(f.relative_to(ROOT / "boardc")) for f in (ROOT / "boardc").rglob("*") if f.is_file() and f.suffix != ".py" and "__pycache__" not in f.parts]
        self.assertIn("cards.toml", data)
        self.assertEqual([f for f in data if not any(fnmatch.fnmatchcase(f, p) for p in pats)], [])

    def test_the_template_is_a_finished_circuit(self):
        """A new board must start from something that works, also after a rule was added."""
        from boardc import bench, build
        b = build.load(ROOT / "boardc/template")
        r = bench.run(b)
        self.assertEqual(b.problems() + build.on_paper(b, offline=True) + ([] if r.ok else r.lines()), [])

    def test_skills_stay_small(self):
        """Every description is loaded in every session, so the whole set must stay cheap."""
        files = list((ROOT / "skills").glob("*/SKILL.md"))
        self.assertLessEqual(len(files), 8)
        self.assertLess(sum(f.stat().st_size for f in files), 24_000)

    def test_examples_are_finished_and_the_readme_agrees(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for board in sorted((ROOT / "examples").glob("*/board.py")):
            fab, name = board.parent / "fab", board.parent.name
            v = json.loads((fab / "manifest.json").read_text())["verdict"]
            self.assertEqual(v["fail"], 0, name)
            self.assertEqual(f"**{name}** " in readme, v["warn"] > 0, f"{name}: every warning is explained in the README, and nothing else is")
            self.assertIn(f"{v['pass']} of {v['pass'] + v['warn']}", next(l for l in readme.splitlines() if l.startswith(f"| [{name}]")))
            sheet = (fab / "BRINGUP.md").read_text(encoding="utf-8")
            self.assertNotIn("()", sheet, "a reading without a place to measure it")
            self.assertNotIn("_SENSE (", sheet, "a shunt to ground is not a short")

    def test_template_contract_loads(self):
        assets = ROOT / "skills" / "pcb-by-hand" / "assets"
        contract.load(assets / "contract.toml")
        text = "\n".join(re.sub(r"^# ?(?=\[|\w+ = )", "", l) for l in (assets / "contract.toml").read_text().splitlines())
        path = ROOT / "tests" / "tmp-contract.toml"
        try:
            path.write_text(text)
            self.assertIn("calc", contract.load(path))
        finally:
            path.unlink()


if __name__ == "__main__":
    unittest.main()
