import tracemalloc
from unittest import mock

import effects.layers.add_samples_renderer
import effects.layers.layer
from effects.effect import EffectPixels, PixelBuffer


def _zero_by_loop(values: list[float], count: int) -> None:
    for i in range(count):
        values[i] = 0.0


def steady_frame_peak_bytes(pixels: EffectPixels, output: PixelBuffer) -> int:
    """The most memory one ``render`` of *pixels* holds above what the frame before it left.

    ``zero_values`` zeroes by a loop here: CPython's list slice assignment holds
    a transient pointer per item, which CircuitPython's does not.
    """
    with (
        mock.patch.object(effects.layers.layer, "zero_values", _zero_by_loop),
        mock.patch.object(effects.layers.add_samples_renderer, "zero_values", _zero_by_loop),
    ):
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
