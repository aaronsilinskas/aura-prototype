import random

import pytest

from effects.effect import PixelBuffer
from effects.layers.flame_layer import FlameLayer
from effects.layers.renderer import LayerRenderer
from effects.palette import PaletteLUT256
from effects.tests.layers.frame_memory import steady_frame_peak_bytes


def _frame(layer: FlameLayer, count: int) -> list[float]:
    values = [-1.0] * count
    layer.fill(values, count)
    return values


def test_flame_layer_fills_values_in_unit_range_before_update() -> None:
    layer = FlameLayer(spark_count=3, heat_rate=2.0, extra_cool_rate=0.5, resolution=20, spread=0.3)

    for i, v in enumerate(_frame(layer, 30)):
        assert 0.0 <= v <= 1.0, f"pixel {i} = {v} out of range"


def test_flame_layer_fills_values_in_unit_range_after_updates() -> None:
    layer = FlameLayer(spark_count=3, heat_rate=2.0, extra_cool_rate=0.5, resolution=20, spread=0.3)
    for _ in range(30):
        layer.update(0.016)

    for i, v in enumerate(_frame(layer, 30)):
        assert 0.0 <= v <= 1.0, f"pixel {i} = {v} out of range"


def test_flame_layer_values_vary_across_pixels_after_update() -> None:
    layer = FlameLayer(spark_count=3, heat_rate=2.0, extra_cool_rate=0.1, resolution=20, spread=0.3)
    for _ in range(60):
        layer.update(0.016)

    values = _frame(layer, 20)

    assert max(values) > min(values), "all values identical — flame simulation not running"


def test_flame_layer_produces_nonzero_heat_after_sustained_updates() -> None:
    layer = FlameLayer(spark_count=3, heat_rate=5.0, extra_cool_rate=0.1, resolution=20, spread=0.3)
    for _ in range(60):
        layer.update(0.016)

    assert any(v > 0.0 for v in _frame(layer, 20)), "no heat after sustained updates"


def test_flame_layer_with_zero_spread_fills_values_in_unit_range() -> None:
    layer = FlameLayer(spark_count=2, heat_rate=2.0, extra_cool_rate=0.5, resolution=10, spread=0.0)
    for _ in range(10):
        layer.update(0.016)

    for v in _frame(layer, 10):
        assert 0.0 <= v <= 1.0


def _run_recorded_flame() -> FlameLayer:
    random.seed(1530)
    layer = FlameLayer(
        spark_count=10, heat_rate=1.4, extra_cool_rate=0.1, resolution=60, spread=0.3
    )
    for frame in range(300):
        layer.update(0.03 + 0.01 * (frame % 7))
    return layer


def test_flame_layer_output_matches_the_recorded_flame_for_a_seed() -> None:
    layer = _run_recorded_flame()

    values = [round(v, 6) for v in _frame(layer, 20)]

    # Recorded from the FlameLayer that tested each cell against its spark set.
    assert values == [
        0.762467, 1.0, 1.0, 0.248889, 0.149333, 0.087111, 0.087111, 0.634667, 0.481733,
        0.136889, 0.992956, 0.149333, 0.149333, 0.452911, 0.299889, 0.112, 0.149333,
        0.174222, 0.174222, 0.174222,
    ]  # fmt: skip


def test_flame_layer_consumes_the_same_random_draws_as_the_recorded_flame() -> None:
    _run_recorded_flame()

    assert random.random() == 0.9300778055490556


def test_a_flame_frame_through_its_renderer_allocates_nothing_in_steady_state() -> None:
    layer = FlameLayer(spark_count=5, heat_rate=1.3, extra_cool_rate=0.1, resolution=60, spread=0.3)
    layer.update(0.5)
    renderer = LayerRenderer(layer, PaletteLUT256(bytes([0, 0, 0, 0, 255, 255, 255, 255])))

    assert steady_frame_peak_bytes(renderer, PixelBuffer(1000)) < 1024


def test_flame_layer_fill_scrolled_by_whole_pixels_shifts_the_frame_by_as_many_pixels():
    random.seed(3)
    layer = FlameLayer(spark_count=4, heat_rate=0.5, extra_cool_rate=0.0, resolution=16, spread=0.5)
    for _ in range(10):
        layer.update(0.05)
    frame = [0.0] * 16
    scrolled = [0.0] * 16

    layer.fill(frame, 16)
    layer.fill_scrolled(scrolled, 16, 0.25)

    assert scrolled == pytest.approx(frame[4:] + frame[:4])
