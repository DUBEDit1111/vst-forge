# Workflow: from idea to device

Most wasted time in device projects comes from unclear scope, success criteria that appear after the build, and features creeping in mid-way. This loop prevents that.

## 1. Interview (new device, new major phase, or a pivot)

Skip for bug fixes and small steps inside a project that already has a card. Ask in one or two rounds, offer concrete options with a recommended default, and do not accept "all of them" or "not sure" on questions 3 to 5.

1. **What is nearly finished right now?** Starting something new delays it. Start anyway, park this with a date, or finish one first?
2. **What is it for?** One sentence: who uses it and where (their own tracks, a free download, a product, a video).
3. **What kills it?** The result that would make them drop it ("does not beat the stock Live device", "audible pre-ring on drums").
4. **Audio effect, instrument or MIDI effect?** Decided now, not reopened before v1.
5. **Which ONE option ships first?** Other modes and features go on a dated parking list.
6. **What does it sound like?** A reference they can point to ("like Auto Filter, but gentler at the top"). References beat adjectives.
7. **What tells us it is right?** The oracle: a textbook fact, an expected-number table, a blind A/B, a second implementation.
8. **What does done mean?** Checkable by someone else: "loads in Live, 3 knobs, no clicks when automated, saves and reopens the same".

Plus 3 to 5 **fences**: rules the design cannot cross (mono only, no randomness in the signal path, never hand-edit the .amxd, bit-exact when the new feature is off).

Write a **device card** (≤12 lines), confirm yes/no, save it to the project's `CLAUDE.md`:

```
DEVICE: <name>             KIND: audio effect | instrument | MIDI effect
FOR: <one sentence>        SOUNDS LIKE: <reference>
KILLS IT: <criterion>
V1 = <one option>          PARKED: <others, with date>
ORACLE: <what proves it right>
DONE: <checkable v1>
FENCES: <3-5 rules>
NOW: <current step>
```

If they later contradict the card (a parked option pulled in, a new kind), call it a pivot and re-ask only the changed lines. If they say "go ahead" without answering, choose the defaults, write them on the card marked unconfirmed, and say so.

**Input check** (one line at the top of a reply, then carry on with the best reading): flag "all of them", scope words ("ultimate", "everything": ask what job it serves), adjectives without a reference ("warmer": offer two concrete directions), and new criteria mid-build (pivot).

## 2. Design on one page (before code)

1. **One sentence.** "This device does X so the player can Y." If it needs "and", it is two devices.
2. **Sound spec.** Input → transformation → output; what it must never do (click, drift, alias, blow up); musical contexts (tempo, mono or poly, live or studio).
3. **Control surface.** ≤ 8 primary parameters, each with a musical name, range, curve, default, and how it feels across its travel. Macros over micro-knobs.
4. **Time architecture.** What everything is timed from (`plugphasor~`/`plugsync~` for tempo, a free phasor otherwise); what is sample-accurate and what is message-rate.
5. **State and feedback map.** Every History, Delay and buffer; what feeds back where; the clamp and denormal guard on each loop.
6. **Split.** gen~ for per-sample DSP; Max objects for UI and routing; js/v8 for Live API and logic.
7. **Proof plan.** Which measurements will show it works (`05-testing.md`).

## 3. Build by five verbs

- **PROVE.** Build the oracle before the implementation: the twin's checks with expected values from an independent source. Before building on any external boundary (the Live API, a file format), write a ten-line probe that does one round trip. No bug fix without a reproducer.
- **GENERATE.** Start from the template with `tools/new_device.py`; build the untouched copy once; then change the DSP in the `.genexpr` and `sim_twin.py` together. Constants in seconds and Hz; samples derived from `samplerate`. Tag invented numbers `PROPOSAL` so "measured" and "chosen" never blur.
- **FENCE.** Smallest correct change. No unrequested features. Never rewrite working code. Commit before each big change.
- **LOOP.** After every change run `python make_device.py && python audit_device.py && python sim_twin.py`: seconds, no Live needed. Fix the first FAIL only, then rerun.
- **CLOSE.** Nothing new starts while something sits nearly finished unless the user chooses it. End every session with something that runs, or one line saying what is mid-air, and update the card's NOW line.

## 4. Verify, then report

Definition of done is in `05-testing.md`. Report in this shape, short:

> **What changed** (in sound terms) · **how it was verified** (commands run, numbers) · **what to try in Live** (which knob, what to listen for) · **what is still unverified** (ears, Live load, a second computer).

Never say "done" for something you have not run. If a step needs their ears or their Live, say exactly that.

## 5. Session economy

- Answer first. One question at a time outside the interview.
- Read the project's `CLAUDE.md` and README before asking for context already given.
- End a long session with a handoff in the project folder: goal, verified state, next steps with exact commands, files touched, open issues.
