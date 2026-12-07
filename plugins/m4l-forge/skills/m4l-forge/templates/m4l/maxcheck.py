#!/usr/bin/env python3
"""maxcheck.py - the real-Max rung: compile the BUILT gen~ in Max and compare it with the twin.

    python maxcheck.py            one run (about 30 s)
    python maxcheck.py --runs 3   three fresh Max launches: the cold-start check

Why this rung exists. Everything before it (generator, audit, sim twin) runs without Max, so:
  - a genexpr that only Max refuses (an undeclared name, a type Max rejects) passes them all;
  - the twin is a hand-written copy of the genexpr, so a gen~ line that drifts from the twin
    passes them all too;
  - some gen~ faults fail only the FIRST compile of a Max session (a "cold start"): a device
    that is silent on the first load and fine after a reload.
This script opens Max with no audio device (NonRealTime driver: silent, faster than real time),
runs the gen~ code taken from the built <NAME>.maxpat (what ships, not the source file) on
recorded noise for each scenario below, records input and output, then runs sim_twin.Twin on the
SAME recorded input and requires the two outputs to match. Each --runs launch is a fresh Max,
so each one is a cold compile.

What it does not prove: that the device loads in Live, that the dials reach gen~ (Live's own
rung), or anything about sample rates or vector sizes other than the ones it sets.

Needs Max: Live Suite's bundled Max or standalone Max 9. Set MAX_EXE to the Max executable if it
is not found. Tested on Windows with Live 12 Suite; the macOS paths are untested.
Live may stay open (Live hosts its Max inside Live, not as a separate Max process), but no other
Max may run: a second Max hands the test patch to the first one and the takes come back empty.
Exit 0 = OK, 1 = FAIL, 2 = INCONCLUSIVE (Max missing, busy, or no usable take).
"""
import argparse
import contextlib
import glob
import hashlib
import io
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import time
import warnings

import numpy as np
from scipy.io import wavfile

# Max's writewave header claims 24 bytes more than it writes; the samples are all there.
warnings.filterwarnings("ignore", message="Reached EOF prematurely")

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = re.search(r'^NAME = "(\w+)"', open(os.path.join(HERE, "make_device.py"), encoding="utf-8").read(), re.M).group(1)


def load_twin():
    """Twin from sim_twin.py. The file runs its checks and exits when executed, so run it in its
    own namespace, keep the class, and undo the NaN watcher it wraps around tick()."""
    ns = {"__name__": "sim_twin_for_maxcheck"}
    src = open(os.path.join(HERE, "sim_twin.py"), encoding="utf-8").read()
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            exec(compile(src, "sim_twin.py", "exec"), ns)
        except SystemExit:
            pass
    tw = ns["Twin"]
    if "_tick" in ns:
        tw.tick = ns["_tick"]
    return tw
SR = 44100                             # Max's own default; sent explicitly (Max keeps the last "dsp sr" across launches)
LIMIT_DB = -60.0                       # Max vs twin residual, dB re the output (float32 takes sit near -140 dB)
SECONDS = 4.0                          # recorded per scenario
APPV = {"major": 8, "minor": 6, "revision": 2, "architecture": "x64", "modernui": 1}

# name -> gen~ Param values. Each scenario is its own gen~ in one patch. Change these with the device:
# at least defaults, one setting per audible control far from its default, and the extremes.
SCENARIOS = {
    "defaults": {},
    "dark_driven": {"tone": 1000, "drive": 12, "output": -6},
    "open_hot": {"tone": 20000, "drive": 24, "output": 12},
    "low_quiet": {"tone": 60, "drive": 6, "output": -24},
}


# ---------------------------------------------------------------- finding and running Max
def find_max():
    if os.environ.get("MAX_EXE"):
        return os.environ["MAX_EXE"] if os.path.exists(os.environ["MAX_EXE"]) else None
    if platform.system() == "Windows":
        pats = [r"C:\ProgramData\Ableton\Live 1*\Resources\Max\Max.exe",
                r"C:\Program Files\Ableton\Live 1*\Resources\Max\Max.exe",
                r"C:\Program Files\Cycling '74\Max 9\Max.exe"]
    else:
        pats = ["/Applications/Ableton Live 1*.app/Contents/App-Resources/Max/Max.app/Contents/MacOS/Max",
                "/Applications/Max.app/Contents/MacOS/Max"]
    for p in pats:
        hits = sorted(glob.glob(p))
        if hits:
            return hits[-1]
    return None


