# gen~ / GenExpr codebox

gen~ is a language of time: the codebox runs once per sample. Think in ramps and feedback loops.

## Language

- Locals reset every sample. Only `History name(init);` (top scope) carries state between samples. `Delay d(192000);` (literal size, enough for 192 kHz), `Data` fixed size, `Buffer b("name")` references a `buffer~`.
- `Param name(default, min=, max=);` is set by a `name value` message to the gen~ **left inlet**. Params add no inlets. `in1..N` / `out1..N` are signals.
- Delay: `.read(samps, interp="cubic")` and `.write(x)`; read before write for feedback.
- `sample(b, phase01, ch)`, `peek`, `poke`. User functions are inlined (no recursion). Braces on every `if`.
- Operators: abs sign floor ceil round fract min max clamp scale wrap fold mod pow sqrt exp exp2 log log2 sin cos tan tanh atan2 mtof ftom dbtoa atodb mstosamps sampstoms phasor cycle noise train triangle latch change delta sah accum counter dcblock slide mix smoothstep interp peek poke sample fixdenorm fixnan; constants `samplerate`, `vectorsize`, `pi`, `twopi`.
- `exportcode` → C++ usable in JUCE; RNBO uses the same language.

## Fences (1, 2 and 5 silently killed real compiles; 3 is a safe default)

1. ASCII only, comments included (no `·`, `−`, `π`, `χ`).
2. No scientific notation in History initialisers (`History h(1e-9)` breaks; write `0.000000001`).
3. No Param or History named after an operator or keyword (`rate`, `fract`, `fold`, `gate`, `delay`, `data`, `mix`, `phasor`…). The obvious name for a dial is often taken: a Rate dial cannot drive `Param rate`. Add a prefix or suffix (`ratehz`, `foldtime`, `held`). `GEN_OPS` in `audit_device.py` is the full list, and the audit fails on any of them. Measured 2026-12-06 in Live 12.4.16: Params named mix, gate, fract, fold, delay and rate compiled and worked, so this is a free safe default, not a proven silence bug (Histories and older Max untested).
4. A Param sees only the last message per audio block (filter note messages upstream).
5. `clamp()` / `clip()` bounds must be plain numbers. `clamp(fc, 10, 0.45 * samplerate)` makes gen~ build a hidden `max(lo, hi)` that the per-sample code sometimes cannot see: `undeclared identifier 'max_NN'` and a silent device. It is intermittent (measured 0/6 compiles in one device, and a clean load in another), so a good load proves nothing. Write `x = clamp(fc, 10, 20000); if (x > 0.45 * samplerate) { x = 0.45 * samplerate; }`. The audit fails on any non-numeric bound.

## Rules

- Smooth every audible Param: `h = t + (h - t) * exp(-1 / (0.02 * samplerate));` Snap the smoothers to their targets on the first sample (`History started(0)`) so a restored preset never fades in, and **snap each smoother onto its target once within 1e-9**, so neutral settings (0 dB, 100 % width, Drive 0) are bit-exact again after any automation move.
- Clamp anything going into `tan`, `log`, division, `sqrt`. Keep cutoffs below 0.45 × samplerate (with an `if`, fence 5).
- `fixdenorm()` on every feedback output. Separate History per channel.
- Derive every coefficient from `samplerate`; constants in seconds and Hz.
- Comment in audio terms. Keep a line-for-line twin (Python or JS) for testing.
- Renaming a Param (fence 3) changes the message the patch must send, so the dial goes dead until its `prepend` matches. Change the `prepend` in the generator's dial list in the same pass and regenerate. If only the codebox was supplied, say in the report that the dial's message must match the new name, ask where the project lives, and make the change there; do not hand the user Max-editor steps. The dial's Live longname stays as it was, so saved sets and automation keep working.
- When a codebox was silent, name every fence it broke in the report, including ones removed in passing. An unnamed cause comes back in the next device.

## Snippets

SVF (Cytomic TPT, stable under audio-rate modulation):
```
g = tan(pi * fc / samplerate); k = 1 / Q;
a1 = 1 / (1 + g * (g + k)); a2 = g * a1; a3 = g * a2;
v3 = x - ic2; v1 = a1 * ic1 + a2 * v3; v2 = ic2 + a2 * ic1 + a3 * v3;
ic1 = 2 * v1 - ic1; ic2 = 2 * v2 - ic2;
lp = v2; bp = v1; hp = x - k * v1 - v2;   // notch = hp + lp; allpass = hp - k * bp + lp
```

One-pole TPT lowpass (prewarped, exact -3.01 dB at fc):
```
g = tan(pi * fc / samplerate); G = g / (1 + g);
v = (x - z) * G; y = v + z; z = fixdenorm(y + v);
```

PolyBLEP saw:
```
dt = freq / samplerate; t = phase; phase = wrap(phase + dt, 0, 1);
b = 0;
if (t < dt) { u = t / dt; b = u + u - u * u - 1; }
else if (t > 1 - dt) { u = (t - 1) / dt; b = u * u + u + u + 1; }
saw = 2 * t - 1 - b;
```

Envelope: stage in a History; coefficients `exp(-1 / (time * samplerate))`; attack chases a 1.3 target for a snappy curve; retrigger from the current level (never from zero).

Phasor-first design: derive LFOs, envelopes, grains, sequencers and clocks from ramps (`phasor`, `wrap`, `latch`, `sah`, `delta`, `change`), with frequency decoupled from phase so anything can be retimed, reversed or synced. For tempo sync in Live, take phase from `plugphasor~` or song position rather than integrating a frequency (no drift).

## gen~ ↔ JUCE port

Keep the DSP in a header-only C++ engine with the same structure as the codebox (prepare/reset/setters/processSample). Rule: change the algorithm in the reference (Python or the twin) first, regenerate expected values, then port, then diff. Careful ports match their Python references to about 1e-13. The `vst-forge` plugin in this marketplace holds the JUCE side.
