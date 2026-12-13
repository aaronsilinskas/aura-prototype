"""A partial reading moves the running reception bar; leaving partial swaps it out.

Driven at the effect controls: the receiver rule runs against a real
``EffectManager``, with frames read from ``RecordingPixels``.
"""

from __future__ import annotations

from app.simulation import TICK
from engine.input import ButtonData, InputEvents
from engine.network import NetworkEvents
from engine.state import EffectReceipt, Scope
from engine.timer import Timer
from packs.scenes.ir_range_receiver.rules.helpers.ir_range_config import ir_range_config
from packs.scenes.ir_range_receiver.rules.helpers.reception_quality_meter import (
    COLOR_RED,
    COLOR_YELLOW,
)
from packs.scenes.ir_range_receiver.rules.receiver_rule import RULE
from packs.tests.effect_controls_helper import STRIP_PIXELS, SceneAtTheControls

_PERSONAL = Scope.PERSONAL.keys[0]
_SENSORS = InputEvents.Sensors(ButtonData(states={}))


def _receiving() -> SceneAtTheControls:
    return SceneAtTheControls("ir_range_receiver", [RULE], [_PERSONAL])


def _land(scene: SceneAtTheControls, *sequences: int) -> None:
    """Land one shot per sequence number, a tick apart, each followed by the heartbeat."""
    for sequence in sequences:
        scene.state.queue_event(NetworkEvents.IRReceived(bytes([sequence]), 1.0, 0))
        scene.state.queue_event(_SENSORS)
        scene.run.tick(TICK)
    scene.controls.update(Timer())


def _the_bar(scene: SceneAtTheControls) -> EffectReceipt | None:
    return scene.state.get_or_none("ir_range_bar", EffectReceipt)


def _yellow_to(lit: int) -> list[int]:
    return [COLOR_YELLOW] * lit + [0] * (STRIP_PIXELS - lit)


def test_a_new_partial_rate_sets_the_running_bar_without_rebuilding_it():
    scene = _receiving()
    _land(scene, 0, 2, 4)  # 3 of 5: a partial 0.6
    bar = _the_bar(scene)

    _land(scene, 5, 6, 7, 8, 9)  # 8 of 10: a partial 0.8

    assert bar is not None
    assert _the_bar(scene) is bar
    assert not bar.is_stopped()
    assert scene.frame(_PERSONAL) == _yellow_to(8)


def test_going_silent_replaces_the_bar_with_a_solid_red():
    scene = _receiving()
    _land(scene, 0, 2, 4)
    bar = _the_bar(scene)

    scene.state.queue_event(_SENSORS)
    scene.run.tick(ir_range_config(scene.state).silence_timeout + TICK)
    scene.controls.update(Timer())

    assert bar is not None
    assert bar.is_stopped()
    assert _the_bar(scene) is None
    assert scene.frame(_PERSONAL) == [COLOR_RED] * STRIP_PIXELS
