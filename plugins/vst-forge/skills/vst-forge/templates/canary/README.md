# Canary: the Bug Hunt plugin

A small stereo VST3 effect (Gain, Shape, Bypass) with one deliberate bug per build. It is the
practice target for the Bug Hunt module of *Vibe Coding with Device Forge*: test a plugin you
did not build, and find out whether your test ladder can say no.

- `Canary 00` is clean. It is your control.
- `Canary 01` to `Canary 14` each carry exactly one bug. The number says nothing about which.

## Build one

Needs CMake 3.25+ and a C++ compiler (Visual Studio 2022+ on Windows, Xcode on macOS).
The first build downloads JUCE 9.0.5 unless you pass a local JUCE checkout.

```
powershell -ExecutionPolicy Bypass -File scripts\build.ps1 -Bug 7
scripts/build.sh 7
```

The plugin lands in `build-07/Canary_artefacts/Release/VST3/Canary 07.vst3`. Copy it to your
VST3 folder yourself; nothing is installed for you.

## Hunt

1. Build `Canary 00` and one numbered Canary. Do not open `ANSWERS.md`.
2. Run your ladder on both: your processor tests, pluginval (level 10, three seeds), your DAW checklist, your ears.
3. Write down what you heard or saw, in plain words, and which rung went red first.
4. If nothing went red but you know a bug is in there, that is a hole in your gate. Write that down too: it is the most useful result.
5. Only then check `ANSWERS.md`.

## Safety

- Start with the DAW fader down. Some bugs make sound you did not ask for.
- The output is hard-limited to 0 dBFS, so a runaway bug cannot go past full scale. NaN is not limited (it is one of the bugs), and some hosts mute a track that outputs NaN.
- One bug burns CPU on silence. Remove it from your session after the hunt.
- These are test plugins. Never use one in a real mix or ship anything built from it.
