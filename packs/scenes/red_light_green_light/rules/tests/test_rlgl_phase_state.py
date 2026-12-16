"""Tests for ``RlglPhaseState`` -- Game Level state and the
``rlgl_phase_state`` get-or-create accessor.
"""

from __future__ import annotations

from engine.state import GameState, SceneControls, StateSlot
from engine.tests.helpers import SpyEffectControls
from packs.scenes.red_light_green_light.rules.helpers.rlgl_phase_state import (
    RlglPhaseState,
    rlgl_phase_state,
)


def _make_state():
    return GameState(SpyEffectControls(), SceneControls())


def test_new_phase_state_starts_at_level_one():
    """A freshly constructed phase state begins at level 1 -- the bootstrap
    state the Ready phase's first entry expects.
    """
    phase_state = RlglPhaseState()

    assert phase_state.level == 1


def test_rlgl_phase_state_caches_the_same_instance_across_calls():
    """Game Level state must persist across ticks, so the accessor
    must return the same instance rather than rebuilding it each time.
    """
    state = _make_state()

    first = rlgl_phase_state(state)
    second = rlgl_phase_state(state)

    assert first is second


def test_rlgl_phase_state_is_a_state_slot():
    """rlgl_phase_state must be a StateSlot so that the key, factory,
    and revalidate cast are owned in one place with no # type: ignore at
    call sites.
    """
    assert isinstance(rlgl_phase_state, StateSlot)
