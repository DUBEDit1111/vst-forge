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
  8. With --max only (needs Max: Live Suite's bundled Max or Max 9): runs maxcheck.py on the
     untouched copy and requires OK, then plants each MAX_BUGS entry, which the audit and the
     twin both pass, and requires maxcheck.py to FAIL. CI has no Max, so CI skips this stage.
Exit 1 on any failure.
"""
import argparse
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
    # dead controls: each one passes every other check
    ("dial cord to gen~ cut", "make_device.py",
     "wire(p, 0, gen, 0)", "wire(p, 0, gen, 0) if i else None", "dead control"),
    ("Param declared but unused in the gen code", "GENEXPR",
     "drT = dbtoa(clamp(drive, 0, 36));", "drT = dbtoa(clamp(0, 0, 36));", "never used"),
    ("two dials set one Param", "make_device.py",
     '"Output", "Output", "output"', '"Output", "Output", "drive"', "they fight"),
    ("DSP ignores the Output control", "sim_twin.py",
     "gT = 10 ** (min(max(self.output, -60), 12) / 20)", "gT = 1.0", "moves the output"),
    # Max patch traps (audit rule 8): each one passed every gate on a real device
    ("#0 in a device patcher", "make_device.py", 'box(NAME.upper(), 400, 20,', 'box("s #0_lvl", 600, 400); ' + 'box(NAME.upper(), 400, 20,', "#0"),
    ("dspstate~ beside a latency report", "make_device.py", 'box(NAME.upper(), 400, 20,',
     'box("dspstate~", 600, 400, outs=4); box("latency 64", 600, 440, maxclass="message"); ' + 'box(NAME.upper(), 400, 20,', "dspstate~"),
    ("bare change truncates floats", "make_device.py", 'box(NAME.upper(), 400, 20,', 'box("change", 600, 400, outs=3); ' + 'box(NAME.upper(), 400, 20,', "change 0."),
    ("comma message into line~", "make_device.py", 'box(NAME.upper(), 400, 20,',
     'wire(box("1. 5, 0. 200", 600, 400, maxclass="message"), 0, box("line~", 600, 440, ins=2, outs=2), 0); ' + 'box(NAME.upper(), 400, 20,', "line~"),
    ("live.text parameter", "make_device.py", 'box(NAME.upper(), 400, 20,',
     'box(None, 600, 400, maxclass="live.text", varname="md", parameter_enable=1, annotation="x", '
     'saved_attribute_attributes={"valueof": {"parameter_longname": "Mode", "parameter_shortname": "Mode", '
     '"parameter_modmode": 0, "parameter_type": 2, "parameter_enum": ["Off", "On"], "parameter_mmax": 1}}); ' + 'box(NAME.upper(), 400, 20,', "live.tab"),
    ("meter readout stored, not hidden", "make_device.py", 'box(NAME.upper(), 400, 20,',
     'sn = box("snapshot~ 50", 600, 400, ins=2); wire(gen, 0, sn, 0); wire(sn, 0, box(None, 600, 440, maxclass="live.meter", '
     'varname="gr", parameter_enable=1, annotation="x", saved_attribute_attributes={"valueof": {"parameter_longname": "GR", '
     '"parameter_shortname": "GR", "parameter_modmode": 0, "parameter_invisible": 1}}), 0); ' + 'box(NAME.upper(), 400, 20,', "parameter_invisible 2"),
    ("stored parameter written at load", "make_device.py", 'box(NAME.upper(), 400, 20,',
     'lm = box("set 6.", 600, 440, maxclass="message"); wire(box("loadbang", 600, 400), 0, lm, 0); wire(lm, 0, d, 0); ' + 'box(NAME.upper(), 400, 20,',
     "written at load"),
    ("exponent dial initial pre-curved", "make_device.py",
     '"parameter_initial": [init]', '"parameter_initial": [lo + (hi - lo) * ((init - lo) / (hi - lo)) ** ex]', "exponent"),
    # js traps (audit rule 9)
    ("ES6 in a js file", "make_device.py", 'box(NAME.upper(), 400, 20,',
     'open(os.path.join(HERE, "helper.js"), "w").write("var a = 1;" + chr(10) + "let b = 2;" + chr(10)); box("js helper.js", 600, 400); ' + 'box(NAME.upper(), 400, 20,', "not ES5"),
    ("js file missing beside the device", "make_device.py", 'box(NAME.upper(), 400, 20,', 'box("js nowhere.js", 600, 400); ' + 'box(NAME.upper(), 400, 20,', "not found beside"),
    # gen~ code traps (audit rule 10): the offline twin passes every one
    ("literal above int32 in gen code", "GENEXPR", "x1 = in1;", "x1 = (abs(in1) < 10000000000) ? in1 : 0;", "int32"),
    ("scientific notation in a gen expression", "GENEXPR", "x2 = in2;", "x2 = (abs(in2) < 1e30) ? in2 : 0;", "scientific notation"),
    ("value from a for loop read after it", "GENEXPR", "out1 = y1 * gS;",
     "for (k = 0; k < 2; k += 1) { lk = k; } out1 = y1 * gS + lk * 0;", "for loop"),
    ("top-level ?: on Params only", "GENEXPR", "drT = dbtoa(clamp(drive, 0, 36));",
     "drT = drive > 0 ? dbtoa(clamp(drive, 0, 36)) : 1;", "?:"),
    ("function defined after statements", "GENEXPR", "glide = exp(", "sq(a) { return a * a; } glide = exp(", "function definitions"),
]
# Bugs only the real-Max rung can see: the audit and the twin pass both (checked below).
# (label, find, replace in the genexpr, text that must appear in maxcheck's output)
MAX_BUGS = [
    ("gen~ DSP drifts from the twin", "G = g / (1 + g);", "G = g / (1 + 1.01 * g);", "gen~ and twin differ"),
    ("gen~ code Max refuses to compile", "out2 = y2 * gS;", "out2 = y2 * gSx;", "gen~ silent"),
]
HARMLESS = ("comment-only change", "sim_twin.py", "# one gen~ sample, same order as the codebox", "# one sample")

fails = 0


def check(name, ok, detail=""):
    global fails
    print("%s: %s%s" % ("PASS" if ok else "FAIL", name, ("  " + detail) if detail and not ok else ""))
    fails += not ok


def run(args, cwd=None):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", timeout=900)


def max_stage(dev: Path, genexpr: str) -> None:
    r = run([PY, "maxcheck.py"], cwd=dev)
    print(r.stdout.rstrip())
    if r.returncode == 2:
        check("maxcheck.py ran (Max found, usable take)", False, (r.stdout + r.stderr)[-400:])
        return
    check("untouched copy: maxcheck.py", r.returncode == 0 and "MAXCHECK: OK" in r.stdout, (r.stdout + r.stderr)[-600:])
    src = (dev / genexpr).read_text(encoding="utf-8")
    for label, find, repl, expect in MAX_BUGS:
        if src.count(find) != 1:
            check("planted Max bug applies: " + label, False, "find text not found once")
            continue
        (dev / genexpr).write_text(src.replace(find, repl), encoding="utf-8", newline="\n")
        try:
            gate = [run([PY, s], cwd=dev) for s in ("make_device.py", "audit_device.py", "sim_twin.py")]
            check("offline gate passes (only Max can see it): " + label, all(g.returncode == 0 for g in gate))
            r = run([PY, "maxcheck.py"], cwd=dev)
            check("planted Max bug caught by maxcheck.py: " + label, r.returncode == 1 and expect in r.stdout,
                  (r.stdout + r.stderr)[-600:])
        finally:
            (dev / genexpr).write_text(src, encoding="utf-8", newline="\n")
            run([PY, "make_device.py"], cwd=dev)


def main() -> int:
    ap = argparse.ArgumentParser(description="m4l-forge self-test")
    ap.add_argument("--max", action="store_true", help="also run the real-Max rung (needs Max; about 2 minutes)")
    a = ap.parse_args()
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

        # a warning, not a fail: it must print WARN and leave the audit green
        src = (dev / genexpr).read_text(encoding="utf-8")
        (dev / genexpr).write_text(src.replace("comp = 1 / sqrt(drS);", "comp = 1 / sqrt(drS); " + "tt = 0; " * 20),
                                   encoding="utf-8", newline="\n")
        run([PY, "make_device.py"], cwd=dev)
        r = run([PY, "audit_device.py"], cwd=dev)
        check("long reassignment chain: audit warns and stays green",
              r.returncode == 0 and "WARN gen~ local 'tt' is assigned 20 times" in r.stdout, r.stdout[-400:])
        (dev / genexpr).write_text(src, encoding="utf-8", newline="\n")
        run([PY, "make_device.py"], cwd=dev)

        # live.thisdevice cords fired in generated devices in Live 12.4 (measured 2026-12-06): WARN, not fail
        mk = (dev / "make_device.py").read_text(encoding="utf-8")
        (dev / "make_device.py").write_text(mk.replace('box(NAME.upper(), 400, 20,',
            'wire(box("live.thisdevice", 600, 400, outs=3), 0, box("print td", 600, 440, outs=0), 0); box(NAME.upper(), 400, 20,', 1),
            encoding="utf-8", newline="\n")
        run([PY, "make_device.py"], cwd=dev)
        r = run([PY, "audit_device.py"], cwd=dev)
        check("cord from live.thisdevice: audit warns and stays green",
              r.returncode == 0 and "WARN cord from live.thisdevice" in r.stdout, r.stdout[-400:])
        (dev / "make_device.py").write_text(mk, encoding="utf-8", newline="\n")
        run([PY, "make_device.py"], cwd=dev)

        if shutil.which("node"):
            r = run(["node", "freeze-amxd.mjs", "SelfTest.maxpat", "dist/SelfTest.amxd", "aaaa"], cwd=dev)
            ok = r.returncode == 0 and (dev / "dist" / "SelfTest.amxd").exists()
            check("freeze-amxd.mjs writes a device", ok, r.stdout + r.stderr)
            if ok:
                check("frozen device equals the generated one (no dependencies to embed)",
                      (dev / "dist" / "SelfTest.amxd").read_bytes() == amxd.read_bytes())
        else:
            print("SKIP: node not installed, freeze not tested")

        if a.max:
            max_stage(dev, genexpr)
        else:
            print("SKIP: real-Max rung (run with --max where Max is installed)")

    other = ROOT / "plugins" / "vst-forge" / "skills" / "vst-forge"
    for rel in ("tools/check_labels.py", "references/lexicon.md"):
        check("shared file identical in both plugins: " + rel, (SKILL / rel).read_bytes() == (other / rel).read_bytes())

    print("M4L SELFTEST: " + ("FAIL (%d)" % fails if fails else "OK"))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
