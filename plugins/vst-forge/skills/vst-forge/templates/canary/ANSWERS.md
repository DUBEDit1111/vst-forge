# Canary answer key

Do not read this until you have written down your own findings.

"What it does" is the planted bug, from the source. "Caught by" is left for you: fill it in
from your own run. A bug nothing caught is a hole in your gate.

| Build | Bug | What it does | Caught by (your run) |
|---|---|---|---|
| Canary 00 | none | clean: the control | (nothing should go red) |
| Canary 01 | block_drift | level follows the host's block size | |
| Canary 02 | forgets | saves nothing: a reloaded session comes back at defaults | |
| Canary 03 | bypass_click | bypass switches in one sample instead of crossfading | |
| Canary 04 | nan_small | NaN whenever the host sends a block of fewer than 8 samples | |
| Canary 05 | creep | gain grows while playing and survives a reset | |
| Canary 06 | shared | one buffer shared by every instance: tracks bleed into each other | |
| Canary 07 | silent_high | silence above 100 kHz sample rate | |
| Canary 08 | stale_reset | a one-second echo that a reset never clears | |
| Canary 09 | bypass_silent | bypassed, it outputs silence instead of the input | |
| Canary 10 | rate_memory | keeps a gain from the first sample rate it saw (+2.9 dB after a rate change) | |
| Canary 11 | runaway | a feedback loop that grows without bound (held at 0 dBFS by the safety limit) | |
| Canary 12 | state_samples | a reload brings back the knobs but not the sound | |
| Canary 13 | denormal | burns CPU on silence (stands in for denormals) | |
| Canary 14 | bypass_ignored | declares a bypass and never looks at it | |
