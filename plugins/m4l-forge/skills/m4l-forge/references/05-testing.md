# Testing and debugging: making "done" true

A test is worth keeping only if it can go **red** on a real bug and stays green through a refactor that changes nothing audible.

## Expected values come from an independent source

Never compute the expected value with the formula under test (it passes by construction). Strongest first:

1. A measurement of the output against a physical or textbook fact (−3.01 dB at fc, 6 dB/oct per pole, RT60 by Schroeder integration, an impulse at exactly N samples).
2. A second implementation by a different method or language (closed form vs iterative, JS vs Python, high-precision maths).
3. A hand-worked literal with the working in a comment (`# 10*log10(5) = 6.9897`).
4. A published table or file, cited.

Tag numbers that were *chosen* as `PROPOSAL` so a test never treats a choice as a fact.

## Prove every check can fail (plant a bug)

Break the code on purpose, watch the check go red, restore. A check that stays green under its planted bug is fixed or deleted. Two real catches from building this template (the template's twin carries a zipper, mono, first-sample and finite-output check as worked examples; copy their shape):

- A −3 dB-at-1 kHz check could not see a missing filter prewarp (0.006 dB off). A second check at 10 kHz could (0.75 dB off).
- A "no zipper" check switched gain at a sine zero crossing, so a deleted smoother stayed green. Switching at a sine peak made it red.

`tools/plant_bug.py` does it safely: it copies the project to a temp folder, applies one exact replacement, regenerates, runs the audit and the twin, and lists the checks that went red. Your source is never touched.

```bash
# a DSP bug goes in the twin, because the twin is what the measured checks run
python <skill-dir>/tools/plant_bug.py . --file sim_twin.py \
    --find "g = math.tan(math.pi * 2 ** self.lfS / sr)" \
    --replace "g = math.pi * 2 ** self.lfS / sr" --label "no prewarp"

# a structure bug goes in the generator or the genexpr, because the audit reads the built patch
python <skill-dir>/tools/plant_bug.py . --file make_device.py \
    --find '"Output", "Output", "output"' --replace '"Drive", "Output", "output"' --label "duplicate longname"
```

Exit 0 means caught. Exit 1 means every check stayed green: add or sharpen a check. Note beside each check which planted bug it caught.

- **Windows PowerShell strips the inner double quotes** from the second example, and the tool then finds 0 matches. Put the text in files and pass `--find-file` / `--replace-file`, or run the command from Git Bash.
- A DSP change planted in the `.genexpr` can never be caught: the measured checks run the twin. Plant DSP bugs in `sim_twin.py`; plant fence and Param bugs in the `.genexpr`.

### Worked bounds

- **Zipper**: make the jump at a sine peak, and at a moment the control has full effect (a Depth jump while the LFO sits at its neutral point changes nothing and stays green). A sine of peak A at f moves at most `2π·f/fs·A` per sample; allow that at the largest gain the jump reaches, ×1.05. An unsmoothed step shows a jump about the size of the whole level change.
- **Measure only around the move.** Start the measurement after the device has settled. A filter's start-up transient can exceed the bound by itself, and the check then fails on a correct device (the template's own zipper check did this until it skipped the first 0.1 s).
- **Rate into a phase**: a frequency control that feeds a running phase makes no step when unsmoothed, so the step bound cannot see a missing glide. Bound the *bend* instead: the largest change in slope (second difference) across the move, against the largest the smoothed version can make.
- **Bit-transparency**: compare with `==`, not a tolerance, at neutral settings and again after moving a control away and back (catches smoothers that never land exactly). **The wait decides whether this check can fail.** With a 20 ms glide the snap lands a −6 dB move after about 21 time constants (0.41 s); with the snap deleted, float rounding lands it anyway after about 37 (0.73 s). Wait about 25 time constants (0.5 s), not "long enough".
- **Mono stays mono**: feed L == R and assert L == R exactly at several settings. Write mixes so the neutral case is exact (`L·a + R·b` with a = 1, b = 0 at 100 % width), not `M + w·S`, which rounds.
- **Only a literal true passes.** A NaN compares false with everything, so a "worst so far" gate that starts at 0 and replaces on `>` prints PASS on garbage. Assert `math.isfinite` on every output and write bounds as `ok = x <= limit`.

## Anti-patterns

