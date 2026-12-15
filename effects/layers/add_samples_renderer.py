from __future__ import annotations

from effects.effect import EffectPixels, PixelBuffer
from effects.layers.layer import zero_values

TYPE_CHECKING = False

if TYPE_CHECKING:
    from collections.abc import Sequence

    from effects.layers.layer import Layer
    from effects.palette import Palette


class AddSamplesRenderer(EffectPixels):
    """Blends multiple layers by summing their values and applying a single palette.

    Each frame, every layer adds its whole frame to the renderer's own value
    list; each sum is clamped to ``1.0`` and mapped through the shared
    palette. The list is sized and reused as ``LayerRenderer``'s is.
    """

    __slots__ = ["_layers", "_palette", "_values"]

    def __init__(self, layers: Sequence[Layer], palette: Palette) -> None:
        self._layers = layers
        self._palette = palette
        self._values: list[float] = []

    def update(self, elapsed: float) -> None:
        for layer in self._layers:
            layer.update(elapsed)

    def render(self, output: PixelBuffer) -> None:
        count = len(output)
        values = self._values
        if len(values) < count:
            values = self._values = [0.0] * output.capacity
        zero_values(values, count)
        for layer in self._layers:
            layer.add_to(values, count)
        self._palette.paint(values, count, output.raw)
