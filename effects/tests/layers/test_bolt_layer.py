import random

from effects.layers.bolt_layer import BoltLayer

# Longer than any idle or strike phase, so one update this long crosses one phase boundary.
_PAST_ANY_PHASE = 10.0


def _bolt() -> BoltLayer:
    random.seed(1551)
    return BoltLayer(0.25, hide_max=1.5, strike_duration_min=0.5, strike_duration_max=1.25)


def test_bolt_layer_adds_nothing_while_idle() -> None:
    values = [0.5] * 20

    _bolt().add_to(values, 20)

    assert values == [0.5] * 20


def test_bolt_layer_adds_light_while_it_strikes_and_none_inside_its_padding() -> None:
    bolt = _bolt()
    bolt.update(_PAST_ANY_PHASE)
    values = [0.0] * 40

    bolt.add_to(values, 40)

    lit = [i for i, v in enumerate(values) if v > 0.0]
    # The padding leaves a quarter of the strip dark on each side of the bolt.
    assert 0 < len(lit) <= 20
