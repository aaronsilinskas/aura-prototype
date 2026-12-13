import pytest

from effects.layers.layer import ScrollableLayer
from effects.layers.scroll import ScrollOffset
from effects.layers.scroll_layer import ScrollLayer


class _PositionLayer(ScrollableLayer):
    """Layer that fills each pixel with its scrolled position, and counts its updates."""

    def __init__(self) -> None:
        self.update_count = 0

    def update(self, elapsed: float) -> None:
        self.update_count += 1

    def fill_scrolled(self, values: list[float], count: int, offset: float) -> None:
        for i in range(count):
            values[i] = (i / count + offset) % 1.0


def _filled(layer: ScrollLayer, count: int) -> list[float]:
    values = [0.0] * count
    layer.fill(values, count)
    return values


def test_scroll_layer_does_not_shift_positions_before_update() -> None:
    layer = ScrollLayer(_PositionLayer(), ScrollOffset(speed=1.0))

    assert _filled(layer, 4) == [0.0, 0.25, 0.5, 0.75]


def test_scroll_layer_shifts_positions_by_the_scroll_offset_after_update() -> None:
    layer = ScrollLayer(_PositionLayer(), ScrollOffset(speed=1.0))

    layer.update(0.25)

    assert _filled(layer, 4) == pytest.approx([0.25, 0.5, 0.75, 0.0])


def test_scroll_layer_delegates_update_to_inner_layer() -> None:
    inner = _PositionLayer()
    layer = ScrollLayer(inner, ScrollOffset(speed=0.0))

    layer.update(0.016)
    layer.update(0.016)

    assert inner.update_count == 2
