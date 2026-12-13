from __future__ import annotations

from effects.effect import EffectPixels, PixelBuffer

TYPE_CHECKING = False

if TYPE_CHECKING:
    from effects.layers.layer import Layer
    from effects.palette import PaletteLUT256


class AddColorsRenderer(EffectPixels):
    """Composes multiple (layer, palette) pairs by additively blending their colors.

    Each frame, each layer fills the renderer's own value list, which its own
    palette maps to colors; the colors add per channel, capped at ``255``. The
    list is sized and reused as ``LayerRenderer``'s is.
    """

    __slots__ = ["_layers", "_values"]

    def __init__(self, layers: list[tuple[Layer, PaletteLUT256]]) -> None:
        self._layers = layers
        self._values: list[float] = []

    def update(self, elapsed: float) -> None:
        for layer, _ in self._layers:
            layer.update(elapsed)

    def render(self, output: PixelBuffer) -> None:
        count = len(output)
        values = self._values
        if len(values) < count:
            values = self._values = [0.0] * output.capacity
        pixels = output.raw
        layers = self._layers

        layer, palette = layers[0]
        layer.fill(values, count)
        palette.paint(values, count, pixels)

        for k in range(1, len(layers)):
            layer, palette = layers[k]
            layer.fill(values, count)
            palette.add_paint(values, count, pixels)
