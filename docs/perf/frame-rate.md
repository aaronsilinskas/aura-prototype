# Frame rate across pixel counts

How fast the device renders, measured with the `benchmark` scene, so a firmware upgrade or an engine change can be compared against the build before it.

## How it is measured

The `benchmark` scene plays four `elements` effects in turn at **Effect Level** 10, each on `global.main`, picked for a different render profile:

- `fire`: a single `FlameLayer`, with per-pixel state.
- `dark`: a `SparkleLayer`, which scans every slot for every pixel.
- `lightning`: an `AddSamplesRenderer`, which sums float samples, then looks up a palette.
- `time`: a three-layer `AddColorsRenderer` (drift noise, scroll and shape).

Each plays for 20 s, and the first 3 s are discarded as warm-up. A frame is one whole tick: rules, effects and every output. The scene prints one line per effect, such as `BENCH fire fps=41.2`, then `BENCH end`.

`scripts/frame_rate_sweep.py` runs it at 24, 60, 120, 250, 500 and 1000 pixels. For each count it rewrites the first NeoPixel strip in the device's `aura-device.json` as one `global.main` segment of that many pixels, then boots the scene three times with deploy-watch. The physical strip doesn't change, and the rest of the device's config stays as it is. A count is dropped when a boot raises `MemoryError` or any effect runs below 2 FPS. The original `aura-device.json` is put back afterwards.

With the board attached and mounted:

```sh
uv run python -m scripts.frame_rate_sweep
```

A full sweep takes about half an hour. It prints the table below the heading for each build: the mean frame rate across the three boots, and their spread.

## Results

Each measured build adds a section, newest first, headed with the board, firmware version, commit and build mode.
