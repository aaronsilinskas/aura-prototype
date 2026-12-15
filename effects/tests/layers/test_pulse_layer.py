import pytest

from effects.effect import PixelBuffer
from effects.layers.pulse_layer import PulseLayer
from effects.layers.renderer import LayerRenderer
from effects.palette import PaletteLUT256
from effects.tests.layers.frame_memory import steady_frame_peak_bytes


def _brightness(layer: PulseLayer) -> float:
    values = [-1.0]
    layer.fill(values, 1)
    return values[0]


def _layer(
    brighten: float = 0.5,
    on: float = 0.5,
    darken: float = 0.5,
    off: float = 0.5,
) -> PulseLayer:
    return PulseLayer(brighten, on, darken, off)


def test_pulse_layer_is_dark_before_first_update() -> None:
    layer = _layer()
    assert _brightness(layer) == pytest.approx(0.0)


def test_pulse_layer_brighten_phase_interpolates_brightness_linearly() -> None:
    layer = _layer(brighten=0.5)
    layer.update(0.25)  # t = 0.5 → brightness = 0.5
    assert _brightness(layer) == pytest.approx(0.5)


def test_pulse_layer_at_end_of_brighten_returns_full_brightness() -> None:
    layer = _layer(brighten=0.5)
    layer.update(0.5)
    assert _brightness(layer) == pytest.approx(1.0)


def test_pulse_layer_on_phase_holds_full_brightness() -> None:
    layer = _layer(brighten=0.5, on=0.5)
    layer.update(0.75)  # mid-ON
    assert _brightness(layer) == pytest.approx(1.0)


def test_pulse_layer_darken_phase_interpolates_brightness_back_to_zero() -> None:
    layer = _layer(brighten=0.5, on=0.5, darken=0.5)
    layer.update(1.25)  # mid-darken → t = 0.5 → brightness = 0.5
    assert _brightness(layer) == pytest.approx(0.5)


def test_pulse_layer_off_phase_returns_zero_brightness() -> None:
    layer = _layer(brighten=0.5, on=0.5, darken=0.5, off=0.5)
    layer.update(1.75)  # mid-OFF
    assert _brightness(layer) == pytest.approx(0.0)


def test_pulse_layer_update_wraps_after_full_cycle() -> None:
    layer_a = _layer()
    layer_a.update(0.25)

    layer_b = _layer()
    layer_b.update(2.25)  # full cycle (2.0) + 0.25

    assert _brightness(layer_a) == pytest.approx(_brightness(layer_b))


def test_pulse_layer_darken_brightness_is_correct_when_off_duration_is_zero() -> None:
    layer = _layer(brighten=0.5, on=0.5, darken=0.5, off=0.0)
    # cycle = 1.5 s; at t=1.4 (near end of DARKEN): t=(1.4-1.0)/0.5=0.8 → brightness=0.2
    layer.update(1.4)
    assert _brightness(layer) == pytest.approx(0.2)


@pytest.mark.parametrize(
    ("elapsed", "brightness"),
    [
        (0.1, 0.5),  # halfway through brighten (0.2 s)
        (0.5, 1.0),  # on, which ends 0.6 s in
        (0.75, 0.5),  # halfway through darken (0.6 s to 0.9 s)
        (0.95, 0.0),  # off, the last 0.1 s of the 1.0 s cycle
        (1.1, 0.5),  # halfway through the next cycle's brighten
    ],
)
def test_pulse_layer_phases_follow_their_own_durations(elapsed: float, brightness: float) -> None:
    layer = _layer(brighten=0.2, on=0.4, darken=0.3, off=0.1)
    layer.update(elapsed)
    assert _brightness(layer) == pytest.approx(brightness)


def test_pulse_layer_update_with_zero_elapsed_does_not_advance_phase() -> None:
    layer = _layer(brighten=0.5)
    layer.update(0.0)
    assert _brightness(layer) == pytest.approx(0.0)


def test_pulse_layer_fills_every_pixel_with_the_brightness() -> None:
    layer = _layer()
    layer.update(0.25)
    values = [-1.0] * 12

    layer.fill(values, 10)

    assert values == [0.5] * 10 + [-1.0] * 2


def test_pulse_layer_adds_the_brightness_to_every_pixel() -> None:
    layer = _layer()
    layer.update(0.25)
    values = [0.25] * 4

    layer.add_to(values, 4)

    assert values == [0.75] * 4


def test_a_pulse_frame_allocates_nothing_in_steady_state() -> None:
    layer = _layer()
    layer.update(0.25)
    renderer = LayerRenderer(layer, PaletteLUT256(bytes([0, 0, 0, 0, 255, 255, 255, 255])))

    assert steady_frame_peak_bytes(renderer, PixelBuffer(1000)) < 1024


@pytest.mark.parametrize(
    ("brighten", "on", "darken", "off"),
    [
        (-0.1, 0.5, 0.5, 0.5),
        (0.5, -0.1, 0.5, 0.5),
        (0.5, 0.5, -0.1, 0.5),
        (0.5, 0.5, 0.5, -0.1),
    ],
)
def test_pulse_layer_rejects_a_negative_duration(
    brighten: float, on: float, darken: float, off: float
) -> None:
    with pytest.raises(ValueError, match="Pulse durations must be non-negative"):
        PulseLayer(brighten, on, darken, off)


def test_pulse_layer_rejects_an_all_zero_cycle() -> None:
    with pytest.raises(ValueError, match="At least one pulse phase duration must be non-zero"):
        PulseLayer(0.0, 0.0, 0.0, 0.0)
