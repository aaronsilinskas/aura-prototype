"""A new sensor reading moves and recolours the running axis bars, with no rebuild.

Driven at the effect controls: the motion and magnetic rules run against a
real ``EffectManager``, with frames read from ``RecordingPixels``.
"""

from __future__ import annotations

import pytest

from app.simulation import TICK
from engine.input import AccelerationData, ButtonData, InputEvents, MagneticData
from engine.state import Scope
from engine.timer import Timer
from packs.scenes.hardware_test.rules.helpers.axis_bars import axis_bars
from packs.scenes.hardware_test.rules.helpers.phases import (
    MODE_ACCELEROMETER,
    MODE_MAGNETOMETER,
    hw_phase,
)
from packs.scenes.hardware_test.rules.magnetic_rule import MAG_MAX
from packs.scenes.hardware_test.rules.magnetic_rule import RULE as MAGNETIC_RULE
from packs.scenes.hardware_test.rules.motion_rule import ACCEL_MAX
from packs.scenes.hardware_test.rules.motion_rule import RULE as MOTION_RULE
from packs.scenes.hardware_test.tests.helpers import CYAN, GREEN, YELLOW
from packs.tests.effect_controls_helper import STRIP_PIXELS, SceneAtTheControls

_X = Scope.PERSONAL.keys[0]
_Y = Scope.DIRECTIONAL.keys[0]
_Z = Scope.Global.ALL.keys


@pytest.mark.parametrize(
    ("mode", "full_scale"),
    [(MODE_ACCELEROMETER, ACCEL_MAX), (MODE_MAGNETOMETER, MAG_MAX)],
    ids=["accelerometer", "magnetometer"],
)
def test_a_new_reading_sets_the_running_axis_bars_without_rebuilding_them(mode, full_scale):
    scene = SceneAtTheControls("hardware_test", [MOTION_RULE, MAGNETIC_RULE], [_X, _Y, *_Z])
    hw_phase(scene.state).enter(mode, 0.0, 0)
    acceleration = AccelerationData()
    magnetic = MagneticData()
    reading = acceleration if mode is MODE_ACCELEROMETER else magnetic
    sensors = InputEvents.Sensors(ButtonData(states={}), acceleration, magnetic)
    reading.assign((full_scale, full_scale, full_scale))
    scene.state.queue_event(sensors)
    scene.run.tick(TICK)  # on_enter starts the bars, then the first reading fills them
    bars = list(axis_bars(scene.state).receipts)

    reading.assign((-full_scale / 2, full_scale / 2, -full_scale / 2))
    scene.state.queue_event(sensors)
    scene.run.tick(TICK)
    scene.controls.update(Timer())

    assert list(axis_bars(scene.state).receipts) == bars
    assert not any(bar.is_stopped() for bar in bars)
    half = STRIP_PIXELS // 2
    assert scene.frame(_X) == [CYAN] * half + [0] * half
    assert scene.frame(_Y) == [GREEN] * half + [0] * half
    assert all(scene.frame(key) == [YELLOW] * half + [0] * half for key in _Z)
