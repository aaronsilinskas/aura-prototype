"""A level-up moves the running level bar, with no rebuild.

Driven at the effect controls: the Ready and Level Up rules run against a real
``EffectManager``, with frames read from ``RecordingPixels``.
"""

from __future__ import annotations

from app.simulation import TICK
from engine.input import ButtonData, InputEvents
from engine.timer import Timer
from packs.scenes.red_light_green_light.rules.helpers.phases import (
    PHASE_LEVEL_UP,
    PHASE_READY,
    rlgl_phase,
)
from packs.scenes.red_light_green_light.rules.helpers.rlgl_config import rlgl_config
from packs.scenes.red_light_green_light.rules.helpers.rlgl_phase_state import rlgl_phase_state
from packs.scenes.red_light_green_light.rules.level_up_rule import RULE as LEVEL_UP_RULE
from packs.scenes.red_light_green_light.rules.ready_rule import RULE as READY_RULE
from packs.scenes.red_light_green_light.tests.helpers import LEVEL_BAR
from packs.tests.effect_controls_helper import STRIP_PIXELS, SceneAtTheControls

_AMBIENT = LEVEL_BAR.keys[0]
_WHITE = 0xFFFFFF


def test_a_level_up_sets_the_running_level_bar_without_rebuilding_it():
    scene = SceneAtTheControls("red_light_green_light", [READY_RULE, LEVEL_UP_RULE], [_AMBIENT])
    phase = rlgl_phase(scene.state)
    phase.enter(PHASE_READY, 0.0, 0)
    scene.state.queue_event(InputEvents.Sensors(ButtonData(states={"A": ButtonData.PRESSED})))
    scene.run.tick(TICK)  # Ready's on_enter, then A starts the game and its level bar
    bar = rlgl_phase_state(scene.state).level_bar

    phase.enter(PHASE_LEVEL_UP, scene.state.total, scene.state.dispatch_count)
    scene.state.queue_event(InputEvents.Sensors(ButtonData(states={})))
    scene.run.tick(TICK)
    scene.controls.update(Timer())

    assert bar is not None
    assert rlgl_phase_state(scene.state).level_bar is bar
    assert not bar.is_stopped()
    lit = 2 * STRIP_PIXELS // rlgl_config(scene.state).max_level
    assert scene.frame(_AMBIENT) == [_WHITE] * lit + [0] * (STRIP_PIXELS - lit)
