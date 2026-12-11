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
