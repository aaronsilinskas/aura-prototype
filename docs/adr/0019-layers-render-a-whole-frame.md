# Layers render a whole frame in one call

A **Layer** renders a whole frame of float values in one call into a list that its **Renderer** owns, sizes to capacity and reuses every frame. Every layer implements `add_to`, which adds to the list; the base `Layer`'s `fill`, which overwrites it, zeroes the frame and then calls `add_to`, so every layer works with every Renderer. A layer overrides `fill` only where writing directly is measurably faster, as `FlameLayer` does. The Renderer maps that list through its palette in one loop. A layer has no per-pixel `sample`, and there is no per-pixel fallback. Inside the engine, the merge, brightness scaling and the copy to the strip work on the `PixelBuffer`'s raw list; pack code keeps `PixelBuffer`'s public methods.

Each pixel used to cost several Python calls: a layer sample, interpolation, a palette lookup, a pixel-buffer access, brightness scaling in the merge, and a copy to the strip. After the CircuitPython 11 work cut a frame's fixed cost to about 6.3–7.4 ms, per-pixel work was 55–70% of a 60-pixel frame. A throwaway spike with frames bit-equal to the old path measured, against a same-session control: fire +25–86%, dark +60–500%, lightning +60–262%, time +15–31% (`docs/perf/frame-rate.md`, #1546).

## Considered Options

- **Keep `sample`, and add an optional batch method with a per-pixel fallback.** Old layers keep working, but every layer and renderer has two contracts to test, and the slow path never goes away.
- **Layers write colours straight into the pixel buffer.** This removes a list, but merges layer and palette, and layers are reused across palettes (one flame layer serves five elements).
- **Each layer overrides only the method its Renderer calls (dropped on 2026-12-15, #1563).** The base `Layer` declared `fill` and `add_to` and both raised, so a layer given to a Renderer that called the other one failed only at render time, on the device, where type checking could not catch it.
- **Separate fill-only and add-only bases, with each Renderer typed by the base it calls.** mypy would refuse a wrong pairing, but a layer that serves both kinds of Renderer needs both bases, and a layer is still written for one kind of Renderer. With a default `fill`, a new layer is written once and works everywhere.
- **The default `fill` zeroes by slice assignment from a cached list of zeros (rejected on 2026-12-15, #1563).** On the board it zeroed 250 values in 11.8 µs against the loop's 496 µs, with no allocation per frame, but it keeps one list of zeros (about 4 bytes a pixel) for each distinct pixel count for the life of the process. The maintainer chose not to spend that memory, so the default `fill` zeroes with a plain loop.
- **Layers fill a renderer-owned value list (chosen).** It keeps layers and palettes separate, allocates nothing per frame, and lets a layer touch only the pixels it changes, as a sparkle scatter does, which was the spike's largest gain.

## Consequences

- A renderer can be asked for several pixel counts in one frame (one per scope key), so a layer fills to the count it is given.
- Layers that are generic belong in `effects.layers`, which ships as native code; pack code stays bytecode.
- The engine's effect API has no version. A pack on a card that subclasses `Layer` or a Renderer must match the firmware's engine; in-repo packs change in the same PRs as the engine.
- The default `fill` costs a zero pass and one extra call per frame. A layer keeps its own `fill` only where that saves at least 2% of a whole frame at 250 pixels, and a test checks that each layer's `fill` equals zeroing and then `add_to`. On the board (2026-12-15, #1563), at 250 pixels, the frame is fire's for `FlameLayer` and time's for the others (`ProgressLayer` and `PulseLayer` are in no swept effect, so time's frame stands in):

  | Layer | Own `fill` (µs) | Default `fill` (µs) | Saving, % of frame | Own `fill` |
  |---|---:|---:|---:|---|
  | `FlameLayer` | 4842 | 6183 | 6.3 | kept |
  | `ShapeLayer` | 4506 | 6425 | 7.8 | kept |
  | `ScrollLayer` (time's ticker) | 4538 | 6355 | 7.4 | kept |
  | `PulseLayer` | 493 | 1520 | 4.2 | kept |
  | `ProgressLayer` | 1178 | 1808 | 2.6 | kept |
  | `DriftNoiseLayer` | 5462 | 5582 | 0.5 (4.0 in time's sweep) | kept |

  The table times each call alone, outside a running scene. Without its own `fill`, `DriftNoiseLayer` made the time effect 4.0% slower at 250 pixels in the frame-rate sweep, so a layer's own `fill` is removed only when the sweep agrees.
- A `ScrollableLayer` is also written once: it implements `add_to_scrolled`, and the default `fill_scrolled` zeroes the frame and then calls it. `ShapeLayer` keeps its own `fill_scrolled`, which time's ticker row above measures (7.4% of a frame). `FlameLayer` keeps its own too: its saving has not been measured, but its `fill` saves 6.3%.
- `ScrollableLayer`'s default `add_to` calls `add_to_scrolled` with no offset, which `ShapeLayer` uses (0.2% of a frame slower than its own `add_to`). `FlameLayer` keeps its own `add_to`: `add_to_scrolled` with no offset was 395 µs slower at 250 pixels, 1.8% of fire's frame.
- Brightness at 1.0 skips scaling; below 1.0 it scales each channel with an integer multiply and shift.
