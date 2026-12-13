import random

import pytest

from effects.effect import PixelBuffer
from effects.layers.renderer import LayerRenderer
from effects.layers.sparkle_layer import SparkleLayer
from effects.palette import PaletteLUT256
from effects.tests.layers.frame_memory import steady_frame_peak_bytes


def _frame(layer: SparkleLayer, count: int) -> list[float]:
    values = [-1.0] * count
    layer.fill(values, count)
    return values


def _lit_sparkle(position: float) -> SparkleLayer:
    """One sparkle at full intensity, at normalised *position*."""
    layer = SparkleLayer(
        sparkle_count=1,
        spawn_delay_rate=0.0,  # zero delay → spawns on the first update
        fade_in_rate=100.0,  # instant fade-in
        fade_out_rate=0.001,  # very slow fade-out → stays bright
    )
    # First update: IDLE → FADE_IN (intensity still 0); second: FADE_IN → FADE_OUT at full.
    layer.update(0.016)
    layer.update(0.016)
    layer._slot_pos[0] = position
    return layer


def test_sparkle_layer_fills_zeros_before_first_spawn() -> None:
    # spawn_delay_rate=100.0 means slots stay idle far longer than our test runs
    layer = SparkleLayer(
        sparkle_count=3,
        spawn_delay_rate=100.0,
        fade_in_rate=1.0,
        fade_out_rate=1.0,
    )

    assert _frame(layer, 10) == [0.0] * 10


def test_sparkle_layer_lights_pixels_after_spawn() -> None:
    # spawn_delay_rate=0.05 with 30 × 0.016 s updates → ~0.48 s total
    layer = SparkleLayer(
        sparkle_count=3,
        spawn_delay_rate=0.05,
        fade_in_rate=10.0,  # fast fade-in to guarantee visible intensity
        fade_out_rate=0.1,
    )
    for _ in range(30):
        layer.update(0.016)

    assert any(v > 0.0 for v in _frame(layer, 20)), "no lit pixel after spawn"


def test_sparkle_layer_lights_the_pixels_within_one_pixel_with_linear_falloff() -> None:
    # Pixel 10.25 of 20: pixel 10 is 0.25 away, pixel 11 is 0.75 away.
    values = _frame(_lit_sparkle(10.25 / 20), 20)

    assert values[10] == pytest.approx(0.75)
    assert values[11] == pytest.approx(0.25)
    assert [i for i, v in enumerate(values) if v != 0.0] == [10, 11]


@pytest.mark.parametrize("position", [0.0, 0.999])
def test_sparkle_layer_at_either_end_of_the_strip_lights_only_pixels_on_it(position: float) -> None:
    values = _frame(_lit_sparkle(position), 20)

    assert len(values) == 20
    assert max(values) > 0.0


def test_sparkle_layer_fills_only_the_count_it_is_given() -> None:
    values = [-1.0] * 30

    _lit_sparkle(0.5).fill(values, 20)

    assert values[20:] == [-1.0] * 10


def test_sparkle_layer_adds_its_frame_to_the_values() -> None:
    layer = _lit_sparkle(10.25 / 20)
    values = [0.5] * 20

    layer.add_to(values, 20)

    assert values[10] == pytest.approx(1.25)
    assert values[11] == pytest.approx(0.75)
    assert values[9] == 0.5


def test_a_sparkle_frame_allocates_nothing_in_steady_state() -> None:
    random.seed(1552)
    layer = SparkleLayer(
        sparkle_count=10,
        spawn_delay_rate=0.05,
        fade_in_rate=4.0,
        fade_out_rate=0.1,
    )
    for _ in range(40):
        layer.update(0.016)
    renderer = LayerRenderer(layer, PaletteLUT256(bytes([0, 0, 0, 0, 255, 255, 255, 255])))

    assert steady_frame_peak_bytes(renderer, PixelBuffer(1000)) < 1024
