"""A hit moves Tag's hitpoints bar on the running effect, with no rebuild.

Driven at the effect controls: Tag's Playing and hit rules run against a real
``EffectManager``, with frames read from ``RecordingPixels``.
"""

from __future__ import annotations

from app.simulation import TICK
from engine.network import NetworkEvents
from engine.state import Scope
from engine.timer import Timer
from packs.scenes.tag.rules.helpers.phases import PHASE_PLAYING, tag_phase
from packs.scenes.tag.rules.helpers.tag_state import tag_state
from packs.scenes.tag.rules.hit_rule import RULE as HIT_RULE
from packs.scenes.tag.rules.playing_rule import RULE as PLAYING_RULE
from packs.scenes.tag.tests.helpers import GREEN, tag_shot
from packs.tests.effect_controls_helper import STRIP_PIXELS, SceneAtTheControls

_DAMAGE = 2
_PERSONAL = Scope.PERSONAL.keys[0]


def test_a_hit_sets_the_running_hitpoints_bar_without_rebuilding_it() -> None:
    scene = SceneAtTheControls("tag", [PLAYING_RULE, HIT_RULE], [_PERSONAL])
    state = scene.state
    settings = state.settings
    tag_phase(state).enter(PHASE_PLAYING, 0.0, 0)
    tag = tag_shot(
        settings.get_int("scene", "expected_team"),
        settings.get_int("scene", "expected_player"),
        damage=_DAMAGE,
    )
    state.queue_event(NetworkEvents.IRReceived(tag, 1.0, 0))
    scene.run.tick(TICK)  # Playing's on_enter starts the bar, then the first hit lands
    bar = tag_state(state).hitpoints_receipt

    state.queue_event(NetworkEvents.IRReceived(tag, 1.0, 0))
    scene.run.tick(TICK)
    scene.controls.update(Timer())

    assert bar is not None
    assert tag_state(state).hitpoints_receipt is bar
    assert not bar.is_stopped()
    starting = settings.get_int("scene", "starting_hitpoints")
    lit = STRIP_PIXELS - 2 * _DAMAGE * STRIP_PIXELS // starting
    assert scene.frame(_PERSONAL) == [GREEN] * lit + [0] * (STRIP_PIXELS - lit)
