from effects.effect import PixelBuffer
from effects.layers.add_samples_renderer import AddSamplesRenderer
from effects.layers.breeze_layer import BreezeLayer
from effects.palette import PaletteLUT256
from effects.tests.layers.frame_memory import steady_frame_peak_bytes

# Longer than the initial delay, so one update this long starts the sweep.
_PAST_THE_DELAY = 1.0
# Part way into the sweep, which starts at no brightness and fades in.
_INTO_THE_SWEEP = 1.0


def _breeze() -> BreezeLayer:
    return BreezeLayer(
        0.3,
        multiplier_end=1.0,
        hide_dur_min=0.5,
        hide_dur_max=1.0,
        sweep_dur_min=2.0,
        sweep_dur_max=2.5,
        initial_delay=0.5,
    )


def test_breeze_layer_adds_nothing_while_idle() -> None:
    values = [0.5] * 20

    _breeze().add_to(values, 20)

    assert values == [0.5] * 20


def test_breeze_layer_adds_light_part_way_into_its_sweep() -> None:
    breeze = _breeze()
    breeze.update(_PAST_THE_DELAY)
    breeze.update(_INTO_THE_SWEEP)
    values = [0.0] * 40

    breeze.add_to(values, 40)

    assert any(v > 0.0 for v in values)


def test_a_sweeping_breeze_frame_allocates_nothing_in_steady_state() -> None:
    breeze = _breeze()
    breeze.update(_PAST_THE_DELAY)
    breeze.update(_INTO_THE_SWEEP)
    renderer = AddSamplesRenderer([breeze], PaletteLUT256(bytes([0, 0, 0, 0, 255, 255, 255, 255])))

    assert steady_frame_peak_bytes(renderer, PixelBuffer(1000)) < 1024
