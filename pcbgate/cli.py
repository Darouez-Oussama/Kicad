"""Command line. Exit codes: 0 pass, 1 the design failed, 2 the gate could not run."""
import argparse
import datetime
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import __version__, contract as contracts, kicad, mutate, signoff
from .kicad import GateError, Project

CAP = 199  # KiCad stops listing a violation type here


class Report:
    def __init__(self):
        self.failed = False

    def section(self, name, covered, problems):
        problems = list(problems)
        self.failed |= bool(problems)
        print(f"{'FAIL' if problems else 'ok  '}  {name:<10} {covered}")
        for p in problems[:40]:
            print(f"        - {p}")
        if len(problems) > 40:
            print(f"        ... and {len(problems) - 40} more")


def unaccepted(kind, violations, contract):
    """Violations not named in [[accept]], plus accept entries that no longer match anything."""
    rules = [a for a in contract.get("accept", []) if a["check"] == kind]
    used, left, count = set(), [], {}
    for v in violations:
        count[v["type"]] = count.get(v["type"], 0) + 1
        text = kicad.describe(v)
        hit = next((i for i, a in enumerate(rules) if a["type"] == v["type"] and a["match"] in text), None)
        used.add(hit) if hit is not None else left.append(text)
    left += [f"stale [[accept]], nothing matches it: {a['type']} / {a['match']}" for i, a in enumerate(rules) if i not in used]
    left += [f"{t}: KiCad stops listing at {n}, so there may be more" for t, n in count.items() if n >= CAP]
    if any(v["type"] in ("lib_symbol_issues", "footprint_link_issues") and "does not include the" in v["description"]
           for v in violations):
        left.append("hint: this machine has no KiCad library tables. Start KiCad once, or see docs/ci.md")
    return left


def gate(project, contract, report, keep_checked=None):
    version = kicad.run("version")
    if int(re.match(r"\d*", version)[0] or 0) < 10:
        raise GateError(f"needs KiCad 10 or newer, found {version!r}")
    for ext in ("sch", "pcb", "pro"):
        if not project.file(ext).exists():
            raise GateError(f"missing {project.file(ext).name}")
    with project.scratch() as copy:
        netlist = kicad.read_netlist(copy)
        pads = kicad.pad_positions(copy.file("pcb"))
        report.section("contract", f"{len(netlist.parts)} parts, {len(netlist.pin_net)} pins",
                       contracts.check(contract, netlist, pads))

        found, _ = kicad.erc(copy)
        report.section("erc", f"{len(found)} raised by KiCad", unaccepted("erc", found, contract))

        ignored, excluded = kicad.disabled_checks(project)
        hidden = [f"{k} check {t!r} is set to 'ignore' in the project"
                  for k, t in sorted(ignored - kicad.DEFAULT_OFF)]
        if excluded:
            hidden.append(f"{excluded} violation(s) excluded in the KiCad GUI. Use [[accept]] with a reason instead")
        report.section("settings", "checks switched off in the project file", hidden)

        dead, unproven = kicad.dead_rules(copy)
        report.section("rules", "custom design rules proven to fire" if project.file("dru").exists() else "no custom rules",
                       [f"rule {n!r} never fires, even with an impossible limit. A typo anywhere in the "
                        ".kicad_dru disables all of it" for n in dead])
        for n in unproven:
            print(f"        note: rule {n!r} has no 'min' to push, so test it by hand")

        found, _ = kicad.drc(copy, save=True)
        report.section("drc+parity", f"{len(found)} raised by KiCad, zones refilled", unaccepted("drc", found, contract))
        if keep_checked:
            keep_checked(copy, netlist)
    return netlist


def cmd_check(args):
    project = Project.find(args.project)
    contract = contracts.load(project.root / "contract.toml")
    report = Report()
    netlist = gate(project, contract, report)
    pending = signoff.pending(project, contract, netlist)
    print(f"\n{'FAILED' if report.failed else 'PASSED'} the automatic checks. "
          + (f"{len(pending)} human sign-off(s) still needed before ordering (pcbgate sign)." if pending
             else "All human sign-offs are in place."))
    return int(report.failed)


