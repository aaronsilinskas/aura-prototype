"""Tests for the RLGL motion helpers: ``linear_magnitude``, ``low_pass``, the
tuned threshold constants, ``moves_on_green``, ``RlglMotion`` (gravity
tracking, the per-phase resets, EMA smoothing) and the ``rlgl_motion``
get-or-create accessor.
"""

from __future__ import annotations

import pytest

from engine.input import AccelerationData
from engine.state import GameState, SceneControls, StateSlot
from engine.tests.helpers import SpyEffectControls
from packs.scenes.red_light_green_light.rules.helpers.rlgl_motion import (
    GREEN_MIN_MOTION_THRESHOLD,
    RED_MAX_MOTION_THRESHOLD,
    RlglMotion,
    linear_magnitude,
    low_pass,
    moves_on_green,
    rlgl_motion,
)

_G = AccelerationData.GRAVITY
_AT_REST = AccelerationData(x=0.0, y=0.0, z=_G)


def _make_state():
    return GameState(SpyEffectControls(), SceneControls())


def test_linear_magnitude_is_zero_when_acceleration_matches_gravity():
    accel = AccelerationData(x=0.0, y=0.0, z=_G)
    assert pytest.approx(0.0) == linear_magnitude(accel, 0.0, 0.0, _G)


def test_linear_magnitude_returns_distance_from_the_gravity_vector():
    accel = AccelerationData(x=3.0, y=4.0, z=_G)  # deviation (3, 4, 0) → 5.0
    assert pytest.approx(5.0) == linear_magnitude(accel, 0.0, 0.0, _G)


def test_linear_magnitude_is_orientation_independent():
    """The same physical motion reads the same whether aligned with or
    perpendicular to gravity — the whole point of subtracting gravity as a vector.
    """
    motion_m_per_s2 = 1.0
    along_gravity = AccelerationData(x=0.0, y=0.0, z=_G + motion_m_per_s2)
    across_gravity = AccelerationData(x=motion_m_per_s2, y=0.0, z=_G)

    parallel = linear_magnitude(along_gravity, 0.0, 0.0, _G)
    perpendicular = linear_magnitude(across_gravity, 0.0, 0.0, _G)

    assert pytest.approx(motion_m_per_s2) == parallel
    assert pytest.approx(motion_m_per_s2) == perpendicular


def test_low_pass_eases_toward_the_sample_by_the_factor():
    assert pytest.approx(1.0) == low_pass(0.0, 10.0, 0.1)


def test_low_pass_factor_of_one_snaps_to_the_sample():
    assert pytest.approx(5.0) == low_pass(99.0, 5.0, 1.0)


def test_low_pass_converges_to_a_held_sample():
    value = 0.0
    for _ in range(100):
        value = low_pass(value, _G, 0.1)
    assert pytest.approx(_G, abs=0.01) == value


def test_low_pass_decays_toward_zero_when_the_sample_stops():
    value = _G
    for _ in range(100):
        value = low_pass(value, 0.0, 0.1)
    assert pytest.approx(0.0, abs=0.01) == value


def test_red_threshold_is_stricter_than_green_move_threshold():
    """Red must catch the smallest twitch; green requires deliberate movement."""
    assert RED_MAX_MOTION_THRESHOLD < GREEN_MIN_MOTION_THRESHOLD


def test_green_min_threshold_is_tuned_to_two():
    """Lock the hand-tuned Green threshold so a change to it is deliberate."""
    assert pytest.approx(2.0) == GREEN_MIN_MOTION_THRESHOLD


def test_motion_exactly_at_the_green_move_threshold_counts_as_still():
    assert not moves_on_green(GREEN_MIN_MOTION_THRESHOLD)


def test_motion_above_the_green_move_threshold_counts_as_moving():
    assert moves_on_green(GREEN_MIN_MOTION_THRESHOLD + 0.01)


def test_first_update_seeds_gravity_and_reports_no_motion():
    """The first sample after construction seeds gravity rather than starting
    at zero, so a device held steady reads zero motion immediately.
    """
    motion = RlglMotion()

    ema = motion.update(_AT_REST, gravity_beta=0.1, motion_smoothing=1.0)

    assert pytest.approx(0.0) == ema


def test_update_reports_motion_relative_to_seeded_gravity():
    motion = RlglMotion()
    motion.update(_AT_REST, gravity_beta=0.0, motion_smoothing=1.0)

    moved = AccelerationData(x=0.0, y=0.0, z=_G + 2.0)
    ema = motion.update(moved, gravity_beta=0.0, motion_smoothing=1.0)

    assert pytest.approx(2.0) == ema


_PHASE_RESETS = [
    pytest.param(lambda motion: motion.reset_for_red(), id="red"),
    pytest.param(lambda motion: motion.reset_for_green(5.0), id="green"),
]


@pytest.mark.parametrize("reset", _PHASE_RESETS)
def test_phase_reset_reseeds_gravity_from_the_next_sample_instead_of_carrying_over(reset):
    motion = RlglMotion()
    motion.update(_AT_REST, gravity_beta=0.0, motion_smoothing=1.0)

    reset(motion)

    new_orientation = AccelerationData(x=_G, y=0.0, z=0.0)
    ema = motion.update(new_orientation, gravity_beta=0.0, motion_smoothing=1.0)

    # The new orientation is immediately treated as "at rest" — zero motion —
    # because gravity was re-seeded from it, not carried over from the old axis.
    assert pytest.approx(0.0) == ema


@pytest.mark.parametrize("reset", _PHASE_RESETS)
def test_phase_reset_clears_the_motion_ema(reset):
    motion = RlglMotion()
    motion.update(_AT_REST, gravity_beta=0.0, motion_smoothing=1.0)
    motion.update(AccelerationData(x=3.0, y=0.0, z=_G), gravity_beta=0.0, motion_smoothing=1.0)

    reset(motion)

    assert motion.ema == 0.0


def test_reset_for_green_counts_now_as_the_last_motion():
    motion = RlglMotion()

    motion.reset_for_green(5.0)

    assert motion.last_motion_time == 5.0


def test_update_smooths_motion_with_the_given_factor():
    motion = RlglMotion()
    motion.update(_AT_REST, gravity_beta=0.0, motion_smoothing=0.5)

    spike = AccelerationData(x=0.0, y=0.0, z=_G + 2.0)
    ema = motion.update(spike, gravity_beta=0.0, motion_smoothing=0.5)

    # low_pass(0.0, 2.0, 0.5) == 1.0
    assert pytest.approx(1.0) == ema


def test_rlgl_motion_caches_the_same_instance_across_calls():
    """Gravity and EMA tracking must persist across ticks, so the accessor
    must return the same instance rather than rebuilding it each time.
    """
    state = _make_state()

    first = rlgl_motion(state)
    second = rlgl_motion(state)

    assert first is second


def test_rlgl_motion_is_a_state_slot():
    """rlgl_motion must be a StateSlot so that the key, factory, and
    revalidate cast are owned in one place with no # type: ignore at
    call sites.
    """
    assert isinstance(rlgl_motion, StateSlot)
