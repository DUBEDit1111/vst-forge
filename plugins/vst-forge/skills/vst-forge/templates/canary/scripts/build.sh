#!/usr/bin/env bash
# build.sh - macOS / Linux: build one Canary (one bug) as a VST3.
#   scripts/build.sh 7                 # bug 7
#   JUCE=~/src/JUCE scripts/build.sh 7 # local JUCE, no download
set -euo pipefail
bug="${1:?usage: build.sh <0..14>}"
[[ "$bug" =~ ^([0-9]|1[0-4])$ ]] || { echo "bug must be 0..14" >&2; exit 2; }
cd "$(dirname "$0")/.."
nn=$(printf "%02d" "$bug")
cfg=(-S . -B "build-$nn" -DCMAKE_BUILD_TYPE=Release -DCANARY_BUG="$bug")
[[ -n "${JUCE:-}" ]] && cfg+=(-DFETCHCONTENT_SOURCE_DIR_JUCE="$JUCE")
cmake "${cfg[@]}"
cmake --build "build-$nn" --config Release --target Canary_VST3 --parallel
out="build-$nn/Canary_artefacts/Release/VST3/Canary $nn.vst3"
[[ -e "$out" ]] || { echo "build finished but $out is missing" >&2; exit 1; }
echo "BUILT $out"
