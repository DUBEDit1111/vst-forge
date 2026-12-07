"""
sim_twin.py - a line-for-line Python twin of tonedrive.genexpr, plus measured checks.

    python sim_twin.py

gen~ cannot be run outside Max, so the twin is how the DSP gets tested in seconds:
any DSP change goes into the .genexpr AND here, line for line. The checks use
independent expected values (textbook facts measured on the output), never the
formula under test. The same numbers are asserted on the C++ engine of
the vst-forge starter template, so a VST3 port can be diffed against this twin.
"""
import math, sys

SR = 48000.0
# Must equal the genexpr Params exactly (name: default, min, max); audit_device.py checks.
PARAMS = {"tone": (8000, 20, 20000), "drive": (0, 0, 24), "output": (0, -24, 12)}


class Twin:
    def __init__(self, tone=PARAMS["tone"][0], drive=PARAMS["drive"][0], output=PARAMS["output"][0], sr=SR):
        self.sr, self.tone, self.drive, self.output = sr, tone, drive, output
        self.lfS, self.drS, self.gS, self.z1, self.z2, self.started = 0.0, 1.0, 1.0, 0.0, 0.0, 0

    def tick(self, in1, in2):                      # one gen~ sample, same order as the codebox
        sr = self.sr
        glide = math.exp(-1 / (0.02 * sr))
        lfC = min(max(self.tone, 10), 20000)
        if lfC > 0.45 * sr:
            lfC = 0.45 * sr
        lfT = math.log2(lfC)
        drT = 10 ** (min(max(self.drive, 0), 36) / 20)
        gT = 10 ** (min(max(self.output, -60), 12) / 20)
        if self.started == 0:
            self.lfS, self.drS, self.gS, self.started = lfT, drT, gT, 1
        self.lfS = lfT + (self.lfS - lfT) * glide
        self.drS = drT + (self.drS - drT) * glide
        self.gS = gT + (self.gS - gT) * glide
        if abs(self.lfS - lfT) < 0.000000001:
            self.lfS = lfT
        if abs(self.drS - drT) < 0.000000001:
            self.drS = drT
        if abs(self.gS - gT) < 0.000000001:
            self.gS = gT
        g = math.tan(math.pi * 2 ** self.lfS / sr)
        G = g / (1 + g)
        comp = 1 / math.sqrt(self.drS)
        x1, x2 = in1, in2
        if self.drS > 1:
            x1, x2 = math.tanh(self.drS * x1) * comp, math.tanh(self.drS * x2) * comp
        # fixdenorm() in the genexpr is a no-op for Python floats at these levels
        v1 = (x1 - self.z1) * G; y1 = v1 + self.z1; self.z1 = y1 + v1
        v2 = (x2 - self.z2) * G; y2 = v2 + self.z2; self.z2 = y2 + v2
        return y1 * self.gS, y2 * self.gS


# Watch every sample the checks produce: a NaN compares false with everything, so
# without this a broken twin can print PASS on garbage.
all_finite = True
_tick = Twin.tick
def _watched(self, in1, in2):
    global all_finite
    y = _tick(self, in1, in2)
    if not (math.isfinite(y[0]) and math.isfinite(y[1])):
        all_finite = False
    return y
Twin.tick = _watched


def gain_db(tone, f, **kw):
    t = Twin(tone=tone, **kw)
    i2 = o2 = 0.0
    for n in range(int(0.75 * SR)):
        x = 0.1 * math.sin(2 * math.pi * f * n / SR)
        y, _ = t.tick(x, x)
        if n >= int(0.25 * SR):
            i2 += x * x; o2 += y * y
    return 10 * math.log10(o2 / i2)


fails = 0
def check(name, ok, got=None):
    global fails
    print("%s: %s%s" % ("PASS" if ok else "FAIL", name, "" if got is None else "  (got %.4f)" % got))
    fails += not ok