def max_pids():
    if platform.system() == "Windows":
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Max.exe", "/FO", "CSV", "/NH"],
                             capture_output=True, text=True).stdout
        return {int(l.split('","')[1]) for l in out.splitlines() if l.startswith('"Max.exe"')}
    out = subprocess.run(["pgrep", "-x", "Max"], capture_output=True, text=True).stdout
    return {int(p) for p in out.split()}


def wait_no_max(limit):
    t0 = time.time()
    while max_pids():
        if time.time() - t0 > limit:
            return False
        time.sleep(2.0)
    return True


def recovery_dirs():
    roots = [os.environ.get("APPDATA", ""), os.path.join(os.path.expanduser("~"), "AppData", "Roaming"),
             os.path.join(os.path.expanduser("~"), "Library", "Application Support")]
    ds = {os.path.join(r, "Cycling '74", "Max 9", "Crash Recovery") for r in roots if r}
    return [d for d in ds if os.path.isdir(d)]


def harness_only(path):
    """True when every patch a Crash Recovery log would reopen lives in the temp folder (a test
    harness patch). Anything else may be the user's own Max work and is never deleted."""
    try:
        j = json.load(open(path, encoding="utf-8"))
    except Exception:
        return False
    tmp = os.path.normcase(os.path.abspath(tempfile.gettempdir()))
    pats = [v["filepath"] for v in j.values() if isinstance(v, dict) and "filepath" in v]
    return all(os.path.normcase(os.path.abspath(p)).startswith(tmp) for p in pats)


def clear_stale_harness_logs(own_pid=None):
    """Measured trap: a new Max reopens every patch named in Crash Recovery/maxworkspace-<pid>.txt
    of a Max that is no longer running, even one that quit cleanly. A leftover test patch then
    runs again, and its 'max quit' ends the new run before it writes anything. Deletes only logs
    of dead Max processes (or our own, after the run) that name nothing but temp-folder patches."""
    alive = max_pids()
    for d in recovery_dirs():
        for f in os.listdir(d):
            if not (f.startswith("maxworkspace-") and f.endswith(".txt") and f[13:-4].isdigit()):
                continue
            pid = int(f[13:-4])
            if (pid not in alive or pid == own_pid) and harness_only(os.path.join(d, f)):
                try:
                    os.remove(os.path.join(d, f))
                except OSError:
                    pass


def take_seconds(wavs):
    out = []
    for w in wavs:
        if not os.path.exists(w):
            return 0.0
        fs, x = wavfile.read(w)
        nz = np.nonzero(x[:, 0])[0]
        out.append(nz[-1] / fs if len(nz) else 0.0)
    return min(out)


def run_max(exe, patch, done, wavs, timeout=120):
    for f in [done] + wavs:
        if os.path.exists(f):
            os.remove(f)
    if not wait_no_max(180):
        print("maxcheck: another Max is running (pids %s); close it and rerun" % sorted(max_pids()))
        return False
    clear_stale_harness_logs()
    pr = subprocess.Popen([exe, patch])
    try:
        t0 = time.time()
        while not os.path.exists(done) and time.time() - t0 < timeout:
            time.sleep(0.5)
        try:
            pr.wait(timeout=20)                    # the patch sends "max quit" after writing done
        except subprocess.TimeoutExpired:
            pr.kill()
            pr.wait(timeout=10)
        # Max can outlive its launcher and still be writing takes: judge nothing until it is gone
        if not wait_no_max(120):
            print("maxcheck: Max still running 120 s after the take")
            return False
        time.sleep(1.0)
    finally:
        clear_stale_harness_logs(own_pid=pr.pid)
    return True


# ---------------------------------------------------------------- the test patch
def built_gen_patcher():
    """The gen~ subpatcher from the BUILT .maxpat: what ships, not the source file."""
    path = os.path.join(HERE, NAME + ".maxpat")
    pat = json.load(open(path, encoding="utf-8"))
    gens = [b.get("box", b) for b in pat["patcher"]["boxes"]
            if b.get("box", b).get("text", "").split(" ")[0] == "gen~"]
    if len(gens) != 1:
        sys.exit("maxcheck: expected one gen~ in %s, found %d" % (path, len(gens)))
    return gens[0]["patcher"], hashlib.sha1(open(path, "rb").read()).hexdigest()


