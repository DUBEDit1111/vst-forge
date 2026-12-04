#!/usr/bin/env python3
"""Self-test for the m4l-forge template and tools. No Max or Live needed.

    python scripts/m4l_selftest.py

  1. Scaffolds a device with new_device.py and checks the rename is complete.
  2. Runs the gate on the untouched copy: generator, audit, sim twin, label check.
  3. Rebuilds and checks the .amxd is byte-identical (deterministic output).
  4. Plants each bug below and requires plant_bug.py to report it caught.
  5. Plants a change that alters nothing audible and requires NOT CAUGHT,
     so the tool is proven able to say no.
  6. Freezes the device with Node, if Node is installed.
  7. Checks the files shared with vst-forge are byte-identical in both plugins.
Exit 1 on any failure.
"""
import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "plugins" / "m4l-forge" / "skills" / "m4l-forge"
TOOLS = SKILL / "tools"
PY = sys.executable

# (label, file, find, replace, text that must appear in a "caught by" line)
BUGS = [
    ("no filter prewarp", "sim_twin.py",
     "g = math.tan(math.pi * 2 ** self.lfS / sr)", "g = math.pi * 2 ** self.lfS / sr", "10 kHz"),
    ("output smoother never lands", "sim_twin.py",
     "if abs(self.gS - gT) < 0.000000001:", "if abs(self.gS - gT) < 0:", "unity again"),
    ("drive not bounded", "sim_twin.py",
     "math.tanh(self.drS * x1) * comp, math.tanh(self.drS * x2) * comp", "self.drS * x1, self.drS * x2", "bounded"),
    ("no output glide", "sim_twin.py",
     "self.gS = gT + (self.gS - gT) * glide", "self.gS = gT", "no step above"),
    ("right channel filtered differently", "sim_twin.py",
     "v2 = (x2 - self.z2) * G;", "v2 = (x2 - self.z2) * G * 0.999;", "Mono in stays mono"),
    ("no first-sample snap", "sim_twin.py",
     "if self.started == 0:", "if self.started == 2:", "first sample"),
    ("NaN in the output", "sim_twin.py",
     "return y1 * self.gS, y2 * self.gS", "return y1 * self.gS * float('nan'), y2 * self.gS", "finite number"),
    ("twin Params drift from the genexpr", "sim_twin.py",
     '"drive": (0, 0, 24)', '"drive": (0, 0, 36)', "sim twin PARAMS"),
    ("duplicate longname", "make_device.py",
     '"Output", "Output", "output"', '"Drive", "Output", "output"', "duplicate"),
    ("shortname over 15 characters", "make_device.py",
     '"Tone", "Tone", "tone"', '"Tone", "Tone Of The Filter", "tone"', "shortname"),
    ("dial range differs from the gen Param", "make_device.py",
     "20.0, 20000.0, 8000.0", "20.0, 18000.0, 8000.0", "range"),
    ("dial sends to a Param that does not exist", "make_device.py",
     '"Drive", "Drive", "drive"', '"Drive", "Drive", "drv"', "no such gen~ Param"),
    ("dial falls outside the device", "make_device.py",
     "presentation_rect=[PX0 + i * (PW + PGAP), 30, PW, 48]", "presentation_rect=[PX0 + i * (PW + PGAP), 130, PW, 48]", "outside"),
    ("clamp bound built from samplerate", "GENEXPR",
     "lfC = clamp(tone, 10, 20000);", "lfC = clamp(tone, 10, 0.45 * samplerate);", "not a plain number"),
    ("non-ASCII character in gen code", "GENEXPR",
     "// first sample:", "// first sample ·", "non-ASCII"),
    ("scientific notation in a History initialiser", "GENEXPR",
     "History z1(0);", "History z1(1e-9);", "scientific notation"),
    ("History named after a gen operator", "GENEXPR",
     "History started(0);", "History gate(0);", "gen operator name"),
]
HARMLESS = ("comment-only change", "sim_twin.py", "# one gen~ sample, same order as the codebox", "# one sample")

fails = 0


def check(name, ok, detail=""):
    global fails
    print("%s: %s%s" % ("PASS" if ok else "FAIL", name, ("  " + detail) if detail and not ok else ""))
    fails += not ok


