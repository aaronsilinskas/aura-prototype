import tracemalloc

from effects.effect import EffectPixels, PixelBuffer


def steady_frame_peak_bytes(pixels: EffectPixels, output: PixelBuffer) -> int:
    """The most memory one ``render`` of *pixels* holds above what the frame before it left."""
    tracemalloc.start()
    try:
        # A first frame under tracing makes the floats the next frame replaces count
        # as freed, so only memory a frame keeps or a per-frame list shows.
        pixels.render(output)
        baseline, _ = tracemalloc.get_traced_memory()
        tracemalloc.reset_peak()
        pixels.render(output)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return peak - baseline
