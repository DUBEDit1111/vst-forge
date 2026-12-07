#!/usr/bin/env python3
"""Prove a check can fail: plant one bug in a scratch copy of the project,
regenerate the device, run the audit and the sim twin, and report which checks
went red. The real project is never touched.

    # a DSP bug: plant it in the twin (the measured checks run the twin)
    python plant_bug.py <project> --file sim_twin.py \
        --find "g = math.tan(math.pi * 2 ** self.lfS / sr)" \
        --replace "g = math.pi * 2 ** self.lfS / sr" --label "no prewarp"

    # a structure bug: plant it in make_device.py or the .genexpr (the audit reads the built patch)
    python plant_bug.py <project> --file make_device.py \
        --find '"Output", "Output", "output"' --replace '"Drive", "Output", "output"' \
        --label "duplicate longname"

Text with double quotes is mangled by Windows PowerShell before Python sees it.
Put it in files instead:  --find-file find.txt --replace-file replace.txt

Exit 0 when at least one check went red (the bug was caught), 1 when every
check stayed green (your checks cannot see this bug: fix or add a check).
"""
import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

COPY = {".py", ".mjs", ".js", ".genexpr", ".gendsp"}
STEPS = ["make_device.py", "audit_device.py", "sim_twin.py"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", help="device project folder (has make_device.py)")
    ap.add_argument("--file", required=True, help="file to break, relative to the project")
    ap.add_argument("--find", help="exact text to replace (must occur exactly once)")
    ap.add_argument("--replace", help="the broken version")
    ap.add_argument("--find-file", help="read the --find text from this file (safe for quotes)")
    ap.add_argument("--replace-file", help="read the --replace text from this file")
    ap.add_argument("--label", default="planted bug")
    a = ap.parse_args()

    if a.find_file:
        a.find = Path(a.find_file).read_text(encoding="utf-8").rstrip("\r\n")
    if a.replace_file:
        a.replace = Path(a.replace_file).read_text(encoding="utf-8").rstrip("\r\n")
    if a.find is None or a.replace is None:
        sys.exit("error: give --find and --replace, or --find-file and --replace-file")

    proj = Path(a.project).resolve()
    if not (proj / "make_device.py").exists():
        sys.exit(f"error: no make_device.py in {proj}")

    red, crashed = [], []
    with tempfile.TemporaryDirectory(prefix="plant_bug_") as tmp:
        work = Path(tmp)
        for f in proj.iterdir():            # sources only: never the generated .maxpat/.amxd
            if f.is_file() and f.suffix in COPY:
                shutil.copy2(f, work / f.name)
        target = work / a.file
        if not target.exists():
            sys.exit(f"error: {a.file} not found in the project")
        text = target.read_text(encoding="utf-8")
        n = text.count(a.find)
        if n != 1:
            sys.exit(f"error: --find text occurs {n} times in {a.file}; it must occur exactly once.\n"
                     f"  text received: {a.find!r}\n"
                     "  If quotes are missing from it, the shell removed them: use --find-file / --replace-file.")
        target.write_text(text.replace(a.find, a.replace), encoding="utf-8", newline="\n")

        for step in STEPS:
            if not (work / step).exists():
                continue
            r = subprocess.run([sys.executable, step], cwd=work, capture_output=True, text=True, timeout=600)
            fails = [l for l in r.stdout.splitlines() if l.startswith("FAIL")]
            red += [f"{step}: {l}" for l in fails]
            if r.returncode != 0 and not fails:
                last = (r.stderr.strip().splitlines() or r.stdout.strip().splitlines() or ["no output"])[-1]
                crashed.append(f"{step} exited {r.returncode}: {last}")
            if step == "make_device.py" and r.returncode != 0:
                break                       # nothing to audit if the generator itself died

    print(f"== {a.label}: {a.file}")
    for l in red:
        print("  caught by  " + l)
    for l in crashed:
        print("  crashed    " + l)
    if red:
        return 0
    if crashed:
        print("  The bugged copy crashed instead of failing a check. That is not a catch:")
        print("  plant a bug that still runs, so a named check has to see it.")
        return 1
    if a.file.endswith((".genexpr", ".gendsp")):
        print("  NOT CAUGHT offline, and it could not be: the measured checks run sim_twin.py, not the gen code.")
        print("  Only the audit reads the gen code (fences, Params). Plant a DSP bug in sim_twin.py instead,")
        print("  or run maxcheck.py (needs Max): it compiles the gen code in Max and compares it with the twin.")
        return 1
    print("  NOT CAUGHT: every check stayed green. Add or sharpen a check, then re-run.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
