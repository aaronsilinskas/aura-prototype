"""A shot moves Tag's ammo bar on the running effect; the last one swaps the bar out.

Driven at the effect controls: Tag's Playing and shooting rules run against a
real ``EffectManager``, with frames read from ``RecordingPixels``.
"""

from __future__ import annotations

from app.simulation import TICK
from engine.input import ButtonData, InputEvents
from engine.state import Scope
from engine.timer import Timer
from packs.scenes.tag.rules.helpers.phases import PHASE_PLAYING, tag_phase
from packs.scenes.tag.rules.helpers.tag_state import tag_state
from packs.scenes.tag.rules.playing_rule import RULE as PLAYING_RULE
from packs.scenes.tag.rules.shooting_rule import RULE as SHOOTING_RULE
from packs.scenes.tag.tests.helpers import AMMO_AMBER
from packs.tests.effect_controls_helper import STRIP_PIXELS, SceneAtTheControls

_BUFF = Scope.Global.BUFF.keys[0]


def _playing() -> SceneAtTheControls:
    scene = SceneAtTheControls("tag", [PLAYING_RULE, SHOOTING_RULE], [_BUFF])
    tag_phase(scene.state).enter(PHASE_PLAYING, 0.0, 0)
    scene.state.queue_event(InputEvents.Sensors(ButtonData(states={})))
    scene.run.tick(TICK)  # Playing's on_enter starts the full ammo bar
    return scene


def _fire(scene: SceneAtTheControls) -> None:
    scene.state.queue_event(InputEvents.Sensors(ButtonData(states={"A": ButtonData.PRESSED})))
    scene.run.tick(TICK)
    scene.controls.update(Timer())


def test_a_shot_sets_the_running_ammo_bar_without_rebuilding_it():
    scene = _playing()
    bar = tag_state(scene.state).shot.ammo_bar

    _fire(scene)

    assert bar is not None
    assert tag_state(scene.state).shot.ammo_bar is bar
    assert not bar.is_stopped()
    max_ammo = scene.state.settings.get_int("scene", "max_ammo")
    lit = STRIP_PIXELS - STRIP_PIXELS // max_ammo
    assert scene.frame(_BUFF) == [AMMO_AMBER] * lit + [0] * (STRIP_PIXELS - lit)


def test_the_last_shot_replaces_the_ammo_bar_and_lets_its_receipt_go():
    scene = _playing()
    shot = tag_state(scene.state).shot
    bar = shot.ammo_bar
    shot.ammo = 1

    _fire(scene)

    assert bar is not None
    assert bar.is_stopped()
    assert shot.ammo_bar is None