- **Tautological** (you cannot imagine it failing).
- **Unobserved pass**: a loudness check on a switched-off or silent device passes without testing anything. Assert the signal was present first; report silence as INCONCLUSIVE, never PASS.
- **Single-metric judgement**: one score can reward a fault. Add a second measurement that looks where the fault would show.
- **Synthetic-only wins**: ideas that win on test tones often lose on real loops. Confirm on real material before claiming anything.
- **Twin-only wins**: the twin is a model of the device. Re-test anything that matters on the real device in Live.

## The verification ladder

| Rung | Tool | Time | Catches |
|---|---|---|---|
| Sim twin | `python sim_twin.py` | seconds | wrong maths, instability, zipper, rate dependence |
| Static audit | `python audit_device.py` | < 1 s | duplicate longnames, bad cords, layout overflow, gen~ fences, dial/Param mismatch, twin Params drift |
| Label check | `tools/check_labels.py <Device>.amxd` | < 1 s, when a label changed | jargon, code names, invented abbreviations |
| Live load | drop the `.amxd` on a track | 1 min | container errors, gen~ compile failure, missing dependencies |
| Live checklist | below | minutes | automation, save/reopen, clicks, CPU |
| Ears | blind A/B on real audio | the user's time | everything measurements miss |

The first two run after every change, the label check whenever a label changes. The Live rungs need the user's Live: ask before using a set they are working in, batch what you need, and say which rungs have not been run.

### What the twin does not prove

The twin is hand-mirrored from the genexpr. The audit proves the Params match (names, defaults, ranges). It cannot prove the DSP lines match. After a DSP change, re-read both files side by side. Signs of drift in Live: a dial that does nothing (Param name mismatch or failed compile), or a sound that differs from what the twin measured.

### Live load check

1. Drop the `.amxd` on an audio track with a clip playing. Sound passes.
2. Each dial changes the sound in the direction its hover text says.
3. Open the Max window from the device title bar: no red lines. Check Live's `Log.txt` (`00-setup.md`) for errors naming the device.

"Device file broken" on load means the container is wrong (see the format notes in `02-max-for-live.md`). A device that loads but passes audio unchanged or silent means gen~ did not compile: check the fences in `03-gen-codebox.md`.

### Live checklist to hand the user

Give it as numbered clicks with what to listen for:

1. Automate each dial across its full range during playback: no zipper, no clicks, no jumps in level.
2. Step through every menu value: each one selects and sounds.
3. Switch the device on and off under sound: no click.
4. Start and stop the transport several times.
5. Save the set, close Live, reopen: every dial is where it was and the sound is the same.
6. Duplicate the device: the two copies move independently.
7. Set the audio buffer to 64 samples, then try 48 kHz and 96 kHz: the sound is the same and CPU is reasonable.

### Listening tests

Render blind A/B pairs with neutral names, put the answers in `KEY.txt`, and ask the user to pick before opening it. Match loudness first. Ask what they *hear* with fixed options and map words to bug classes: zipper → unsmoothed parameter; click → discontinuity (bypass, retrigger, buffer switch); drift → integrated phase or a sample-rate assumption; harsh → aliasing; muddy → filter Q or curve; pumping → release too fast or detector coupling.

## Diagnose loop (hard bugs, wrong sound, CPU)

1. **Build a red-capable loop first.** One command, seconds, deterministic, that goes red on *this* symptom: a twin check, an offline render and a measurement (RMS at f, NaN count, click detector, null against a reference), an old-vs-new comparison. Only if nothing else works: a structured human loop (numbered click sequence, fixed answer options). If you cannot build a loop, stop and say what you need. Do not theorise first.
2. **Reproduce and minimise** until every remaining element is load-bearing. Confirm it is the user's symptom, not a neighbour.
3. **3 to 5 ranked falsifiable hypotheses** ("if X, then changing Y removes it"). Show them in sound terms; the user often re-ranks from what they heard.
4. **Instrument** one variable at a time; measure at stage boundaries; tag temporary prints `[DEBUG-xxxx]`. For CPU: baseline first, then bisect.
5. **Fix with a regression test** that really reproduces the bug pattern. Fix the generator or the genexpr, never the generated file.
6. **Clean up**: rerun the original loop, remove `[DEBUG-` tags, delete scratch tracks, write down the cause that turned out true.

Intermittent: raise the reproduction rate (loop ×100, vary the buffer size, stress); 50 % is debuggable, 1 % is not yet.
