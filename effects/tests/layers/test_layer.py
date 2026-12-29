import importlib
import pkgutil
import random
from collections.abc import Callable

import pytest

import effects.layers
from effects.effect import PixelBuffer
from effects.layers.bolt_layer import BoltLayer
from effects.layers.breeze_layer import BreezeLayer
from effects.layers.drift_noise_layer import DriftNoiseLayer
from effects.layers.flame_layer import FlameLayer
from effects.layers.layer import Layer, ScrollableLayer
from effects.layers.progress_layer import ProgressLayer
from effects.layers.pulse_layer import PulseLayer
from effects.layers.renderer import LayerRenderer
from effects.layers.scroll import ScrollOffset
from effects.layers.scroll_layer import ScrollLayer
from effects.layers.shape_layer import ShapeLayer
from effects.layers.sparkle_layer import SparkleLayer
from effects.palette import PaletteLUT256
from effects.shape import Shape
from effects.tests.layers.frame_memory import steady_frame_peak_bytes

_BLACK_TO_WHITE = bytes([0, 0, 0, 0, 255, 255, 255, 255])


class _RampLayer(Layer):
    """Layer that adds a ramp from ``0.0`` to ``1.0`` and has only ``add_to``."""

    def update(self, elapsed: float) -> None:
        pass

    def add_to(self, values: list[float], count: int) -> None:
        for i in range(count):
            values[i] += i / (count - 1)


def test_layer_update_raises_not_implemented() -> None:
    layer = Layer()

    with pytest.raises(NotImplementedError):
        layer.update(0.016)


def test_layer_add_to_raises_not_implemented() -> None:
    layer = Layer()

    with pytest.raises(NotImplementedError):
        layer.add_to([0.0] * 10, 10)


def test_layer_default_fill_overwrites_the_count_with_what_add_to_adds() -> None:
    values = [9.0] * 6

    _RampLayer().fill(values, 5)

    assert values == [0.0, 0.25, 0.5, 0.75, 1.0, 9.0]


def test_layer_default_fill_allocates_nothing_per_frame() -> None:
    # A per-frame list of 1000 floats would cost over 8 KB.
    renderer = LayerRenderer(_RampLayer(), PaletteLUT256(_BLACK_TO_WHITE))

    assert steady_frame_peak_bytes(renderer, PixelBuffer(1000)) < 1024


class _ScrolledRampLayer(ScrollableLayer):
    """ScrollableLayer that adds each pixel's scrolled position and has only ``add_to_scrolled``."""

    def update(self, elapsed: float) -> None:
        pass

    def add_to_scrolled(self, values: list[float], count: int, offset: float) -> None:
        for i in range(count):
            values[i] += (i / count + offset) % 1.0


def test_scrollable_layer_default_add_to_adds_the_frame_unscrolled() -> None:
    values = [1.0] * 5

    _ScrolledRampLayer().add_to(values, 4)

    assert values == [1.0, 1.25, 1.5, 1.75, 1.0]


def test_scrollable_layer_default_fill_scrolled_overwrites_the_count() -> None:
    values = [9.0] * 5

    _ScrolledRampLayer().fill_scrolled(values, 4, 0.25)

    assert values == [0.25, 0.5, 0.75, 0.0, 9.0]


def _flame() -> Layer:
    return FlameLayer(spark_count=4, heat_rate=3.0, extra_cool_rate=0.5, resolution=30, spread=0.3)


def _bolt() -> Layer:
    return BoltLayer(0.1, hide_max=0.5, strike_duration_min=2.0, strike_duration_max=3.0)


def _breeze() -> Layer:
    return BreezeLayer(
        0.1,
        multiplier_end=1.0,
        hide_dur_min=0.1,
        hide_dur_max=0.2,
        sweep_dur_min=5.0,
        sweep_dur_max=6.0,
        initial_delay=0.0,
    )


def _sparkle() -> Layer:
    return SparkleLayer(sparkle_count=8, spawn_delay_rate=0.05, fade_in_rate=4.0, fade_out_rate=0.5)


_LAYERS: dict[type[Layer], Callable[[], Layer]] = {
    BoltLayer: _bolt,
    BreezeLayer: _breeze,
    DriftNoiseLayer: lambda: DriftNoiseLayer(12, drift_speed=0.3, amplitude=0.8),
    FlameLayer: _flame,
    ProgressLayer: lambda: ProgressLayer(0.43),
    PulseLayer: lambda: PulseLayer(0.5, 1.0, 1.0, 0.5),
    ScrollLayer: lambda: ScrollLayer(FlameLayer(4, 3.0, 0.5, 30, 0.3), ScrollOffset(0.7)),
    ShapeLayer: lambda: ShapeLayer(Shape.padded(0.1, Shape.centered_gradient())),
    SparkleLayer: _sparkle,
}


def _layer_classes_in(cls: type[Layer]) -> set[type[Layer]]:
    found = set()
    for sub in cls.__subclasses__():
        if sub.__module__.startswith("effects.layers."):
            found.add(sub)
        found |= _layer_classes_in(sub)
    return found


def test_every_layer_in_effects_layers_is_checked_against_its_add_to() -> None:
    for module in pkgutil.iter_modules(effects.layers.__path__):
        importlib.import_module(f"effects.layers.{module.name}")

    assert _layer_classes_in(Layer) - {ScrollableLayer} == set(_LAYERS)


def _layer_after_two_seconds(layer_class: type[Layer]) -> Layer:
    random.seed(1563)
    layer = _LAYERS[layer_class]()
    for _ in range(40):
        layer.update(0.05)
    return layer


@pytest.mark.parametrize("layer_class", _LAYERS, ids=lambda cls: cls.__name__)
@pytest.mark.parametrize("count", [7, 60])
def test_layer_fill_equals_zeroing_then_add_to(layer_class: type[Layer], count: int) -> None:
    layer = _layer_after_two_seconds(layer_class)
    filled = [-1.0] * count
    added = [0.0] * count

    layer.fill(filled, count)
    layer.add_to(added, count)

    assert max(added) > 0.1, "the frame is too dark to compare"
    assert filled == added


@pytest.mark.parametrize("layer_class", _LAYERS, ids=lambda cls: cls.__name__)
@pytest.mark.parametrize("count", [7, 60])
def test_layer_add_to_keeps_the_values_already_in_the_list(
    layer_class: type[Layer], count: int
) -> None:
    layer = _layer_after_two_seconds(layer_class)
    base = [0.25 + i / count for i in range(count)]
    frame = [0.0] * count
    added = list(base)

    layer.fill(frame, count)
    layer.add_to(added, count)

    assert max(frame) > 0.1, "the frame is too dark to compare"
    assert added == pytest.approx([b + v for b, v in zip(base, frame, strict=True)])
