#!/usr/bin/env python3
"""Self-test for the vst-forge starter template: proves its tests can fail.

    python scripts/vst_selftest.py                                   # stage 1 only
    python scripts/vst_selftest.py --project P --build-dir P/build   # stage 1 + 2

  1. Engine (no JUCE, seconds): plants each ENGINE_BUGS entry with tools/plant_bug.py,
     which compiles Tests/EngineTests.cpp against a scratch copy, and requires a FAIL
     line naming the expected check. A comment-only change must come back NOT CAUGHT,
     so the tool is proven able to say no. Needs a C++17 compiler.
  2. Processor (needs a configured build of a project made with new_plugin.py, e.g.
     the CI build job's): patches each PROC_BUGS entry into the project's Source,
     rebuilds only the ProcessorTests target, requires it to exit non-zero with a
     FAIL line naming the expected check, then restores the file. Finally the
     restored project must rebuild and pass again. Skipped without --build-dir.
Exit 1 on any failure.
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "plugins" / "vst-forge" / "skills" / "vst-forge"
TEMPLATE = SKILL / "templates" / "juce-starter"
PY = sys.executable

# (label, file, find, replace, text that must appear in a FAIL line)
ENGINE_BUGS = [
    ("no filter prewarp", "Source/Engine.h",
     "std::tan (pi * std::exp2 (logFcS) / sr)", "(pi * std::exp2 (logFcS) / sr)", "prewarp"),
    ("no output glide", "Source/Engine.h",
     "gainS = gainT + (gainS - gainT) * glide;", "gainS = gainT;", "no zipper"),
    ("drive not bounded", "Source/Engine.h",
     "x = std::tanh (driveS * x) * comp;", "x = driveS * x;", "bounded"),
    ("output smoother never lands", "Source/Engine.h",
     "if (std::abs (gainS - gainT) < 1e-9) gainS = gainT;", "if (std::abs (gainS - gainT) < 0.0) gainS = gainT;", "snap"),
    ("NaN at high drive", "Source/Engine.h",
     "*io[c] = y * gainS;", "*io[c] = driveS > 10.0 ? std::nan (\"\") : y * gainS;", "finite"),
]
HARMLESS = ("comment-only change", "Source/Engine.h", "// TPT one-pole lowpass", "// lowpass")

# Search texts avoid class names, so they hold after new_plugin.py renames ToneDrive.
# "\n" is converted to the file's own line ending (a Windows checkout may be CRLF).
PROC_BUGS = [
    ("Output never read during playback", "Source/PluginProcessor.cpp",
     "engine.setOutputDb (pOutput->load());\n\n    auto main", "\n\n    auto main", "parameter 'output' moves"),
    ("Drive read only in prepareToPlay", "Source/PluginProcessor.cpp",
     "engine.setDriveDb (pDrive->load());\n    engine.setOutputDb (pOutput->load());\n\n",
     "engine.setOutputDb (pOutput->load());\n\n", "parameter 'drive' moves"),
    ("bypass switches hard (no ramp)", "Source/PluginProcessor.cpp",
     "bypassStep = (float) (1.0 / (0.005 * sampleRate));", "bypassStep = 1.0f;", "click-free"),
    ("saved state never restored", "Source/PluginProcessor.cpp",
     "apvts.replaceState (juce::ValueTree::fromXml (*xml));", "juce::ignoreUnused (xml);", "state round-trip"),
    ("quad layout accepted", "Source/PluginProcessor.cpp",
     "return in == out && (in == juce::AudioChannelSet::mono() || in == juce::AudioChannelSet::stereo());",
     "return in == out;", "quad refused"),
]

fails = 0


def check(name, ok, detail=""):
    global fails
    print("%s: %s%s" % ("PASS" if ok else "FAIL", name, ("\n  " + detail.strip().replace("\n", "\n  ")) if detail and not ok else ""))
    fails += not ok


def run(args, **kw):
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800, **kw)


def engine_stage():
    for label, f, find, repl, expect in ENGINE_BUGS:
        r = run([PY, str(SKILL / "tools" / "plant_bug.py"), str(TEMPLATE), "--file", f,
                 "--find", find, "--replace", repl, "--label", label])
        caught = [l for l in r.stdout.splitlines() if "caught by" in l]
        check("engine bug caught: " + label, r.returncode == 0 and any(expect in l for l in caught),
              r.stdout[-600:] + r.stderr[-400:])
    label, f, find, repl = HARMLESS
    r = run([PY, str(SKILL / "tools" / "plant_bug.py"), str(TEMPLATE), "--file", f,
             "--find", find, "--replace", repl, "--label", label])
    check("harmless change reported NOT CAUGHT", r.returncode == 1 and "NOT CAUGHT" in r.stdout, r.stdout[-400:] + r.stderr[-400:])


def proc_exe(build: Path):
    name = "ProcessorTests.exe" if os.name == "nt" else "ProcessorTests"
    hits = [p for p in glob.glob(str(build / "**" / "ProcessorTests_artefacts" / "**" / name), recursive=True)
            if os.path.isfile(p) and os.access(p, os.X_OK)]
    return hits[0] if hits else None


def build_and_test(cmake, build: Path):
    b = run([cmake, "--build", str(build), "--config", "Release", "--target", "ProcessorTests"])
    if b.returncode != 0:
        return None, (b.stdout + b.stderr)[-1500:]
    exe = proc_exe(build)
    if not exe:
        return None, "ProcessorTests executable not found under " + str(build)
    return run([exe]), ""


def proc_stage(project: Path, build: Path, cmake: str):
    r, err = build_and_test(cmake, build)
    check("untouched project: ProcessorTests build and pass",
          r is not None and r.returncode == 0 and "PROCESSOR TESTS: OK" in r.stdout, err or (r.stdout[-800:] if r else ""))
    if r is None or r.returncode != 0:
        return
    for label, f, find, repl, expect in PROC_BUGS:
        path = project / f
        raw = path.read_bytes()
        text = raw.decode("utf-8")
        eol = "\r\n" if "\r\n" in text else "\n"
        fnd, rep = find.replace("\n", eol), repl.replace("\n", eol)
        if text.count(fnd) != 1:
            check("processor bug applies: " + label, False, "find text occurs %d times in %s" % (text.count(fnd), f))
            continue
        try:
            path.write_bytes(text.replace(fnd, rep).encode("utf-8"))
            r, err = build_and_test(cmake, build)
            red = [l for l in (r.stdout.splitlines() if r else []) if l.startswith("FAIL")]
            check("processor bug caught: " + label, r is not None and r.returncode != 0 and any(expect in l for l in red),
                  err or "\n".join(red) or (r.stdout[-600:] if r else ""))
        finally:
            path.write_bytes(raw)
    r, err = build_and_test(cmake, build)
    check("restored project: ProcessorTests build and pass again",
          r is not None and r.returncode == 0 and "PROCESSOR TESTS: OK" in r.stdout, err or (r.stdout[-800:] if r else ""))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", help="a project made with new_plugin.py (its Source is patched and restored)")
    ap.add_argument("--build-dir", help="that project's configured CMake build folder")
    ap.add_argument("--cmake", default=shutil.which("cmake") or "cmake", help="cmake executable")
    ap.add_argument("--skip-engine", action="store_true", help="run stage 2 only")
    a = ap.parse_args()
    if not a.skip_engine:
        engine_stage()
    if a.build_dir:
        project = Path(a.project or Path(a.build_dir).parent).resolve()
        proc_stage(project, Path(a.build_dir).resolve(), a.cmake)
    else:
        print("SKIP: processor stage (give --build-dir of a configured project)")
    print("VST SELFTEST: " + ("FAIL (%d)" % fails if fails else "OK"))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
