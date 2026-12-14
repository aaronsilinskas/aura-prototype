"""The RLGL warning sting's own look: black to yellow, split 0.3 / 0.4 / 0.3
of its pulse duration, with no off phase.
"""

from __future__ import annotations

import pytest

from effects.effect import Effect, EffectVerb, PixelBuffer
from engine.effect_options import EffectOptionError
from packs.effects.basic.helpers.pulse_effect import PulseEffect
from packs.tests.effect_options_helper import build_declared, check_derived_look

_YELLOW = 0xFFFF00
_HALF_YELLOW = 0x7F7F00
_NEAR_YELLOW = 0xFAFA00  # 59/60 of the way to yellow


def _sting(options: dict[str, object], heard: list[EffectVerb] | None = None) -> Effect:
    listeners = [heard.append] if heard is not None else []
    return build_declared(
        "scene.warning_sting",
        options,
        scene="red_light_green_light",
        resolution=4,
        listeners=listeners,
    )


def _two_second_sting(heard: list[EffectVerb] | None = None) -> Effect:
    return _sting({"pulse_duration": 2.0}, heard)


def _color_at(effect: Effect, elapsed: float) -> int:
    assert effect.pixels is not None
    effect.pixels.update(elapsed)
    buf = PixelBuffer(4)
    effect.pixels.render(buf)
    return buf[0]


def test_warning_sting_starts_black() -> None:
    assert _color_at(_two_second_sting(), 0.0) == 0x000000


def test_warning_sting_brightens_over_the_first_three_tenths_of_the_pulse() -> None:
    assert _color_at(_two_second_sting(), 0.3) == _HALF_YELLOW
    assert _color_at(_two_second_sting(), 0.59) == _NEAR_YELLOW


def test_warning_sting_holds_full_yellow_through_the_middle_four_tenths_of_the_pulse() -> None:
    assert _color_at(_two_second_sting(), 0.61) == _YELLOW
    assert _color_at(_two_second_sting(), 1.39) == _YELLOW


def test_warning_sting_darkens_over_the_last_three_tenths_of_the_pulse() -> None:
    assert _color_at(_two_second_sting(), 1.41) == _NEAR_YELLOW
    assert _color_at(_two_second_sting(), 1.7) == _HALF_YELLOW


def test_warning_sting_brightens_the_next_pulse_straight_after_with_no_off_phase() -> None:
    assert _color_at(_two_second_sting(), 2.3) == _HALF_YELLOW


def test_warning_sting_peaks_once_per_pulse_three_tenths_in() -> None:
    heard: list[EffectVerb] = []
    effect = _two_second_sting(heard)
    assert effect.pixels is not None

    effect.pixels.update(0.59)
    assert heard == []
    effect.pixels.update(0.02)
    assert heard == [PulseEffect.PEAK]
    effect.pixels.update(1.98)
    assert heard == [PulseEffect.PEAK]
    effect.pixels.update(0.02)
    assert heard == [PulseEffect.PEAK, PulseEffect.PEAK]


@pytest.mark.parametrize("option", ["end_color", "off_duration"])
def test_warning_sting_exposes_none_of_the_pulses_color_or_phase_options(option: str) -> None:
    with pytest.raises(EffectOptionError) as excinfo:
        _sting({"pulse_duration": 2.0, option: 0})

    assert (excinfo.value.effect_name, excinfo.value.option) == ("scene.warning_sting", option)


def test_warning_sting_requires_its_pulse_duration() -> None:
    with pytest.raises(EffectOptionError) as excinfo:
        _sting({})

    assert excinfo.value.option == "pulse_duration"


@pytest.mark.parametrize("pulse_duration", [0.0, 0.1, 10.0, 60.0], ids=lambda d: f"{d} s")
def test_warning_sting_at_its_pulse_duration_limits_derives_a_look_basic_pulse_accepts(
    pulse_duration: float,
) -> None:
    options: dict[str, object] = {"pulse_duration": pulse_duration}

    check_derived_look("scene.warning_sting", options, scene="red_light_green_light")
    assert _sting(options).pixels is not None
