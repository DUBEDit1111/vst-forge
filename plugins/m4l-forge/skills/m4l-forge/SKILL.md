---
name: m4l-forge
description: End-to-end workflow for designing, building, testing and releasing Max for Live devices (audio effects first; instruments and MIDI effects by the same method), aimed at people who describe the sound and let Claude write the code. The device is generated from a script, never patched by hand. Covers the idea interview and one-page device card, a starter template (generator that writes .maxpat and .amxd without opening Max, static audit for Live's silent failures, sim twin with measured checks, freezer), gen~ codebox rules, the Live parameter contract, plain-language knob naming with a label checker, the verification ladder, a browser sound prototype, and packaging. Use when the user wants to make, fix, test or ship a Max for Live device, .amxd, gen~ patch, Ableton device or Max patch, or says "vibe code a Max for Live device", even if they never mention gen~.
---

# M4L Forge

Build Max for Live devices that load, do not click, and are measured before anyone listens. The user may not write code or patch: they describe the sound, you write and verify everything.

## The loop (every device)

1. **Card.** New device or a pivot: short interview → a ≤12-line device card the user confirms. Bug fixes inside a carded project skip this. → `references/01-workflow.md`
2. **Scaffold.** Check the tools (`references/00-setup.md`), then create the project from the template and build it untouched:
   ```bash
   python <skill-dir>/tools/new_device.py <dest> --name MyDevice
   cd <dest> && python make_device.py && python audit_device.py && python sim_twin.py
   ```
   It must end with `AUDIT OK` and `SIM TWIN: OK` before you change anything.
3. **Prove + build together.** Write the twin's checks first, with expected values from an independent source, then change the DSP in the `.genexpr` **and** `sim_twin.py`, line for line. Prove each new check can fail with `tools/plant_bug.py` (breaks a scratch copy, never your source). → `references/05-testing.md`, `03-gen-codebox.md`
4. **Wire it up.** Every place the template names its own controls must change together:
   - `make_device.py`: the `DIALS` table (varname, longname, shortname, gen Param, range, initial, exponent, unit, hover text).
   - the `.genexpr`: one `Param` per dial, same name as the dial's `prepend`, same range and default.
   - `sim_twin.py`: `PARAMS` (the audit compares it with the genexpr), `Twin.__init__` (argument names and each History's starting value) and the `tick()` body.
   Name every control by the plain-language rules and run `tools/check_labels.py <Device>.amxd`. → `references/02-max-for-live.md`, `04-parameters-ui.md`
5. **Gate.** After every change: `python make_device.py && python audit_device.py && python sim_twin.py`, plus `tools/check_labels.py` whenever a label changed. Read the **first** FAIL only. After a DSP change, and with `--runs 3` before release: `python maxcheck.py` (needs Max; compiles the built gen~ in Max and compares it with the twin). Then the Live rungs in `05-testing.md` (load, log, checklist), which need the user's Live.
6. **Report.** What changed in sound terms · how it was verified (commands, numbers) · what to try in Live · what is still unverified.
7. **Release.** Freeze, checklist, package. → `references/06-release.md`

## Route by task

| Task | Load |
|---|---|
| New idea, "build me a device that…", scope, pivot | `01-workflow.md` |
| Install tools, where devices go, first run fails | `00-setup.md` |
| Device structure, .amxd format, Live parameters, Live API, Max traps | `02-max-for-live.md` |
| gen~ code, a device that went silent, smoothing, filters | `03-gen-codebox.md` |
| Knob names, hover text, layout | `04-parameters-ui.md` + `lexicon.md` |
| Tests, "is it right?", a click, a bug, CPU | `05-testing.md` |
| Freezing, packaging, store copy | `06-release.md` |
| A sound idea to try before building a device | `templates/web/prototype.html` |

## Hard rules (break none)

1. **Speak sound, not code.** Never ask the user to edit code, patch in the Max editor, or run commands you could run. One recommended default per decision.
2. **Never say done for something not run.** Silence in a test is INCONCLUSIVE, not PASS. A passing audit does not prove the device loads: only loading it in Live does.
3. **Independent expected values.** Never compute a test's expected value with the code under test. Plant a bug once to prove each new check can fail.
4. **The generator is the deliverable.** Never hand-edit the `.amxd` or `.maxpat`. Fix `make_device.py` or the `.genexpr`, regenerate, re-audit.
5. **Smooth every audible control** inside gen~ (5 to 20 ms; cutoff in log-frequency; the template uses 20 ms throughout); crossfade discrete switches; snap smoothers to restored values on the first sample.
6. **Parameter longnames are permanent** once released: saved sets and automation depend on them. New features default off and are bit-exact with the old sound when off.
7. **Live parameter contract:** `parameter_enable 1`, `parameter_modmode 0`, unique longnames, shortname ≤ 15 characters, initial not pre-curved for the exponent, init on `live.thisdevice` not `loadbang`, 169 px height, accurate hover text.
8. **gen~ fences:** ASCII only, no scientific notation in History initialisers, no Param or History named after a gen~ operator (`rate`, `gate`, `mix`, `delay`… the audit holds the full list), a Param sees one message per audio block.
9. **Labels are plain producer words** (`04-parameters-ui.md`); run `tools/check_labels.py` and a cold-read test before release.
10. **Smallest correct change.** No unrequested features, no rewrites of working code, everything in git.
11. **Wins must hold on real audio at equal loudness**, not only on test tones or in the twin.
12. **Ask before testing in the user's open Live set.** A test that solos or loads devices can silence or change the song they are working on.
13. **No unmeasured claims** in names, UI or store copy (no medical claims, no "analog-modelled" unless it is).

## What is in this skill

- `templates/m4l/`: an audio effect ("ToneDrive": tone, drive, output), the same sound design as the `vst-forge` starter plugin. `make_device.py` writes a readable `.maxpat` and a `.amxd` in the container layout Live's own devices use. `audit_device.py` checks the parameter contract, cords, layout, the gen~ fences, dead controls (a dial not cabled to gen~, a Param no dial sets or the code never reads), 16 Max, js and gen~ traps that silenced or broke real devices with no error, and that the twin declares the same Params. The twin requires every control to move the output. `sim_twin.py` is a Python twin of the gen~ code with measured checks. `maxcheck.py` runs the built gen~ in Max (offline, silent) and requires it to match the twin; `--runs 3` is the cold-start check. `freeze-amxd.mjs` embeds js and gen~ dependencies without opening Max.
- `templates/web/prototype.html`: a single-file browser prototype of the same effect, with a DSP module Node can test. Use it to try a sound before committing to a device.
- `tools/new_device.py`: copies and renames the template.
- `tools/plant_bug.py`: plants one bug in a scratch copy, regenerates, runs the audit and the twin, and reports which checks went red (exit 1 if none did).
- `tools/check_labels.py` + `references/lexicon.md`: label checker; reads a built `.amxd` or `.maxpat`.

## Known limits (say them, do not hide them)

- The twin is a hand-written mirror. Offline, the audit proves only that its Params match the genexpr. `maxcheck.py` proves the DSP lines match, on the scenarios it runs, but only where Max is installed.
- CI has no Max: it covers the generator, audit and twin on Windows, macOS and Linux. `maxcheck.py` is proven on Windows with Live 12 Suite's Max; its macOS paths are untested. Loading in Live is always a manual rung.
- The template is an audio effect. Instruments (`iiii`) and MIDI effects (`mmmm`) use the same container but a different object chain: see `02-max-for-live.md`.
- To ship the same sound as a VST3, port the gen~ code to the `vst-forge` starter engine and diff it against the twin.
