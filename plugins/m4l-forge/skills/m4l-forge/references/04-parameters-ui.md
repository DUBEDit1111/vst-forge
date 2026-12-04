# Parameters, labels and UI

## Naming knobs (the label rules)

A label is for a producer with a session open, not for the person who wrote the DSP. They glance at a knob for under three seconds and must know **what it changes in the sound** and **which way is more**. The maths behind a control belongs in the manual and the second sentence of the tooltip, never on the knob.

1. **Name the sound, not the mechanism.** Complete "Turning this up makes the sound ___." The label comes from the blank.
2. **Standard name wins.** If it does what a familiar control does, use the familiar name ("Threshold", "Mix", "Tone"), even if the DSP inside is new. See `lexicon.md`.
3. **New control, everyday words.** One or two plain words for the audible result ("Tail Length", "Time Spread"). No coined words or metaphors that need a manual.
4. **No invented abbreviations.** If the full word fits, use it. If not, only abbreviations from `lexicon.md`'s approved list. Never drop vowels or mash words ("TScale", "Proc").
5. **No code on the face.** The longname shows in Live's automation lanes and the shortname under the dial. `env_atk`, `subst_db` are identifiers; varnames stay internal, names are full words in Title Case, unique.
6. **No colliding letters.** L/R/M/S mean left/right/mid/side; A/D/S/R mean an envelope; Q is filter Q. Nothing else gets a single letter.
7. **No vibe words alone.** "Magic", "Vibe", "Energy", "Character", bare "Amount" say nothing. Say what changes: "Grit", "Brightness", "Movement", "Drive".
8. **One signature name per device, at most**, and its tooltip opens with the plain effect.
9. **Menus name the result.** "Smooth / Punchy / Hard", not "Mode 1 / Mode 2".
10. **Hover text order.** First sentence: plain effect, direction, range, unit ("Raises quiet parts by up to 24 dB. 0 = off.").
11. **Units in the value, not the name.** "Attack" showing "12 ms", not "Attack ms".

### Check labels

```bash
python <skill-dir>/tools/check_labels.py MyDevice.amxd          # the built device
python <skill-dir>/tools/check_labels.py labels.txt             # one "Long | Short" per line
python <skill-dir>/tools/check_labels.py --allow Bloom MyDevice.amxd   # rule 8 signature word
```

FAIL = must fix (code identifier, jargon, invented abbreviation, duplicate, colliding letter). WARN = read and decide. A clean run means no known pattern matched, not that the labels are good. Then do a **cold-read test**: give a fresh agent (a subagent on a different model if you can) only the labels and one line on the device type, with this brief:

> You are a producer who knows Live's stock devices well. This is a [device type]. For each knob label, say in a few words what turning it up does to the sound, or "no idea". Do not guess politely.

Every "no idea" or wrong guess is a rename. Use two readers; keep a name only when both read it right.

Live keys automation and saved sets by the **longname**. Before release, rename freely. After release, the longname is frozen; improve the shortname and the hover text instead.

## Parameter design

- ≤ 8 primary controls. Macros over micro-knobs.
- Each parameter: name, range, exponent, default, unit, and how it feels across its travel. Exponent 3 to 4 for Hz, 2 to 3 for ms, so the useful range is not crammed into the last few degrees.
- Defaults should sound good and safe on first load (no full drive, no 100 % feedback).
- An output or makeup control so A/B comparisons can be level-matched.
- A Mix (dry/wet) dial on most effects; keep the dry path time-aligned with any latency.
- Percent dials use a real percent range (0 to 100) and divide by 100 in the DSP. The percent unit style formats the raw value; it does not scale it.

## Choices (menus, tabs, toggles)

- `live.menu` or `live.tab` with `parameter_type 2` (enum); the items name the result you hear (rule 9).
- Switching a choice changes the sound discretely: run both paths and crossfade over 10 to 20 ms in gen~ instead of jumping. Do not smooth the choice value itself.
- On/off: `live.toggle` or `live.text`. `live.text` in button mode sends a bang, not 1-then-0.

## Layout (presentation view)

- Height is fixed at 169 px. Width is `devicewidth` in the generator; keep the device as narrow as its controls allow.
- The template lays dials out in one row: 50 px wide, 8 px gaps, title on top. Grow that grid before inventing a new layout.
- Keep at least 1 px between boxes; the audit fails overlaps and anything outside the device bounds.
- More controls than fit in one row: a second row first, then two pages switched with `thispatcher` `script show` / `script hide`. Never force a page at load; Live restores a page parameter itself.
- Meters and scopes are display only: `live.meter~`, `live.scope~`, or `jsui`/`v8ui` fed at 30 Hz or slower.

## Hover text

`annotation` (Live's Info View) and `hint` (tooltip) are part of the product. The generator sets both from one string in the `DIALS` table. One or two sentences: the plain effect and direction first, then the range or a tip. Re-read every hover text after any DSP change; stale hover text has caused real bug hunts.
