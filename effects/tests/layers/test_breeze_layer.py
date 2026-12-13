from effects.layers.breeze_layer import BreezeLayer

# Longer than the initial delay, so one update this long starts the sweep.
_PAST_THE_DELAY = 1.0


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


def test_breeze_layer_adds_light_once_it_sweeps() -> None:
    breeze = _breeze()
    breeze.update(_PAST_THE_DELAY)
    breeze.update(1.0)
    values = [0.0] * 40

    breeze.add_to(values, 40)

    assert any(v > 0.0 for v in values)