def run(args, cwd=None):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", timeout=900)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="m4l_selftest_") as tmp:
        dev = Path(tmp) / "SelfTest"
        r = run([PY, str(TOOLS / "new_device.py"), str(dev), "--name", "SelfTest", "--no-git"])
        check("new_device.py scaffolds", r.returncode == 0, r.stdout + r.stderr)
        if r.returncode != 0:
            return 1
        left = [p.name for p in dev.iterdir() if "tonedrive" in (p.name + p.read_text(encoding="utf-8")).lower()]
        check("rename is complete", not left, str(left))
        genexpr = "selftest.genexpr"
        check("genexpr file renamed", (dev / genexpr).exists())

        for step, marker in (("make_device.py", "wrote SelfTest.amxd"), ("audit_device.py", "AUDIT OK"), ("sim_twin.py", "SIM TWIN: OK")):
            r = run([PY, step], cwd=dev)
            check("untouched copy: " + step, r.returncode == 0 and marker in r.stdout, (r.stdout + r.stderr)[-400:])
        amxd = dev / "SelfTest.amxd"
        data = amxd.read_bytes()
        check("container starts ampf/aaaa/meta 7/ptch/mx@c",
              data[:4] == b"ampf" and data[8:12] == b"aaaa" and data[12:16] == b"meta"
              and data[20:24] == b"\x07\x00\x00\x00" and data[24:28] == b"ptch" and data[32:36] == b"mx@c")
        first = hashlib.sha256(data).hexdigest()
        run([PY, "make_device.py"], cwd=dev)
        check("rebuild is byte-identical", hashlib.sha256(amxd.read_bytes()).hexdigest() == first)

        r = run([PY, str(TOOLS / "check_labels.py"), str(amxd)])
        check("label check on the built device", r.returncode == 0 and "0 FAIL" in r.stdout, r.stdout[-400:])

        for label, fname, find, repl, expect in BUGS:
            fname = genexpr if fname == "GENEXPR" else fname
            r = run([PY, str(TOOLS / "plant_bug.py"), str(dev), "--file", fname, "--find", find, "--replace", repl, "--label", label])
            caught = [l for l in r.stdout.splitlines() if "caught by" in l]
            check("planted bug caught: " + label, r.returncode == 0 and any(expect in l for l in caught), r.stdout[-500:] + r.stderr[-300:])

        label, fname, find, repl = HARMLESS
        r = run([PY, str(TOOLS / "plant_bug.py"), str(dev), "--file", fname, "--find", find, "--replace", repl, "--label", label])
        check("harmless change reported NOT CAUGHT", r.returncode == 1 and "NOT CAUGHT" in r.stdout, r.stdout[-300:])
        check("project untouched by plant_bug.py", hashlib.sha256(amxd.read_bytes()).hexdigest() == first
              and find in (dev / fname).read_text(encoding="utf-8"))

        ff, rf = Path(tmp) / "find.txt", Path(tmp) / "replace.txt"
        ff.write_text('"Output", "Output", "output"\n', encoding="utf-8")
        rf.write_text('"Drive", "Output", "output"\n', encoding="utf-8")
        r = run([PY, str(TOOLS / "plant_bug.py"), str(dev), "--file", "make_device.py", "--find-file", str(ff), "--replace-file", str(rf)])
        check("plant_bug.py reads --find-file / --replace-file", r.returncode == 0 and "duplicate" in r.stdout, r.stdout[-300:] + r.stderr[-300:])
        r = run([PY, str(TOOLS / "plant_bug.py"), str(dev), "--file", genexpr, "--find", "comp = 1 / sqrt(drS);", "--replace", "comp = 1;"])
        check("DSP bug in the genexpr is reported as uncatchable there", r.returncode == 1 and "could not be" in r.stdout, r.stdout[-300:])

        if shutil.which("node"):
            r = run(["node", "freeze-amxd.mjs", "SelfTest.maxpat", "dist/SelfTest.amxd", "aaaa"], cwd=dev)
            ok = r.returncode == 0 and (dev / "dist" / "SelfTest.amxd").exists()
            check("freeze-amxd.mjs writes a device", ok, r.stdout + r.stderr)
            if ok:
                check("frozen device equals the generated one (no dependencies to embed)",
                      (dev / "dist" / "SelfTest.amxd").read_bytes() == amxd.read_bytes())
        else:
            print("SKIP: node not installed, freeze not tested")

    other = ROOT / "plugins" / "vst-forge" / "skills" / "vst-forge"
    for rel in ("tools/check_labels.py", "references/lexicon.md"):
        check("shared file identical in both plugins: " + rel, (SKILL / rel).read_bytes() == (other / rel).read_bytes())

    print("M4L SELFTEST: " + ("FAIL (%d)" % fails if fails else "OK"))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
