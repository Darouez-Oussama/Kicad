"""The whole gate, on real KiCad. Each test plants a fault that kicad-cli alone
passes with exit code 0, and requires the gate to stop it."""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pcbgate import cli, contract, kicad, signoff

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "examples" / "i2c-sensor"
sys.path.insert(0, str(ROOT / "experiments"))
import silent_failures  # noqa: E402


class Gate(unittest.TestCase):
    def setUp(self):
        self.top = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.top)
        self.dir = self.top / "board"
        shutil.copytree(EXAMPLE, self.dir, ignore=shutil.ignore_patterns("fab", "*.kicad_prl", "__pycache__"))

    def file(self, ext):
        return self.dir / f"i2c-sensor.kicad_{ext}"

    def edit(self, ext, old, new):
        text = self.file(ext).read_text()
        self.assertIn(old, text)
        self.file(ext).write_text(text.replace(old, new))

    def gate(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = cli.main([*args, str(self.dir)])
        self.assertEqual([p.name for p in self.top.iterdir()], ["board"], "scratch copies must be removed")
        return code, out.getvalue()

    def stopped(self, expected, code=1):
        got, text = self.gate("check")
        self.assertEqual(got, code, text)
        self.assertRegex(text, expected)

    def test_good_board_passes(self):
        code, text = self.gate("check")
        self.assertEqual(code, 0, text)

    @unittest.skipUnless(importlib.util.find_spec("pcbnew"), "redraws the board with KiCad's Python module, which this interpreter cannot import")
    def test_crossed_connector_that_kicad_passes(self):
        silent_failures.regenerate(self.dir, silent_failures.CROSSED)
        self.stopped(r"net SDA: SPLIT[\s\S]*ok    erc[\s\S]*ok    drc")

    def test_typo_kills_every_custom_rule(self):
        good = '(version 1)\n(rule wide (condition "A.NetName == \'/GND\'") (constraint track_width (min 0.2mm)))\n'
        self.file("dru").write_text(good)
        self.assertEqual(self.gate("check")[0], 0)
        self.file("dru").write_text(good + "(rule typo (constraint clearence (min 1mm)))\n")
        self.stopped(r"rule 'wide' never fires")

    def test_rule_that_matches_nothing(self):
        self.file("dru").write_text('(version 1)\n(rule hv (condition "A.NetClas == \'HV\'") (constraint clearance (min 1mm)))\n')
        self.stopped(r"rule 'hv' never fires")

    def test_missing_files_are_not_a_pass(self):
        self.file("sch").unlink()
        self.stopped("missing", code=2)
        self.file("pro").unlink()
        self.stopped("expected exactly one", code=2)

    def test_silenced_check(self):
        data = json.loads(self.file("pro").read_text())
        data["board"]["design_settings"]["rule_severities"] = {"clearance": "ignore"}
        self.file("pro").write_text(json.dumps(data))
        self.stopped("'clearance' is set to 'ignore'")

    def test_accept_needs_a_real_match(self):
        with open(self.dir / "contract.toml", "a") as f:
            f.write('\n[[accept]]\ncheck="erc"\ntype="pin_not_connected"\nmatch="U1"\nwhy="test"\n')
        self.stopped("stale")

    def test_release(self):
        code, text = self.gate("release")
        self.assertEqual(code, 2, text)  # not committed
        git = ["git", "-C", str(self.dir), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        commit = lambda: [subprocess.run([*git, *a], check=True, env=env, capture_output=True)
                          for a in (["init", "-q"], ["add", "."], ["commit", "-qm", "x"])]
        commit()
        code, text = self.gate("release")
        self.assertEqual(code, 1, text)
        self.assertIn("unsigned: pinout:U1", text)
        self.assertFalse((self.dir / "fab").exists())

        with self.assertRaises(kicad.GateError):  # stdin is not a terminal
            self.sign_all(tty=False)
        self.sign_all()
        commit()
        code, text = self.gate("release")
        self.assertEqual(code, 0, text)
        files = json.loads((self.dir / "fab" / "manifest.json").read_text())["sha256"]
        self.assertTrue(any(f.endswith(".drl") for f in files) and "bom.csv" in files, files)
        self.assertIn("U1", (self.dir / "fab" / "positions.csv").read_text())
        self.assertIn("LM75B", (self.dir / "fab" / "bom.csv").read_text())

        self.edit("pcb", '(size 0.8 0.8)', '(size 0.9 0.9)')
        code, text = self.gate("sign")
        self.assertIn("the design has changed", text)
        self.assertNotIn("pinout:U1", text)  # the chip's own evidence did not change

    def sign_all(self, tty=True):
        project = kicad.Project.find(self.dir)
        intent = contract.load(self.dir / "contract.toml")
        with project.scratch() as copy:
            netlist = kicad.read_netlist(copy)
        with mock.patch("sys.stdin.isatty", return_value=tty, create=True), mock.patch("builtins.input", return_value="Test"), \
                contextlib.redirect_stdout(io.StringIO()):
            for item in signoff.pending(project, intent, netlist):
                signoff.sign(project, intent, netlist, item)

    def test_diff(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        for a in (["init", "-q"], ["add", "."], ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "x"]):
            subprocess.run(["git", "-C", str(self.dir), *a], check=True, env=env, capture_output=True)
        self.assertIn("no electrical change", self.gate("diff")[1])
        self.edit("sch", '"4.7k"', '"47k"')
        self.assertIn("R1 value: 4.7k -> 47k", self.gate("diff")[1])


if __name__ == "__main__":
    unittest.main()
