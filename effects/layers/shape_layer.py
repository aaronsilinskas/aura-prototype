from effects.layers.layer import ScrollableLayer
from effects.shape import EffectShapeFunc


class ShapeLayer(ScrollableLayer):
    """Fills a frame with a shape function's value at each pixel, capped at ``1.0``.

    To add position drift, wrap with ``ScrollLayer``.
    """

    __slots__ = ["_shape"]

    def __init__(self, shape: EffectShapeFunc) -> None:
        self._shape = shape

    def update(self, elapsed: float) -> None:
        """No-op — shape functions are stateless."""

    def fill(self, values: list[float], count: int) -> None:
        self.fill_scrolled(values, count, 0.0)

    def fill_scrolled(self, values: list[float], count: int, offset: float) -> None:
        shape = self._shape
        inv_count = 1.0 / count
        for i in range(count):
            v = shape((i * inv_count + offset) % 1.0)
            values[i] = v if v <= 1.0 else 1.0

    def add_to(self, values: list[float], count: int) -> None:
        self.add_to_scrolled(values, count, 0.0)

    def add_to_scrolled(self, values: list[float], count: int, offset: float) -> None:
        shape = self._shape
        inv_count = 1.0 / count
        for i in range(count):
            v = shape((i * inv_count + offset) % 1.0)
            values[i] += v if v <= 1.0 else 1.0