g = gain_db(1000, 1000); check("-3.01 dB at fc (10*log10(2))", abs(g + 3.0103) < 0.05, g)
g = gain_db(10000, 10000); check("-3.01 dB at fc = 10 kHz (prewarp holds near Nyquist)", abs(g + 3.0103) < 0.05, g)
g = gain_db(1000, 2000); check("-6.99 dB one octave above (10*log10(5))", abs(g + 6.9897) < 0.1, g)
g = gain_db(20000, 100); check("passband flat at 100 Hz", abs(g) < 0.05, g)
t = Twin(tone=20000, drive=24)
peak = max(abs(t.tick(10 * math.sin(2 * math.pi * 100 * n / SR), 0)[0]) for n in range(int(SR / 4)))
check("Drive bounded <= 1.0 under +20 dB overload", peak <= 1.0, peak)
t = Twin(tone=20000, output=0)
for n in range(4800): t.tick(0.1, 0.1)
t.output = -6.0
for n in range(4800): t.tick(0.1, 0.1)
t.output = 0.0
# Wait 0.5 s = 25 glide time constants, on purpose. The snap lands a -6 dB move after
# about 21 of them; with no snap, float rounding lands it anyway after about 37 (0.73 s).
# A longer wait would stay green with the snap deleted.
for n in range(int(0.5 * SR)): t.tick(0.1, 0.1)
check("Output -6 dB and back: unity again exactly (snap to target)", t.gS == 1.0)   # planted: snap threshold 0

# Zipper: drop Output 12 dB at a sine PEAK (a jump at a zero crossing is invisible).
# A 1 kHz sine of peak 0.5 moves at most 2*pi*1000/48000*0.5 = 0.0654 per sample; x1.05.
t = Twin(tone=20000, output=0)
prev, step = 0.0, 0.0
for n in range(int(0.2 * SR)):
    if n == 4812:                                  # 100.25 cycles in: the sine is at its peak
        t.output = -12.0
    y, _ = t.tick(0.5 * math.sin(2 * math.pi * 1000 * n / SR), 0.0)
    if n >= 4800:                                  # skip the filter's start-up transient: it is not the move under test
        step = max(step, abs(y - prev))
    prev = y
check("Output 0 -> -12 dB at a sine peak: no step above 0.0687", step <= 0.0687, step)   # planted: no output glide

# Mono stays mono: the same signal in both channels must come out identical, exactly.
t = Twin(tone=3000, drive=12)
same = True
for n in range(4800):
    x = 0.5 * math.sin(2 * math.pi * 220 * n / SR)
    a, b = t.tick(x, x)
    same = same and a == b
check("Mono in stays mono: left == right exactly", same)   # planted: right filter gain x 0.999

# A restored setting is there on the first sample: no fade-in when a set loads.
t = Twin(tone=20000, output=-12)
t.tick(0.1, 0.1)
check("Restored Output -12 dB on the first sample (10^(-12/20) = 0.2511886)", abs(t.gS - 0.2511886) < 0.0000001, t.gS)   # planted: started never 0

# Every control moves the output. Wiring a dial proves nothing if the DSP ignores its value:
# for each PARAMS entry, set it to its min and to its max (others at default) and require the
# output on a broadband test signal to differ from the default output by more than -40 dB.
# Generic on purpose: a control added later is covered without writing a new check.
import random
_rng = random.Random(1)
_sig = [(_rng.uniform(-0.3, 0.3), _rng.uniform(-0.3, 0.3)) for _ in range(int(0.1 * SR))]
def _render(**kw):
    t = Twin(**kw)
    return [t.tick(a, b) for a, b in _sig]
_ref = _render()
_ref_e = sum(a * a + b * b for a, b in _ref) / len(_ref)
for _name, (_dflt, _lo, _hi) in PARAMS.items():
    _moves = []
    for _v in (_lo, _hi):
        if _v == _dflt:
            continue
        _y = _render(**{_name: _v})
        _d = sum((a - c) ** 2 + (b - e) ** 2 for (a, b), (c, e) in zip(_y, _ref)) / len(_ref)
        _moves.append(10 * math.log10(max(_d / _ref_e, 1e-30)))
    check("Control '%s' moves the output (min and max vs default, > -40 dB)" % _name,
          bool(_moves) and min(_moves) > -40, min(_moves) if _moves else None)   # planted: Output ignored

check("every output sample was a finite number", all_finite)   # planted: NaN in the return
print("SIM TWIN: " + ("FAIL" if fails else "OK"))
sys.exit(1 if fails else 0)