def cmd_mutate(args):
    project = Project.find(args.project)
    contract = contracts.load(project.root / "contract.toml")
    with project.scratch() as copy:
        netlist = kicad.read_netlist(copy)
    if problems := contracts.check(contract, netlist):
        raise GateError("fix the contract check first: " + problems[0])
    table = mutate.score(contract, netlist)
    titles = {"slips": "Slips: the schematic is wrong, the contract is right",
              "beliefs": "Shared beliefs: the schematic and the contract are wrong together"}
    for group, title in titles.items():
        print(title)
        for kind, (caught, total, _) in sorted(table[group].items()):
            print(f"  {kind:<16} {caught:>4} / {total:<4} caught")
        print()
    left = [(k, t) for k, row in sorted(table["beliefs"].items()) for t in row[2]]
    if left:
        print("Nothing automatic would notice these. A person must check each against the datasheet,\n"
              "or add a [[calc]], [[i2c]] or [[decouple]] rule that does:")
        for kind, text in left:
            print(f"  [ ] {kind}: {text}")
    return int(any(row[2] for row in table["slips"].values()))


def cmd_sign(args):
    project = Project.find(args.project)
    contract = contracts.load(project.root / "contract.toml")
    with project.scratch() as copy:
        netlist = kicad.read_netlist(copy)
    pending = signoff.pending(project, contract, netlist)
    if not args.item:
        print("\n".join(f"[ ] {name}\n      {question}" for name, question in pending.items()) or "nothing left to sign")
        return 0
    signoff.sign(project, contract, netlist, args.item)
    return 0


def cmd_release(args):
    project = Project.find(args.project)
    contract = contracts.load(project.root / "contract.toml")
    out = project.root / "fab"
    if out.exists():
        raise GateError(f"{out} already exists. Move it away so that two releases cannot mix")
    git = lambda *a: subprocess.run(["git", "-C", str(project.root), *a], capture_output=True, text=True)
    commit, dirty = git("rev-parse", "HEAD"), git("status", "--porcelain", "--", ".")
    if commit.returncode or dirty.stdout.strip():
        raise GateError("commit the project first, so that the order can be traced to one version")
    report = Report()
    stage = Path(tempfile.mkdtemp(prefix="pcbgate-fab-", dir=project.root.parent))

    def export(copy, netlist):
        """Plot from the very copy that DRC just refilled and judged."""
        if report.failed or signoff.pending(project, contract, netlist):
            return
        pcb, sch = copy.file("pcb"), copy.file("sch")
        layers = [n[1] for n in kicad.child(kicad.sexpr(pcb.read_text(encoding="utf-8"))[0], "layers")[1:]
                  if n[1].endswith((".Cu", ".Mask", ".Paste", ".SilkS")) or n[1] == "Edge.Cuts"]
        kicad.run("pcb", "export", "gerbers", "--layers", ",".join(layers), "-o", f"{stage}/", pcb)
        kicad.run("pcb", "export", "drill", "-o", f"{stage}/", pcb)
        kicad.run("pcb", "export", "pos", "--format", "csv", "--units", "mm", "-o", stage / "positions.csv", pcb)
        kicad.run("sch", "export", "bom", "--fields", "Reference,Value,Footprint,MPN,${QUANTITY}",
                  "--group-by", "Value,Footprint,MPN", "-o", stage / "bom.csv", sch)
        kicad.run("sch", "export", "pdf", "-o", stage / "schematic.pdf", sch)
        plotted = len([f for f in stage.iterdir() if re.fullmatch(r"\.g\w+", f.suffix) and f.suffix != ".gbrjob"])
        if plotted != len(layers):
            raise GateError(f"plotted {plotted} Gerber files for {len(layers)} layers")
        files = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(stage.iterdir())}
        (stage / "manifest.json").write_text(json.dumps({
            "board": contract.get("board", {}).get("name", project.name), "commit": commit.stdout.strip(),
            "made": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "kicad": kicad.run("version"), "pcbgate": __version__, "sha256": files}, indent=2) + "\n")

    try:
        netlist = gate(project, contract, report, export)
        pending = signoff.pending(project, contract, netlist)
        for name, question in pending.items():
            print(f"        - unsigned: {name}: {question}")
        if report.failed or pending:
            print("\nREFUSED. No fabrication files were written.")
            return 1
        shutil.move(stage, out)
        out.chmod(0o755)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    print(f"\nRELEASED to {out}. Open the Gerbers in a viewer, then in the fab's own preview, before paying.")
    return 0


