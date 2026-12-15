# Layers render a whole frame in one call

A **Layer** renders a whole frame of float values in one call into a list that its **Renderer** owns, sizes to capacity and reuses every frame. Every layer implements `add_to`, which adds to the list; the base `Layer`'s `fill`, which overwrites it, zeroes the frame and then calls `add_to`, so every layer works with every Renderer. A layer overrides `fill` only where writing directly is measurably faster, as `FlameLayer` does. The Renderer maps that list through its palette in one loop. A layer has no per-pixel `sample`, and there is no per-pixel fallback. Inside the engine, the merge, brightness scaling and the copy to the strip work on the `PixelBuffer`'s raw list; pack code keeps `PixelBuffer`'s public methods.

Each pixel used to cost several Python calls: a layer sample, interpolation, a palette lookup, a pixel-buffer access, brightness scaling in the merge, and a copy to the strip. After the CircuitPython 11 work cut a frame's fixed cost to about 6.3–7.4 ms, per-pixel work was 55–70% of a 60-pixel frame. A throwaway spike with frames bit-equal to the old path measured, against a same-session control: fire +25–86%, dark +60–500%, lightning +60–262%, time +15–31% (`docs/perf/frame-rate.md`, #1546).

## Considered Options

- **Keep `sample`, and add an optional batch method with a per-pixel fallback.** Old layers keep working, but every layer and renderer has two contracts to test, and the slow path never goes away.
- **Layers write colours straight into the pixel buffer.** This removes a list, but merges layer and palette, and layers are reused across palettes (one flame layer serves five elements).
- **Each layer overrides only the method its Renderer calls (dropped on 2026-12-15, #1563).** The base `Layer` declared `fill` and `add_to` and both raised, so a layer given to a Renderer that called the other one failed only at render time, on the device, where type checking could not catch it.
- **Separate fill-only and add-only bases, with each Renderer typed by the base it calls.** mypy would refuse a wrong pairing, but a layer that serves both kinds of Renderer needs both bases, and a layer is still written for one kind of Renderer. With a default `fill`, a new layer is written once and works everywhere.
- **Layers fill a renderer-owned value list (chosen).** It keeps layers and palettes separate, allocates nothing per frame, and lets a layer touch only the pixels it changes, as a sparkle scatter does, which was the spike's largest gain.

## Consequences

- A renderer can be asked for several pixel counts in one frame (one per scope key), so a layer fills to the count it is given.
- Layers that are generic belong in `effects.layers`, which ships as native code; pack code stays bytecode.
- The engine's effect API has no version. A pack on a card that subclasses `Layer` or a Renderer must match the firmware's engine; in-repo packs change in the same PRs as the engine.
- The default `fill` costs a zero pass and one extra call per frame. On the board, fire with no `fill` override was 1.4–4.5% slower at 24–250 pixels (about 4 µs per pixel), so a hot full-frame layer keeps its own `fill`, and a test checks that each layer's `fill` equals zeroing and then `add_to`.
- Brightness at 1.0 skips scaling; below 1.0 it scales each channel with an integer multiply and shift.
