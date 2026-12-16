from __future__ import annotations

from engine.input import InputEvents
from engine.phase import PhaseRule
from engine.state import GameState, Scope
from packs.scenes.red_light_green_light.rules.helpers.motion_detector import (
    RED_MAX_MOTION_THRESHOLD,
)
from packs.scenes.red_light_green_light.rules.helpers.phases import (
    PHASE_GAME_OVER,
    PHASE_GREEN_WARNING,
    PHASE_RED,
    rlgl_phase,
)
from packs.scenes.red_light_green_light.rules.helpers.rlgl_config import rlgl_config
from packs.scenes.red_light_green_light.rules.helpers.rlgl_motion import rlgl_motion
from packs.scenes.red_light_green_light.rules.helpers.rlgl_phase_state import rlgl_phase_state


class RlglRedRule(PhaseRule):
    def __init__(self) -> None:
        super().__init__(PHASE_RED, rlgl_phase)
        self.on(InputEvents.Sensors, self._handle)

    def on_enter(self, state: GameState) -> None:
        motion = rlgl_motion(state)
        motion.reset_gravity()
        motion.ema = 0.0
        state.effect_controls.set_effect(Scope.NON_AMBIENT, "scene.red_light", {})

    def _handle(self, event: InputEvents.Sensors, state: GameState) -> None:
        level = rlgl_phase_state(state).level
        elapsed = self.phase_elapsed(state)
        if elapsed >= rlgl_config(state).red_duration(level):
            self.transition_to(state, PHASE_GREEN_WARNING)
            return

        acceleration = event.acceleration
        assert acceleration is not None, "scene.json requires accelerometer"
        config = rlgl_config(state)
        ema = rlgl_motion(state).update(acceleration, config.gravity_beta, config.motion_smoothing)
        if ema > RED_MAX_MOTION_THRESHOLD:
            self.transition_to(state, PHASE_GAME_OVER)


RULE = RlglRedRule()
