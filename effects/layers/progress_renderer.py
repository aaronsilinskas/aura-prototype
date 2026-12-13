from effects.effect import EffectPixels, PixelBuffer
from effects.layers.progress_layer import ProgressLayer


class ProgressRenderer(EffectPixels):
    """Renders a :class:`ProgressLayer` as a fill in one raw RGB color, no palette.

    Each pixel is ``color`` with every channel scaled by the layer's lit
    fraction, so the boundary pixel is dimmed for an anti-aliased edge.

    ``progress`` and ``color`` are live options (``set_option``), read by the
    next ``render``. ``update`` leaves the progress unchanged. A self-animating
    fill subclasses this and overrides only ``update``: it keeps its own
    reference to the layer it passes in and sets that layer's progress from
    ``update``.

    The value list is the renderer's own, sized to a buffer's capacity when a
    frame needs more values than it holds, and reused every frame.
    """

    __slots__ = ("_b", "_g", "_layer", "_r", "_values")

    def __init__(self, layer: ProgressLayer, color: int) -> None:
        self._layer = layer
        self._r = 0
        self._g = 0
        self._b = 0
        self._set_color(color)
        self._values: list[float] = []

    def _set_color(self, color: int) -> None:
        self._r = (color >> 16) & 0xFF
        self._g = (color >> 8) & 0xFF
        self._b = color & 0xFF

    def set_option(self, name: str, value: object) -> None:
        if name == "progress":
            self._layer.set_progress(value)  # type: ignore[arg-type]  # a float, as declared
        elif name == "color":
            self._set_color(value)  # type: ignore[arg-type]  # an int, as declared

    def update(self, elapsed: float) -> None:
        """No-op: the progress changes only when the layer's progress is set."""

    def render(self, output: PixelBuffer) -> None:
        count = len(output)
        values = self._values
        if len(values) < count:
            values = self._values = [0.0] * output.capacity
        self._layer.fill(values, count)
        raw = output.raw
        r = self._r
        g = self._g
        b = self._b
        for i in range(count):
            f = values[i]
            raw[i] = (int(r * f) << 16) | (int(g * f) << 8) | int(b * f)
