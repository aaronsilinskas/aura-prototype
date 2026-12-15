from effects.layers.layer import Layer, ScrollableLayer
from effects.layers.scroll import Scroll


class ScrollLayer(Layer):
    """Wraps a ``ScrollableLayer`` with a ``Scroll``, shifting its positions each frame."""

    __slots__ = ["_layer", "_scroll"]

    def __init__(self, layer: ScrollableLayer, scroll: Scroll) -> None:
        self._layer = layer
        self._scroll = scroll

    def update(self, elapsed: float) -> None:
        self._scroll.update(elapsed)
        self._layer.update(elapsed)

    def fill(self, values: list[float], count: int) -> None:
        self._layer.fill_scrolled(values, count, self._scroll.offset)

    def add_to(self, values: list[float], count: int) -> None:
        self._layer.add_to_scrolled(values, count, self._scroll.offset)
