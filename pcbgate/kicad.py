"""Everything that touches KiCad: finding it, running it, reading its files."""
import contextlib
import glob
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path


class GateError(Exception):
    """The gate could not do its job. Never the same thing as a pass."""


# --- running kicad-cli ------------------------------------------------------

def cli_command():
    if os.environ.get("KICAD_CLI"):
        return shlex.split(os.environ["KICAD_CLI"], posix=os.name != "nt")
    if shutil.which("kicad-cli"):
        return ["kicad-cli"]
    for pattern in ("/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli",
                    r"C:\Program Files\KiCad\*\bin\kicad-cli.exe"):
        found = sorted(glob.glob(pattern))
        if found:
            return [found[-1]]
    if shutil.which("flatpak") and not subprocess.run(
            ["flatpak", "info", "org.kicad.KiCad"], capture_output=True).returncode:
        return ["flatpak", "run", "--command=kicad-cli", "org.kicad.KiCad"]
    raise GateError("kicad-cli not found. Install KiCad 10, or set KICAD_CLI to the command that runs it.")


def run(*args):
    try:
        done = subprocess.run([*cli_command(), *map(str, args)], capture_output=True, text=True)
    except OSError as e:
        raise GateError(f"cannot start kicad-cli: {e}. Check KICAD_CLI") from None
    text = (done.stdout + done.stderr).strip()
    if done.returncode:
        raise GateError(f"kicad-cli {' '.join(map(str, args[:3]))} failed ({done.returncode}): {text[-600:]}")
    return text


# --- a project on disk ------------------------------------------------------

@dataclass
class Project:
    root: Path
    name: str

    def file(self, ext):
        return self.root / f"{self.name}.kicad_{ext}"

    @classmethod
    def find(cls, where):
        where = Path(where).resolve()
        if where.is_file():
            return cls(where.parent, where.stem)
        found = sorted(where.glob("*.kicad_pro"))
        if len(found) != 1:
            raise GateError(f"{where}: expected exactly one .kicad_pro, found {len(found)}. "
                            "Without a project file KiCad silently checks against default rules.")
        return cls(where, found[0].stem)

    @contextlib.contextmanager
    def scratch(self):
        """A disposable copy, beside the original so that ../libs paths still resolve."""
        beside = self.root.parent
        tmp = Path(tempfile.mkdtemp(prefix=".pcbgate-", dir=beside if os.access(beside, os.W_OK) else None))
        try:
            shutil.copytree(self.root, tmp, dirs_exist_ok=True, ignore=shutil.ignore_patterns(
                ".git", ".venv", "node_modules", "*-backups", "fab", "*.lck", ".pcbgate-*"))
            yield Project(tmp, self.name)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


# --- netlist ----------------------------------------------------------------

@dataclass
class Part:
    ref: str
    value: str
    footprint: str
    fields: dict = field(default_factory=dict)


@dataclass
class Netlist:
    parts: dict      # ref -> Part
    nets: dict       # net name -> set of "U1.3"
    functions: dict  # "U1.3" -> pin name from the symbol

    @property
    def pin_net(self):
        return {pin: net for net, pins in self.nets.items() for pin in pins}


def read_netlist(project):
    if not project.file("sch").exists():
        raise GateError(f"missing schematic {project.file('sch').name}")
    out = project.root / "pcbgate-netlist.xml"
    run("sch", "export", "netlist", "--format", "kicadxml", "-o", out, project.file("sch"))
    root = ET.parse(out).getroot()
    out.unlink()
    parts = {}
    for c in root.iter("comp"):
        fields = {f.get("name"): f.text or "" for f in c.iter("field")}
        parts[c.get("ref")] = Part(c.get("ref"), c.findtext("value") or "", c.findtext("footprint") or "", fields)
    nets, functions = {}, {}
    for n in root.iter("net"):
        pins = nets.setdefault(n.get("name"), set())
        for node in n.iter("node"):
            pin = f"{node.get('ref')}.{node.get('pin')}"
            pins.add(pin)
            # KiCad 10 writes pinfunction as NAME_NUMBER.
            functions[pin] = (node.get("pinfunction") or "").removesuffix("_" + node.get("pin"))
    if not parts or not nets:
        raise GateError("KiCad exported an empty netlist, so there is nothing to check")
    return Netlist(parts, nets, functions)


# --- s-expressions and pad positions ----------------------------------------

TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|([()])|([^\s()"]+)', re.S)


def sexpr(text):
    """Parse into nested lists. Raises GateError if brackets do not balance."""
    text = re.sub(r"^\s*#.*$", "", text, flags=re.M)
    stack = [[]]
    for quoted, bracket, atom in TOKEN.findall(text):
        if bracket == "(":
            stack.append([])
        elif bracket == ")":
            if len(stack) < 2:
                raise GateError("unbalanced ')'")
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(atom or quoted)
    if len(stack) != 1:
        raise GateError("unbalanced '('")
    return stack[0]


def child(node, key):
    return next((n for n in node if isinstance(n, list) and n and n[0] == key), None)


def pad_positions(board):
    """'U1.8' -> [(x, y), ...] in mm, for every pad on the board."""
    pads = {}
    for fp in sexpr(Path(board).read_text(encoding="utf-8"))[0]:
        if not (isinstance(fp, list) and fp[0] == "footprint"):
            continue
        ref = next((n[2] for n in fp if isinstance(n, list) and n[0] == "property" and n[1] == "Reference"), None)
        x, y, *angle = map(float, child(fp, "at")[1:4])
        a = math.radians(angle[0] if angle else 0)
        for pad in (n for n in fp if isinstance(n, list) and n[0] == "pad"):
            px, py = map(float, child(pad, "at")[1:3])
            pads.setdefault(f"{ref}.{pad[1]}", []).append(
                (x + px * math.cos(a) + py * math.sin(a), y - px * math.sin(a) + py * math.cos(a)))
    return pads


# --- ERC and DRC ------------------------------------------------------------

def _report(project, args):
    out = project.root / f"pcbgate-{args[1]}.json"
    out.unlink(missing_ok=True)
    log = run(*args, "--severity-all", "--format", "json", "-o", out,
              project.file("sch" if args[0] == "sch" else "pcb"))
    if not out.exists():
        raise GateError(f"kicad-cli wrote no {args[1]} report: {log[-400:]}")
    return json.loads(out.read_text(encoding="utf-8")), log


def erc(project):
    data, _ = _report(project, ("sch", "erc"))
    return [v for sheet in data["sheets"] for v in sheet["violations"]], data


def drc(project, parity=True, save=False):
    args = ["pcb", "drc", "--refill-zones"]
    if parity:
        args.append("--schematic-parity")
    if save:
        args.append("--save-board")
    data, log = _report(project, args)
    # KiCad 10.0.9 prints this and still exits 0 with an empty parity list.
    if parity and re.search(r"failed to fetch schematic|require a fully annotated", log, re.I):
        raise GateError("KiCad skipped the schematic parity test: " + log.splitlines()[0])
    return data["violations"] + data["unconnected_items"] + data.get("schematic_parity", []), data


def describe(v):
    where = "; ".join(i["description"] for i in v.get("items", [])[:2])
    return f"{v['type']}: {v['description']}" + (f" [{where}]" if where else "")


# --- are the custom design rules alive? -------------------------------------

def _dump(node):
    if isinstance(node, list):
        return "(" + " ".join(map(_dump, node)) + ")"
    return node if re.fullmatch(r"[\w.+-]+", node) else '"' + node.replace('"', '\\"') + '"'


def dead_rules(project):
    """(dead, unproven) custom rules.

    KiCad drops the whole .kicad_dru when one line has a typo, and ignores a
    rule whose condition never matches, with exit code 0 both times. So make
    each rule impossible to satisfy, one at a time, and insist that it fires.
    """
    path = project.file("dru")
    if not path.exists():
        return [], []
    tree = sexpr(path.read_text(encoding="utf-8"))
    rules = [n for n in tree if isinstance(n, list) and n and n[0] == "rule"]
    if not rules:
        return [], []

    def fires(index):
        rule = rules[index]
        probe = f"pcbgate_probe_{index}"
        forced, changed = ["rule", probe], False
        for clause in rule[2:]:
            if clause[0] == "severity":
                continue
            if clause[0] == "constraint":
                if changed or not (child(clause, "min") or child(clause, "max")):
                    continue
                limit = ["min", "1000mm"] if child(clause, "min") else ["max", "0.0001mm"]
                clause, changed = ["constraint", clause[1], limit], True
            forced.append(clause)
        if not changed:
            return None
        with project.scratch() as copy:
            copy.file("dru").write_text(path.read_text(encoding="utf-8") + "\n" + _dump(forced) + "\n", encoding="utf-8")
            found, _ = drc(copy, parity=False)
        return any(probe in v["description"] for v in found)

    with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        results = list(pool.map(fires, range(len(rules))))
    names = [r[1] for r in rules]
    return ([n for n, r in zip(names, results) if r is False],
            [n for n, r in zip(names, results) if r is None])


def disabled_checks(project):
    """Rule severities set to 'ignore', and individual exclusions, in the project file."""
    data = json.loads(project.file("pro").read_text(encoding="utf-8"))
    board = data.get("board", {}).get("design_settings", {})
    schematic = data.get("erc", {})
    ignored = {("drc", k) for k, v in board.get("rule_severities", {}).items() if v == "ignore"}
    ignored |= {("erc", k) for k, v in schematic.get("rule_severities", {}).items() if v == "ignore"}
    excluded = len(board.get("drc_exclusions", [])) + len(schematic.get("erc_exclusions", []))
    return ignored, excluded


# Checks that KiCad 10 or its bundled project templates switch off. Nobody chose to hide these.
DEFAULT_OFF = {
    ("drc", k) for k in ("missing_courtyard", "track_not_centered_on_via", "tuning_profile_track_geometries",
                         "footprint_filters_mismatch", "footprint_type_mismatch",
                         "pth_inside_courtyard", "npth_inside_courtyard")
} | {("erc", k) for k in ("single_global_label", "four_way_junction", "simulation_model_issue", "footprint_filter")}

