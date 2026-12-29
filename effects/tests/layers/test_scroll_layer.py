from collections.abc import Callable

import pytest

from effects.effect import EffectPixels, PixelBuffer
from effects.layers.add_colors_renderer import AddColorsRenderer
from effects.layers.add_samples_renderer import AddSamplesRenderer
from effects.layers.layer import Layer, ScrollableLayer
from effects.layers.renderer import LayerRenderer
from effects.layers.scroll import ScrollOffset
from effects.layers.scroll_layer import ScrollLayer
from effects.palette import Palette, PaletteLUT256

_BLACK_TO_WHITE = bytes([0, 0, 0, 0, 255, 255, 255, 255])


class _PositionLayer(ScrollableLayer):
    """Layer that adds each pixel's scrolled position and has only ``add_to_scrolled``."""

    def __init__(self) -> None:
        self.update_count = 0

    def update(self, elapsed: float) -> None:
        self.update_count += 1

    def add_to_scrolled(self, values: list[float], count: int, offset: float) -> None:
        for i in range(count):
            values[i] += (i / count + offset) % 1.0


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


_RENDERERS: dict[str, Callable[[Layer, Palette], EffectPixels]] = {
    "LayerRenderer": LayerRenderer,
    "AddColorsRenderer": lambda layer, palette: AddColorsRenderer([(layer, palette)]),
    "AddSamplesRenderer": lambda layer, palette: AddSamplesRenderer([layer], palette),
}


@pytest.mark.parametrize("renderer_name", _RENDERERS)
def test_scrolled_layer_with_only_add_to_scrolled_renders_every_frame_in_each_renderer(
    renderer_name: str,
) -> None:
    palette = PaletteLUT256(_BLACK_TO_WHITE)
    layer = ScrollLayer(_PositionLayer(), ScrollOffset(speed=1.0))
    renderer = _RENDERERS[renderer_name](layer, palette)
    output = PixelBuffer(4)

    frames = []
    for _ in range(2):
        renderer.update(0.25)
        renderer.render(output)
        frames.append(list(output))

    assert frames == [
        [palette.lookup(v) for v in (0.25, 0.5, 0.75, 0.0)],
        [palette.lookup(v) for v in (0.5, 0.75, 0.0, 0.25)],
    ]
