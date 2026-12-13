from effects.effect import EffectPixels, PixelBuffer
from effects.layers.layer import Layer
from effects.palette import PaletteLUT256


class LayerRenderer(EffectPixels):
    """Maps the frame a single ``Layer`` fills to colors through a palette.

    The value list is the renderer's own. It is sized to a buffer's capacity
    when a frame needs more values than it holds, and reused every frame, so a
    frame allocates nothing, even when it renders scope keys at different counts.
    """

    __slots__ = ["_layer", "_palette", "_values"]

    def __init__(self, layer: Layer, palette: PaletteLUT256) -> None:
        self._layer = layer
        self._palette = palette
        self._values: list[float] = []

    def update(self, elapsed: float) -> None:
        self._layer.update(elapsed)

    def render(self, output: PixelBuffer) -> None:
        count = len(output)
        values = self._values
        if len(values) < count:
            values = self._values = [0.0] * output.capacity
        self._layer.fill(values, count)
        self._palette.paint(values, count, output.raw)
