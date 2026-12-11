# Frame rate across pixel counts

How fast the device renders, measured with the `benchmark` scene, so a firmware upgrade or an engine change can be compared against the build before it.

## How it is measured

The `benchmark` scene (`packs/scenes/benchmark/rules/benchmark_rule.py`) plays the `elements` effects in `EFFECTS` in turn on `global.main`, each picked for a different render profile: a single flame layer, a sparkle layer, summed float samples looked up in a palette, and three summed color layers. Each plays for `EFFECT_SECONDS`, of which the first `WARM_UP_SECONDS` aren't counted. A frame is one whole tick: rules, effects and every output.

`scripts/frame_rate_sweep.py` boots the scene `BOOTS` times at each pixel count in `COUNTS`, and drops a count when a boot raises `MemoryError` or any effect runs below `MIN_FPS`. Its module docstring says how it resizes the strip and what it puts back afterwards.

With the board attached and mounted:

```sh
uv run python -m scripts.frame_rate_sweep
```

A full sweep takes about half an hour. Each table gives the mean frame rate across the boots, and their spread.

## Results

Each measured build adds a section, newest first, headed with the board, firmware version, commit and build mode.

## Pimoroni Pico Plus 2 (RP2350B), CircuitPython 10.3.2, aa81c5e0, compiled .mpy

Measured 2026-12-11 on the device's own `aura-device.json`: a 75-pixel strip at brightness 0.1, with audio, haptics, IR, radio and the SD card all enabled. The `.mpy` files were built with `mpy-cross` 10.3.1. The issue planned a 10.3.1 baseline, but the board ran 10.3.2 and was not reflashed.

`fire` is bimodal between boots: at 60, 250 and 500 pixels one boot ran at about twice or half the others' rate. The other three effects agree across boots to within 0.7 FPS. Compare `fire` across builds by its spread, not only its mean.

| Effect | Pixels | Mean FPS | Spread (min-max) |
|---|---:|---:|---:|
| fire | 24 | 19.4 | 18.9-19.6 |
| fire | 60 | 11.1 | 8.4-16.3 |
| fire | 120 | 6.1 | 6.1-6.1 |
| fire | 250 | 5.8 | 3.8-9.7 |
| fire | 500 | 5.0 | 2.3-6.3 |
| dark | 24 | 18.5 | 18.1-18.7 |
| dark | 60 | 14.9 | 14.9-14.9 |
| dark | 120 | 11.7 | 11.5-11.9 |
| dark | 250 | 8.0 | 7.9-8.1 |
| dark | 500 | 5.1 | 5.0-5.1 |
| lightning | 24 | 17.4 | 17.0-17.6 |
| lightning | 60 | 13.7 | 13.7-13.7 |
| lightning | 120 | 10.5 | 10.4-10.5 |
| lightning | 250 | 6.8 | 6.8-6.9 |
| lightning | 500 | 4.1 | 4.1-4.2 |
| time | 24 | 18.0 | 17.6-18.3 |
| time | 60 | 14.6 | 14.6-14.6 |
| time | 120 | 11.5 | 11.5-11.5 |
| time | 250 | 7.8 | 7.8-7.8 |
| time | 500 | 4.9 | 4.8-4.9 |

Dropped: 1000 px (fire at 1.3 FPS).
Max: 500 px.
