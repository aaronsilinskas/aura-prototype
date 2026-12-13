import random

from effects.effect import PixelBuffer
from effects.layers.add_samples_renderer import AddSamplesRenderer
from effects.layers.bolt_layer import BoltLayer
from effects.palette import PaletteLUT256
from effects.tests.layers.frame_memory import steady_frame_peak_bytes

# Longer than any idle or strike phase, so one update this long crosses one phase boundary.
_PAST_ANY_PHASE = 10.0


def _bolt() -> BoltLayer:
    random.seed(1551)
    return BoltLayer(0.25, hide_max=1.5, strike_duration_min=0.5, strike_duration_max=1.25)


def test_bolt_layer_adds_nothing_while_idle() -> None:
    values = [0.5] * 20

    _bolt().add_to(values, 20)

    assert values == [0.5] * 20


def _striking_frame(padding: float, count: int) -> list[float]:
    random.seed(1551)
    bolt = BoltLayer(padding, hide_max=1.5, strike_duration_min=0.5, strike_duration_max=1.25)
    bolt.update(_PAST_ANY_PHASE)
    values = [0.0] * count
    bolt.add_to(values, count)
    return values


def test_bolt_layer_adds_light_while_it_strikes() -> None:
    assert any(v > 0.0 for v in _striking_frame(0.25, 40))


def test_bolt_layer_with_a_quarter_padding_lights_at_most_half_the_strip() -> None:
    lit = [v for v in _striking_frame(0.25, 40) if v > 0.0]

    assert len(lit) <= 20


def test_bolt_layer_with_half_padding_stays_dark_while_it_strikes() -> None:
    assert _striking_frame(0.5, 40) == [0.0] * 40


def test_a_striking_bolt_frame_allocates_nothing_in_steady_state() -> None:
    bolt = _bolt()
    bolt.update(_PAST_ANY_PHASE)
    renderer = AddSamplesRenderer([bolt], PaletteLUT256(bytes([0, 0, 0, 0, 255, 255, 255, 255])))

    assert steady_frame_peak_bytes(renderer, PixelBuffer(1000)) < 1024
