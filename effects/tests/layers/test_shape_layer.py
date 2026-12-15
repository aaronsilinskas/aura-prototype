import pytest

from effects.layers.shape_layer import ShapeLayer


def _filled(layer: ShapeLayer, count: int) -> list[float]:
    values = [0.0] * count
    layer.fill(values, count)
    return values


def test_shape_layer_fills_each_pixel_with_the_shape_at_its_position() -> None:
    layer = ShapeLayer(lambda pos: pos)

    assert _filled(layer, 4) == [0.0, 0.25, 0.5, 0.75]


def test_shape_layer_caps_values_above_one_at_one() -> None:
    layer = ShapeLayer(lambda pos: 2.0)

    assert _filled(layer, 3) == [1.0, 1.0, 1.0]


def test_shape_layer_keeps_values_at_or_below_one() -> None:
    layer = ShapeLayer(lambda pos: 0.8)

    assert _filled(layer, 3) == [0.8, 0.8, 0.8]


def test_shape_layer_fill_scrolled_shifts_each_position_and_wraps_past_one() -> None:
    layer = ShapeLayer(lambda pos: pos)
    values = [0.0] * 4

    layer.fill_scrolled(values, 4, 0.5)

    assert values == pytest.approx([0.5, 0.75, 0.0, 0.25])


def test_shape_layer_update_does_not_change_the_frame() -> None:
    layer = ShapeLayer(lambda pos: pos)
    before = _filled(layer, 4)

    layer.update(1.0)

    assert _filled(layer, 4) == before