def cmd_diff(args):
    """What changed electrically since a git revision."""
    project = Project.find(args.project)
    top = subprocess.run(["git", "-C", str(project.root), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if top.returncode:
        raise GateError("not a git repository")
    top = Path(top.stdout.strip())
    with tempfile.TemporaryDirectory(prefix=".pcbgate-", dir=top.parent) as tmp:
        archive = Path(tmp) / "old.tar"
        got = subprocess.run(["git", "-C", str(top), "archive", "-o", str(archive), args.rev], capture_output=True, text=True)
        if got.returncode:
            raise GateError(got.stderr.strip())
        shutil.unpack_archive(archive, tmp, filter="data")
        old = kicad.read_netlist(Project(Path(tmp) / project.root.relative_to(top), project.name))
    with project.scratch() as copy:
        new = kicad.read_netlist(copy)
    lines = [f"- part {r}" for r in sorted(old.parts.keys() - new.parts.keys())]
    lines += [f"+ part {r} {new.parts[r].value}" for r in sorted(new.parts.keys() - old.parts.keys())]
    for r in sorted(old.parts.keys() & new.parts.keys()):
        for what in ("value", "footprint"):
            a, b = getattr(old.parts[r], what), getattr(new.parts[r], what)
            if a != b:
                lines.append(f"~ part {r} {what}: {a} -> {b}")
    a, b = old.pin_net, new.pin_net
    lines += [f"~ pin {p}: {a.get(p, '(absent)')} -> {b.get(p, '(absent)')}" for p in sorted(a.keys() | b.keys()) if a.get(p) != b.get(p)]
    print("\n".join(lines) or "no electrical change")
    return 0


def cmd_pins(args):
    """A C header of one chip's nets, so that firmware and copper cannot disagree."""
    project = Project.find(args.project)
    with project.scratch() as copy:
        netlist = kicad.read_netlist(copy)
    if args.ref not in netlist.parts:
        raise GateError(f"no part {args.ref}")
    word = lambda s: re.sub(r"\W+", "_", s.rsplit("/", 1)[-1].replace("+", "P")).strip("_").upper()
    print(f"/* Generated by pcbgate from {project.name}, {args.ref} ({netlist.parts[args.ref].value}). Do not edit. */\n#pragma once\n")
    for pin, net in sorted(netlist.pin_net.items(), key=lambda kv: mutate._pin_key(kv[0])):
        if pin.rsplit(".", 1)[0] == args.ref and len(netlist.nets[net]) > 1:
            number = pin.rsplit(".", 1)[1]
            print(f'#define NET_{word(net)}_{args.ref}_{word(number)} "{netlist.functions[pin]}"')
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pcbgate", description=__import__("pcbgate").__doc__)
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(required=True)

    def add(name, fn, text, *extra):
        p = sub.add_parser(name, help=text)
        for names, kw in extra:
            p.add_argument(*names, **kw)
        p.add_argument("project", nargs="?", default=".", help="project folder (default: here)")
        p.set_defaults(fn=fn)

    add("check", cmd_check, "contract, ERC, rule liveness, DRC and parity")
    add("mutate", cmd_mutate, "break the design on purpose; print what nothing would notice")
    add("sign", cmd_sign, "list or record the checks only a person can make", (["--item"], {}))
    add("release", cmd_release, "write fab files, only if every check and sign-off holds")
    add("diff", cmd_diff, "electrical changes since a git revision", (["--rev"], {"default": "HEAD"}))
    p = sub.add_parser("pins", help="C header of one chip's nets")
    p.add_argument("ref")
    p.add_argument("project", nargs="?", default=".")
    p.set_defaults(fn=cmd_pins)
    args = ap.parse_args(argv)
    try:
        return args.fn(args)
    except GateError as e:
        print(f"pcbgate could not run: {e}", file=sys.stderr)
        return 2
