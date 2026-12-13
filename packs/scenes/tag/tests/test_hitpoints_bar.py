"""A hit moves Tag's hitpoints bar on the running effect, with no rebuild.

Driven at the effect controls: Tag's Playing and hit rules run against a real
``EffectManager`` over the ``packs/`` tree, with frames read from the
Simulated device's ``RecordingPixels``.
"""

from __future__ import annotations

from app.simulation import TICK
from engine.effects.admin import SceneView
from engine.effects.manager import EffectManager
from engine.namespace import ActiveSceneNamespace
from engine.network import NetworkEvents
from engine.state import GameState, SceneControls, SceneRun, Scope
from engine.timer import Timer
from hardware.simulated.simulated_parts import RecordingPixels
from packs.scenes.tag.rules.helpers.phases import PHASE_PLAYING, tag_phase
from packs.scenes.tag.rules.helpers.tag_state import tag_state
from packs.scenes.tag.rules.hit_rule import RULE as HIT_RULE
from packs.scenes.tag.rules.playing_rule import RULE as PLAYING_RULE
from packs.scenes.tag.tests.helpers import GREEN, tag_shot
from packs.tests.frame_hashes import scan

_PIXELS = 10
_DAMAGE = 2
_PERSONAL = Scope.PERSONAL.keys[0]


def test_a_hit_sets_the_running_hitpoints_bar_without_rebuilding_it() -> None:
    catalog = scan()
    scene = catalog.scene_registry.get("tag")
    settings = scene.settings
    strip = RecordingPixels({_PERSONAL: range(_PIXELS)})
    controls = EffectManager(
        ActiveSceneNamespace(catalog.effect_registry, catalog.pack_sounds), [strip]
    )
    controls.enter_boot_scene(
        SceneView(
            scene.local_effect_registry,
            scene.local_sound_map,
            frozenset(catalog.effect_registry.names()),
        )
    )
    state = GameState(controls, SceneControls(), settings=settings)
    run = SceneRun(state, [PLAYING_RULE, HIT_RULE])
    tag_phase(state).enter(PHASE_PLAYING, 0.0, 0)
    tag = tag_shot(
        settings.get_int("scene", "expected_team"),
        settings.get_int("scene", "expected_player"),
        damage=_DAMAGE,
    )
    state.queue_event(NetworkEvents.IRReceived(tag, 1.0, 0))
    run.tick(TICK)  # Playing's on_enter starts the bar, then the first hit lands
    bar = tag_state(state).hitpoints_receipt

    state.queue_event(NetworkEvents.IRReceived(tag, 1.0, 0))
    run.tick(TICK)
    controls.update(Timer())

    assert bar is not None
    assert tag_state(state).hitpoints_receipt is bar
    assert not bar.is_stopped()
    lit = _PIXELS - 2 * _DAMAGE * _PIXELS // settings.get_int("scene", "starting_hitpoints")
    assert strip.frames[_PERSONAL] == [GREEN] * lit + [0] * (_PIXELS - lit)
