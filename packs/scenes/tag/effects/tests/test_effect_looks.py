"""The looks Tag's wrapper effects fix, which expose none of their base's options."""

from __future__ import annotations

import pytest

from effects.effect import Effect, PixelBuffer
from engine.effect_options import EffectOptionError
from packs.tests.effect_options_helper import build_declared, check_derived_look


def _build(effect: str, options: dict[str, object] | None = None) -> Effect:
    return build_declared(effect, options, scene="tag", resolution=4)


def _render(effect: Effect, elapsed: float = 0.0) -> list[int]:
    assert effect.pixels is not None
    effect.pixels.update(elapsed)
    buf = PixelBuffer(4)
    effect.pixels.render(buf)
    return list(buf)


def test_fire_shot_flashes_white() -> None:
    assert _render(_build("scene.fire_shot")) == [0xFFFFFF] * 4


def test_ammo_empty_peaks_red() -> None:
    assert _render(_build("scene.ammo_empty"), elapsed=0.6) == [0xFF0000] * 4


def test_hit_pulses_black_to_white() -> None:
    effect = _build("scene.hit")

    assert _render(effect) == [0x000000] * 4
    assert _render(effect, elapsed=0.75) == [0xFFFFFF] * 4


@pytest.mark.parametrize(
    ("effect", "options"),
    [
        pytest.param("scene.fire_shot", {"color": 0x00FF00}, id="fire_shot color"),
        pytest.param("scene.ammo_empty", {"end_color": 0x00FF00}, id="ammo_empty end_color"),
        pytest.param("scene.hit", {"start_color": 0x00FF00}, id="hit start_color"),
        pytest.param(
            "scene.warning_pulse",
            {"pulse_duration": 2.0, "off_duration": 5.0},
            id="warning_pulse off_duration",
        ),
    ],
)
def test_a_wrapper_rejects_an_option_of_its_inner_effect_it_does_not_expose(
    effect: str, options: dict[str, object]
) -> None:
    with pytest.raises(EffectOptionError) as excinfo:
        _build(effect, options)

    assert excinfo.value.effect_name == effect


@pytest.mark.parametrize("effect", ["scene.warning_pulse", "scene.reload"])
def test_an_effect_with_a_required_option_raises_when_it_is_missing(effect: str) -> None:
    with pytest.raises(EffectOptionError, match="required"):
        _build(effect)


def _warning_pulse(options: dict[str, object]) -> Effect:
    return _build("scene.warning_pulse", options)


_HALF_GRAY = [0x7F7F7F] * 4
_WHITE = [0xFFFFFF] * 4


def test_warning_pulse_fades_from_black_to_white() -> None:
    effect = _warning_pulse({"pulse_duration": 0.6})

    assert _render(effect) == [0x000000] * 4
    assert _render(effect, elapsed=0.3) == _WHITE


def test_warning_pulse_spends_half_its_duration_brightening_and_half_darkening() -> None:
    two_seconds: dict[str, object] = {"pulse_duration": 2.0}

    assert _render(_warning_pulse(two_seconds), elapsed=0.5) == _HALF_GRAY
    assert _render(_warning_pulse(two_seconds), elapsed=1.0) == _WHITE
    assert _render(_warning_pulse(two_seconds), elapsed=1.5) == _HALF_GRAY


@pytest.mark.parametrize("pulse_duration", [0.0, 0.1, 10.0, 60.0], ids=lambda d: f"{d} s")
def test_warning_pulse_at_its_pulse_duration_limits_derives_a_look_basic_pulse_accepts(
    pulse_duration: float,
) -> None:
    options: dict[str, object] = {"pulse_duration": pulse_duration}

    check_derived_look("scene.warning_pulse", options, scene="tag")
    assert _warning_pulse(options).pixels is not None
