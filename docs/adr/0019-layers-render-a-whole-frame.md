# Layers render a whole frame in one call

A **Layer** fills a whole frame of float values in one call, overwriting (`fill`) or adding to (`add_to`) a list that its **Renderer** owns, sizes to capacity and reuses every frame. The Renderer maps that list through its palette in one loop. A layer has no per-pixel `sample`, and there is no per-pixel fallback. Inside the engine, the merge, brightness scaling and the copy to the strip work on the `PixelBuffer`'s raw list; pack code keeps `PixelBuffer`'s public methods.

Each pixel used to cost several Python calls: a layer sample, interpolation, a palette lookup, a pixel-buffer access, brightness scaling in the merge, and a copy to the strip. After the CircuitPython 11 work cut a frame's fixed cost to about 6.3–7.4 ms, per-pixel work was 55–70% of a 60-pixel frame. A throwaway spike with frames bit-equal to the old path measured, against a same-session control: fire +25–86%, dark +60–500%, lightning +60–262%, time +15–31% (`docs/perf/frame-rate.md`, #1546).

## Considered Options

- **Keep `sample`, and add an optional batch method with a per-pixel fallback.** Old layers keep working, but every layer and renderer has two contracts to test, and the slow path never goes away.
- **Layers write colours straight into the pixel buffer.** This removes a list, but merges layer and palette, and layers are reused across palettes (one flame layer serves five elements).
- **Layers fill a renderer-owned value list (chosen).** It keeps layers and palettes separate, allocates nothing per frame, and lets a layer touch only the pixels it changes, as a sparkle scatter does, which was the spike's largest gain.

## Consequences

- A renderer can be asked for several pixel counts in one frame (one per scope key), so a layer fills to the count it is given.
- Layers that are generic belong in `effects.layers`, which ships as native code; pack code stays bytecode.
- The engine's effect API has no version. A pack on a card that subclasses `Layer` or a Renderer must match the firmware's engine; in-repo packs change in the same PRs as the engine.
- Brightness at 1.0 skips scaling; below 1.0 it scales each channel with an integer multiply and shift.
