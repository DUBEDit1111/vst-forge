# Setup

Check these before the first build. Report what is missing in one list; do not make the user hunt.

## What is needed

| Tool | Why | Check |
|---|---|---|
| Ableton Live 12 Suite, or Standard with the Max for Live add-on | Runs the device. Live bundles Max; no separate Max licence is needed | The user confirms; the Live rungs cannot run without it |
| Python 3.9 or newer | Generator, audit, twin, tools | `python --version` (`python3` on macOS/Linux) |
| Node 18 or newer | Only for `freeze-amxd.mjs` and for testing the web prototype's DSP module | `node --version` |
| git | History and safe rollback | `git --version` |
| numpy and scipy | Only for `maxcheck.py` (the real-Max rung) | `python -m pip install numpy scipy` |

The generator, audit and twin need no packages beyond the Python standard library and never open Max. `maxcheck.py` finds Live's bundled Max by itself (Windows: `C:\ProgramData\Ableton\Live 12 Suite\Resources\Max\Max.exe`); if it reports "no Max found", set the `MAX_EXE` environment variable to the Max executable. Live can stay open while it runs; close any other Max window first.

## Where devices go

Live shows devices from its User Library. The default locations:

- Windows: `Documents\Ableton\User Library\Presets\Audio Effects\Max Audio Effect\`
- macOS: `~/Music/Ableton/User Library/Presets/Audio Effects/Max Audio Effect/`

Instruments go under `Presets/Instruments/Max Instrument/`, MIDI effects under `Presets/MIDI Effects/Max MIDI Effect/`. The user may have moved the User Library (Live → Settings → Library shows the path). Ask, or drag the `.amxd` straight onto a track instead: that needs no install.

Live reads a device when it is dropped on a track. After a rebuild, delete the device from the track and drop the new file again; an open instance keeps the old version.

## Reading Live's log

When a device loads but does nothing, gen~ probably failed to compile. The Max console (right-click the device title bar → Open Max Window) and Live's `Log.txt` say why.

- Windows: `%APPDATA%\Ableton\Live <version>\Preferences\Log.txt`
- macOS: `~/Library/Preferences/Ableton/Live <version>/Log.txt`

## Traps

- **Write files as UTF-8.** Windows PowerShell 5.1 `Set-Content` rewrites UTF-8 files in the system code page and corrupts non-ASCII characters. Write with Python (`encoding="utf-8"`) or an editor.
- **PowerShell eats quotes in arguments.** `plant_bug.py --find '"A", "B"'` arrives without the double quotes. Use `--find-file` / `--replace-file`.
- **One `.maxpat` per project folder.** The audit refuses to guess between two.
- **Do not open the generated device in the Max editor and save it.** Max rewrites the file and the generator no longer matches it. If the user wants to look inside, they can; they should close without saving.
- **macOS Live load is untested by this project.** The scripts are plain Python and Node and CI runs them on macOS, but nobody has yet confirmed a generated device loading in Live on a Mac. Treat the first load as an experiment and report what happened.
