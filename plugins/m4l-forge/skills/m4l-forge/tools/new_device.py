#!/usr/bin/env python3
"""Create a new Max for Live device project from the template.

    python new_device.py <dest> --name MyDevice [--prefix md] [--no-git]

  - copies templates/m4l (generator, audit, twin, freezer, genexpr) into <dest>
  - renames ToneDrive / tonedrive / TONEDRIVE everywhere, including the .genexpr file
  - sets the dial varname prefix (default: the name's capital letters, lower-cased;
    the first two letters if the name has only one capital)
  - runs `git init` with a .gitignore (skip with --no-git)

The result is still the ToneDrive audio effect under your name. Build it untouched
first, then change the DIALS table, the .genexpr and sim_twin.py together:

    cd <dest> && python make_device.py && python audit_device.py && python sim_twin.py

Parameter longnames are permanent once you release: Live keys automation and saved
sets by them. The device name and the varname prefix can change freely before that.
"""
import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "m4l"
FILES = ["make_device.py", "audit_device.py", "sim_twin.py", "maxcheck.py", "freeze-amxd.mjs", "tonedrive.genexpr"]


def fail(msg: str) -> None:
    sys.exit("error: " + msg)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dest", help="new project folder (must be empty or not exist)")
    ap.add_argument("--name", required=True, help="device name, PascalCase, e.g. WarmTape")
    ap.add_argument("--prefix", help="dial varname prefix, 2-6 lower-case letters (default: from the name)")
    ap.add_argument("--no-git", action="store_true", help="do not run git init")
    a = ap.parse_args()

    if not re.fullmatch(r"[A-Z][A-Za-z0-9]{1,30}", a.name):
        fail("--name must be PascalCase letters/digits, starting with an upper-case letter")
    if a.name.lower() == "tonedrive":
        fail("--name must differ from the template's own name")
    prefix = a.prefix or "".join(c for c in a.name if c.isupper()).lower()
    if len(prefix) < 2:
        prefix = a.name[:2].lower()
    if not re.fullmatch(r"[a-z]{2,6}", prefix):
        fail("--prefix must be 2-6 lower-case letters")

    dest = Path(a.dest).resolve()
    if dest.exists() and any(dest.iterdir()):
        fail(f"{dest} exists and is not empty")
    dest.mkdir(parents=True, exist_ok=True)

    for fname in FILES:
        text = (TEMPLATE / fname).read_text(encoding="utf-8")
        text = (text.replace("ToneDrive", a.name)
                    .replace("tonedrive", a.name.lower())
                    .replace("TONEDRIVE", a.name.upper()))
        if fname == "make_device.py":
            n = text.count('("td_')
            if n == 0:
                fail("template make_device.py has no td_ dial varnames; the template changed")
            text = text.replace('("td_', f'("{prefix}_')
        out = dest / fname.replace("tonedrive", a.name.lower())
        out.write_text(text, encoding="utf-8", newline="\n")

    left = [p.name for p in dest.iterdir() if p.is_file()
            and "tonedrive" in (p.name + p.read_text(encoding="utf-8")).lower()]
    if left:
        fail(f"rename incomplete in: {left}")

    (dest / ".gitignore").write_text("__pycache__/\n*.pyc\n", encoding="utf-8", newline="\n")
    if not a.no_git and shutil.which("git"):
        subprocess.run(["git", "init", "-q"], cwd=dest, check=False)
        print("git repository initialised. Commit before each big change.")

    print(f"created {dest}")
    print(f"  device {a.name}, audio effect, dial varnames {prefix}_*")
    print("  next: python make_device.py && python audit_device.py && python sim_twin.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
