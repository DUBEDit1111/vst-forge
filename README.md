# VST Forge

**A Claude Code skill for vibe-coding audio plugins.** You describe the sound; Claude interviews you, scaffolds a JUCE project from a tested template, writes the DSP, names the knobs in words producers understand, tests it like a hostile DAW would, runs pluginval at strictness 10, and tells you what to listen for.

It packages a workflow that has shipped many VST3 plugins into one installable skill, so you don't have to find out the hard way that bypass clicks, `%TEMP%` breaks MSBuild, or a smoother that never lands exactly ruins transparency.

This repository holds two plugins. **vst-forge** (below) builds VST3/AU plugins with JUCE. **m4l-forge** builds Max for Live devices: see [Max for Live](#max-for-live-m4l-forge).

## What you get

- **A workflow**: idea interview → one-page plugin card → prove → build → gate → report → release.
- **A verified starter template** (`ToneDrive`: tone, drive, output): VST3 + Standalone on Windows/macOS/Linux, AU on macOS, header-only DSP engine, click-free crossfaded bypass, versioned state, resizable custom editor, two test batteries, and build scripts that download pluginval and run it on three seeds.
- **References**: setup per OS, JUCE/VST3 rules and build-error fixes, a DSP algorithm cheat sheet, knob-naming rules with a label checker, testing method, measured lessons, release/signing/notarization checklist, licensing.
- **Tools**: `new_plugin.py` (copy + rename the template, set plugin codes, `--synth` for instruments) and `check_labels.py` (catches jargon, code names and invented abbreviations on knobs).

## Install

**As a Claude Code plugin** (recommended):

```
/plugin marketplace add DUBEDit1111/vst-forge
/plugin install vst-forge@vst-forge
/plugin install m4l-forge@vst-forge
```

Install either one or both.

**As a plain skill**: copy `plugins/vst-forge/skills/vst-forge` into `~/.claude/skills/` (or your project's `.claude/skills/`).

## Quick start

1. Install the toolchain for your OS: see [00-setup.md](plugins/vst-forge/skills/vst-forge/references/00-setup.md) (Visual Studio 2022 or newer Build Tools on Windows, Xcode Command Line Tools + CMake on macOS, build-essential + JUCE's dev packages on Linux).
2. Open Claude Code in an empty folder and say something like:

   > Make me a VST3 tape-echo plugin: warm, a bit wobbly, with a mix knob. Use the vst-forge skill.

3. Answer the short interview, confirm the plugin card, and let it work. Each build ends with `BUILD OK, TESTS PASS, PLUGINVAL 10 PASS` or a precise failure Claude then fixes.
4. Load the plugin from `build/<Name>_artefacts/Release/VST3/` in your DAW (or ask Claude to install it), and run the DAW checklist it gives you.

You can also use the template without Claude:

```bash
python plugins/vst-forge/skills/vst-forge/tools/new_plugin.py ~/dev/WarmTape --name WarmTape --company "My Audio" --manufacturer Myau --code Wtap
cd ~/dev/WarmTape && ./scripts/build.sh        # Windows: powershell -ExecutionPolicy Bypass -File scripts\build.ps1
```

## Max for Live (m4l-forge)

**A Claude Code skill for vibe-coding Max for Live devices.** The device is written by a script, never patched by hand, so it can always be rebuilt and every change is checked in seconds without opening Live.

- **A generator** (`make_device.py`) that writes a readable `.maxpat` and a `.amxd` from a table of dials and a gen~ codebox file. Output is byte-identical on every run.
- **A static audit** for the things Max and Live fail on silently: duplicate parameter names, cords to missing inlets, controls outside the 169 px device strip, gen~ code that compiles to nothing, a dial whose range differs from its gen~ Param.
- **A sim twin**: the gen~ maths in Python with measured checks (−3.01 dB at cutoff, bounded drive, no zipper, mono stays mono, exact unity after automation).
- **A real-Max check** (`maxcheck.py`): runs the built gen~ in Max with no audio device and requires it to match the twin sample for sample, so gen~ code that Max refuses, or that drifted from the twin, fails before you load it. `--runs 3` repeats it in fresh Max launches (cold start).
- **Tools**: `new_device.py` (copy and rename the template), `plant_bug.py` (break a scratch copy and report which checks went red), `check_labels.py`, and `freeze-amxd.mjs` (embed dependencies without Max).
- **References**: setup, workflow, the `.amxd` format, the Live parameter contract, gen~ rules, labels and layout, testing, release.
- **A browser prototype** of the same effect for trying a sound before building a device.

Quick start: you need Ableton Live 12 with Max for Live, Python 3.9+ and (for freezing) Node 18+. Then say:

> Make me a Max for Live audio effect: a gentle tape-style saturator with a tone knob. Use the m4l-forge skill.

Or without Claude:

```bash
python plugins/m4l-forge/skills/m4l-forge/tools/new_device.py ~/dev/WarmTape --name WarmTape
cd ~/dev/WarmTape && python make_device.py && python audit_device.py && python sim_twin.py
```

Then drag `WarmTape.amxd` onto a track in Live.

**What is and is not verified.** `python scripts/m4l_selftest.py` scaffolds a device, runs the gate, plants 37 bugs (four dead controls, sixteen Max, js and gen~ traps from real devices) and requires each to be caught, and runs in CI on Windows, macOS and Linux. Nothing in CI opens Max or Live, so a passing self-test does not prove a device loads: load it in Live and check the log. Where Max is installed, `python scripts/m4l_selftest.py --max` adds the real-Max rung: the untouched template must match its twin in Max, and two planted gen~ bugs that pass the audit and the twin (a filter drift, a typo Max will not compile) must fail it. That stage passed on Windows with Live 12 Suite's Max (December 2026: the template at −149 dB, 3 of 3 cold runs); it has not been run on macOS. The untouched template was loaded in Live 12.4 on Windows (December 2026): it compiled, the log was clean, and its filter response measured in Live matched the closed-form curve within 0.01 dB at three settings. The container writer is the one used for devices that load in Live 12.4 on Windows; a load on macOS has not been confirmed yet. The template is an audio effect; instruments and MIDI effects follow the notes in [02-max-for-live.md](plugins/m4l-forge/skills/m4l-forge/references/02-max-for-live.md).

Devices you generate are your own. They contain no JUCE code, so the JUCE licence below does not apply to them.

m4l-forge is not affiliated with or endorsed by Ableton or Cycling '74. "Ableton", "Live", "Max", "Max for Live" and "Cycling '74" are their owners' trademarks and are used here only to say what the tool works with. The tool writes the standard Max patcher JSON inside the `.amxd` container and ships no Ableton or Cycling '74 files. Don't copy Ableton's stock devices, presets or samples into a device you share or sell: Ableton's licence doesn't allow that. Not legal advice.

## Licensing: read this before you share a plugin

This repository (skill text, template, tools) is MIT-licensed. **The plugins you build link JUCE, which is AGPLv3 or commercially licensed.** Open-source your plugin under AGPLv3, or register at least the free JUCE Starter licence (closed source up to $20k revenue) before you distribute it. Details: [08-licensing.md](plugins/vst-forge/skills/vst-forge/references/08-licensing.md). Not legal advice.

## Status

- Windows: template builds, both test batteries and pluginval strictness 10 pass (verified locally).
- Planted bugs: `python scripts/vst_selftest.py` plants 5 engine bugs and requires each to be caught (and a comment-only change not to be). With `--project <dir> --build-dir <dir>` it also plants 5 processor bugs (Output or Drive ignored during playback, a hard bypass switch, state never restored, a quad layout accepted), rebuilds ProcessorTests for each and requires it to fail, then restores the source. All 10 were caught on Windows with JUCE 9.0.5 (December 2026); the CI build job runs it on all three systems.
- macOS and Linux: covered by the CI workflow in `.github/workflows/template-ci.yml`; see the latest CI run for status.
- Not covered: AAX (Pro Tools), CLAP, iOS AUv3.

## Contributing

Improvements, new measured lessons, and more templates (synth, delay, reverb) are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).