def build_patch(work, out, gen_patcher):
    boxes, lines = [], []

    def B(i, text, nin, nout, ot, cls="newobj", **kw):
        b = {"id": i, "maxclass": cls, "text": text, "numinlets": nin, "numoutlets": nout,
             "outlettype": ot, "patching_rect": [30 + 190 * (len(boxes) % 6), 30 + 40 * (len(boxes) // 6), 180, 22]}
        b.update(kw)
        boxes.append({"box": b})

    def L(a, ao, b, bi):
        lines.append({"patchline": {"source": [a, ao], "destination": [b, bi]}})

    fwd = lambda p: p.replace("\\", "/")
    done = os.path.join(out, "done.txt")
    ms = int((SECONDS + 0.5) * 1000)
    B("lb", "loadbang", 1, 1, ["bang"])
    B("go", "delay 1500", 2, 1, ["bang"])
    B("tg", "t b b b", 1, 3, ["bang", "bang", "bang"])         # right to left: Params, DSP on, record on
    B("dsp", ";\rdsp setdriver NonRealTime;\rdsp sr %d;\rdsp sigvs 64;\rdsp start" % SR, 2, 1, [""], "message")
    B("nz", "noise~", 1, 1, ["signal"])
    B("amp", "*~ 0.3", 2, 1, ["signal"])
    B("dl", "delay~ 64 15", 2, 1, ["signal"])                    # right = left 15 samples late: a real stereo input
    B("ramp", "phasor~ 0.05", 2, 1, ["signal"])                  # events on AUDIO time (the scheduler runs ahead offline)
    for key, sec in {"w1": SECONDS + 0.2, "fin": SECONDS + 0.7}.items():
        B("c_" + key, ">~ %g" % (sec / 20.0), 2, 1, ["signal"])
        B(key, "edge~", 1, 2, ["bang", "bang"])
        L("ramp", 0, "c_" + key, 0)
        L("c_" + key, 0, key, 0)
    B("one", "1", 2, 1, [""], "message")
    B("wd", "write %s" % fwd(done), 2, 1, [""], "message")
    B("txt", "text", 1, 3, ["", "bang", ""])
    B("d2", "delay 300", 2, 1, ["bang"])
    B("quit", ";\rmax quit", 2, 1, [""], "message")
    L("lb", 0, "go", 0); L("go", 0, "tg", 0); L("tg", 1, "dsp", 0); L("tg", 0, "one", 0)
    L("nz", 0, "amp", 0); L("amp", 0, "dl", 0)
    L("fin", 0, "wd", 0); L("wd", 0, "txt", 0); L("fin", 0, "d2", 0); L("d2", 0, "quit", 0)
    rt = "%x" % int(time.time() * 1000)                           # per-run buffer names: no clash with any other patch
    for n, prm in SCENARIOS.items():
        g = "g_" + n
        B(g, "gen~", 2, 2, ["signal", "signal"], patcher=gen_patcher)
        msg = ", ".join("%s %s" % kv for kv in prm.items())
        if msg:
            B("pm_" + n, msg, 2, 1, [""], "message")
            L("tg", 2, "pm_" + n, 0); L("pm_" + n, 0, g, 0)
        buf = "mc_%s_%s" % (n, rt)
        B("bf_" + n, "buffer~ %s %d 4" % (buf, ms), 1, 2, ["float", "bang"])
        B("rc_" + n, "record~ %s 4" % buf, 4, 1, ["signal"])
        B("wr_" + n, "samptype float32, writewave %s" % fwd(os.path.join(out, n + ".wav")), 2, 1, [""], "message")
        L("amp", 0, g, 0); L("dl", 0, g, 1)
        L("amp", 0, "rc_" + n, 0); L("dl", 0, "rc_" + n, 1); L(g, 0, "rc_" + n, 2); L(g, 1, "rc_" + n, 3)
        L("one", 0, "rc_" + n, 0)
        L("w1", 0, "wr_" + n, 0); L("wr_" + n, 0, "bf_" + n, 0)
    patch = os.path.join(work, "maxcheck_%s_%s.maxpat" % (NAME, rt))
    with open(patch, "w", encoding="utf-8") as f:
        json.dump({"patcher": {"fileversion": 1, "appversion": APPV, "classnamespace": "box",
                               "rect": [100, 100, 1200, 700], "boxes": boxes, "lines": lines}}, f)
    return patch, done


def twin_run(Twin, x, prm):
    t = Twin(sr=float(SR), **prm)
    y = np.empty_like(x)
    for i in range(len(x)):
        y[i] = t.tick(float(x[i, 0]), float(x[i, 1]))
    return y


def compare(out):
    Twin = load_twin()
    fails = 0
    for n, prm in SCENARIOS.items():
        fs, x = wavfile.read(os.path.join(out, n + ".wav"))
        x = x.astype(float) if np.issubdtype(x.dtype, np.floating) else x.astype(float) / 32768.0
        nz = np.nonzero(x[:, 0])[0]
        x = x[:nz[-1] + 1]
        y = twin_run(Twin, x[:, :2], prm)
        seg = slice(SR // 2, len(x) - 1000)                       # skip the first half second (record~ start alignment)
        m = x[seg, 2:4]
        rms = float(np.std(m))
        err = 20 * np.log10(np.std(y[seg] - m) / max(rms, 1e-12))
        good = bool(np.isfinite(err)) and err < LIMIT_DB and rms > 1e-4 and bool(np.all(np.isfinite(x[:, 2:4])))
        fails += not good
        why = "" if good else ("  <- gen~ silent: did it compile?" if rms <= 1e-4 else "  <- gen~ and twin differ")
        res = "   silent" if rms <= 1e-4 else "%7.1f dB" % err
        print("%s %-12s Max vs twin %s (limit %.0f), output rms %.4f%s"
              % ("ok  " if good else "FAIL", n, res, LIMIT_DB, rms, why))
    return fails


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=1, help="fresh Max launches; 3 or more = cold-start check")
    a = ap.parse_args()
    subprocess.run([sys.executable, "make_device.py"], cwd=HERE, check=True, stdout=subprocess.DEVNULL)   # test a fresh build
    gen_patcher, sha = built_gen_patcher()
    # Coverage: a control no scenario moves is never compared with the twin, so a dead or wrong
    # control in gen~ would pass. Every Param must sit away from its default in some scenario.
    code = next(b["box"]["code"] for b in gen_patcher["boxes"] if b["box"]["maxclass"] == "codebox")
    params = {m.group(1): float(m.group(2)) for m in
              re.finditer(r"^\s*Param\s+(\w+)\s*\(\s*([-\d.]+)", re.sub(r"//[^\n]*", "", code), re.M)}
    unmoved = [n for n, d in params.items() if not any(n in s and float(s[n]) != d for s in SCENARIOS.values())]
    unknown = sorted({n for s in SCENARIOS.values() for n in s} - set(params))
    if unmoved or unknown:
        if unmoved:
            print("FAIL coverage: no scenario moves %s from its default; add it to SCENARIOS" % ", ".join(unmoved))
        if unknown:
            print("FAIL coverage: SCENARIOS name %s, which the gen~ code does not declare" % ", ".join(unknown))
        print("MAXCHECK: FAIL (coverage)")
        return 1
    exe = find_max()
    if not exe:
        print("maxcheck INCONCLUSIVE: no Max found. Set MAX_EXE to Max.exe (Live Suite: Resources/Max).")
        return 2
    print("maxcheck: %s.maxpat sha1 %s, Max %s, %d Hz, vector 64, %d run(s)" % (NAME, sha[:12], exe, SR, a.runs))
    work = os.path.join(tempfile.gettempdir(), "m4l-maxcheck-" + NAME)
    out = os.path.join(work, "takes")
    os.makedirs(out, exist_ok=True)
    wavs = [os.path.join(out, n + ".wav") for n in SCENARIOS]
    total = 0
    for r in range(1, a.runs + 1):
        print("run %d of %d (fresh Max, cold compile)" % (r, a.runs))
        patch, done = build_patch(work, out, gen_patcher)
        ok = run_max(exe, patch, done, wavs)
        got = take_seconds(wavs) if ok else 0.0
        try:
            os.remove(patch)
        except OSError:
            pass
        if got < SECONDS - 0.5:
            print("maxcheck INCONCLUSIVE: Max gave %.2f s of audio, need %.1f s (offline driver, not the device)"
                  % (got, SECONDS - 0.5))
            return 2
        total += compare(out)
    print("MAXCHECK: " + ("OK" if not total else "FAIL (%d)" % total))
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
