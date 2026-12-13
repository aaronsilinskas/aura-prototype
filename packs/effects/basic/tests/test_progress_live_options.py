"""``EffectReceipt.set_option`` changes a live Effect option on the running effect.

Driven like a rule, through the effect controls, over the real ``basic`` pack,
with frames read from the Simulated device's ``RecordingPixels``.
"""

from __future__ import annotations

import pytest

from engine.effect_options import EffectOptionError
from engine.effects.admin import SceneView
from engine.effects.manager import EffectManager
from engine.namespace import ActiveSceneNamespace
from engine.state import EffectReceipt, Scope
from engine.timer import Timer
from hardware.simulated.simulated_parts import RecordingPixels
from packs.tests.frame_hashes import scan

_PIXELS = 10
_GREEN = 0x00FF00
_RED = 0xFF0000

_CATALOG = scan()


@pytest.fixture
def strip() -> RecordingPixels:
    return RecordingPixels({Scope.PERSONAL.keys[0]: range(_PIXELS)})


def _view() -> SceneView:
    return SceneView(None, {}, frozenset(_CATALOG.effect_registry.names()))


@pytest.fixture
def controls(strip: RecordingPixels) -> EffectManager:
    manager = EffectManager(
        ActiveSceneNamespace(_CATALOG.effect_registry, _CATALOG.pack_sounds), [strip]
    )
    manager.enter_boot_scene(_view())
    return manager


def _frame(controls: EffectManager, strip: RecordingPixels) -> list[int]:
    timer = Timer()
    timer.elapsed = 1 / 60
    controls.update(timer)
    return strip.frames[Scope.PERSONAL.keys[0]]


def _bar(lit: int, color: int) -> list[int]:
    return [color] * lit + [0] * (_PIXELS - lit)


def _progress_bar(controls: EffectManager, progress: float = 0.5) -> EffectReceipt:
    return controls.set_effect(
        Scope.PERSONAL, "basic.progress", {"progress": progress, "color": _GREEN}
    )


def test_setting_live_progress_moves_the_fill_on_the_next_frame(controls, strip) -> None:
    receipt = _progress_bar(controls)
    _frame(controls, strip)

    receipt.set_option("progress", 0.3)

    assert _frame(controls, strip) == _bar(3, _GREEN)


def test_two_live_options_set_in_one_tick_both_show_in_the_next_frame(controls, strip) -> None:
    receipt = _progress_bar(controls)
    _frame(controls, strip)

    receipt.set_option("progress", 0.7)
    receipt.set_option("color", _RED)

    assert _frame(controls, strip) == _bar(7, _RED)


def test_an_int_progress_is_accepted_as_a_float(controls, strip) -> None:
    receipt = _progress_bar(controls)

    receipt.set_option("progress", 1)

    assert _frame(controls, strip) == _bar(_PIXELS, _GREEN)


@pytest.mark.parametrize(
    ("value", "lit"), [(1.0000001, _PIXELS), (-0.2, 0)], ids=["above max", "below min"]
)
def test_an_out_of_range_value_clamps_at_build_and_at_set_option_alike(
    controls, strip, value: float, lit: int
) -> None:
    _progress_bar(controls, value)
    at_build = _frame(controls, strip)

    receipt = _progress_bar(controls)
    receipt.set_option("progress", value)

    assert at_build == _frame(controls, strip) == _bar(lit, _GREEN)


@pytest.mark.parametrize(
    ("effect", "options", "option", "live"),
    [
        pytest.param("basic.pulse", {}, "start_color", (), id="effect with no live options"),
        pytest.param("basic.progress", {}, "colour", ("color", "progress"), id="unknown name"),
        pytest.param("basic.progress", {}, "level", ("color", "progress"), id="build-time level"),
        pytest.param("basic.solid", {}, "color", (), id="build-time option"),
    ],
)
def test_set_option_on_an_option_that_is_not_live_raises_listing_the_live_options(
    controls, effect: str, options: dict[str, object], option: str, live: tuple[str, ...]
) -> None:
    receipt = controls.set_effect(Scope.PERSONAL, effect, options)

    with pytest.raises(EffectOptionError) as excinfo:
        receipt.set_option(option, 1)

    error = excinfo.value
    assert (error.effect_name, error.option, error.declared) == (effect, option, live)


@pytest.mark.parametrize("value", ["full", float("nan")], ids=["a str", "nan"])
def test_set_option_of_a_value_it_cannot_take_raises_and_leaves_the_fill(
    controls, strip, value: object
) -> None:
    receipt = _progress_bar(controls)

    with pytest.raises(EffectOptionError) as excinfo:
        receipt.set_option("progress", value)

    assert excinfo.value.option == "progress"
    assert _frame(controls, strip) == _bar(5, _GREEN)


def test_set_option_on_a_stopped_receipt_does_nothing(controls, strip) -> None:
    old = _progress_bar(controls)
    _progress_bar(controls, 0.2)  # replaces it, stopping the old receipt
    assert old.is_stopped()

    old.set_option("progress", 1.0)

    assert _frame(controls, strip) == _bar(2, _GREEN)


def test_an_unknown_name_still_raises_on_a_stopped_receipt(controls) -> None:
    receipt = _progress_bar(controls)
    receipt.stop()

    with pytest.raises(EffectOptionError):
        receipt.set_option("colour", _RED)


def test_set_option_reaches_an_effect_held_under_an_overlay(controls, strip) -> None:
    receipt = _progress_bar(controls)
    held = controls.cover(_view())

    receipt.set_option("progress", 0.8)
    controls.uncover(held, _view())

    assert _frame(controls, strip) == _bar(8, _GREEN)
