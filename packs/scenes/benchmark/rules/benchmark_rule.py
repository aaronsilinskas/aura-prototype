from __future__ import annotations

from engine.engine import GameRule
from engine.input import InputEvents
from engine.state import GameState, Scope

TYPE_CHECKING = False

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import Final

EFFECTS: Final = ("fire", "dark", "lightning", "time")
"""The elements effects the benchmark plays, in order, each for a different render profile."""

SCOPE: Final = Scope.Global.MAIN
"""Where every effect plays: the sweep gives this scope the whole strip it resizes."""

TAG: Final = "BENCH"
END_MARKER: Final = TAG + " end"

EFFECT_SECONDS: Final = 20.0
WARM_UP_SECONDS: Final = 3.0
_LEVEL: Final = 10

_INDEX: Final = "bench_index"
_EFFECT_START: Final = "bench_effect_start"
_WINDOW_START: Final = "bench_window_start"
_FRAMES: Final = "bench_frames"
_DONE: Final = len(EFFECTS)


def _start(index: int, now: float, state: GameState) -> None:
    state.effect_controls.set_effect(SCOPE, "elements." + EFFECTS[index], {"level": _LEVEL})
    state.set(_INDEX, index)
    state.set(_EFFECT_START, now)
    state.set(_FRAMES, -1)


class BenchmarkRule(GameRule):
    """Plays each of ``EFFECTS`` for ``EFFECT_SECONDS`` and prints its frame rate.

    The first ``WARM_UP_SECONDS`` of each effect are not counted. Each effect
    prints one line, ``BENCH <effect> fps=<frames per second>``, and the last
    is followed by ``END_MARKER``. A frame is one tick, so the rate is the
    whole tick's: rules, effects and outputs.
    """

    __slots__ = ("_output",)

    def __init__(self, output: Callable[[str], None] = print) -> None:
        self._output = output
        self.on(InputEvents.Sensors, self._handle)

    def _handle(self, event: InputEvents.Sensors, state: GameState) -> None:
        index = state.get(_INDEX, -1)
        if index == _DONE:
            return
        now = state.total
        if index < 0:
            _start(0, now, state)
            return
        start = state.get(_EFFECT_START, now)
        if now - start < WARM_UP_SECONDS:
            return
        frames = state.get(_FRAMES, -1)
        if frames < 0:
            state.set(_FRAMES, 0)
            state.set(_WINDOW_START, now)
            return
        frames += 1
        if now - start < EFFECT_SECONDS:
            state.set(_FRAMES, frames)
            return
        fps = frames / (now - state.get(_WINDOW_START, now))
        self._output(f"{TAG} {EFFECTS[index]} fps={fps:.1f}")
        if index + 1 < _DONE:
            _start(index + 1, now, state)
            return
        state.effect_controls.stop_effect(SCOPE)
        state.set(_INDEX, _DONE)
        self._output(END_MARKER)


RULE = BenchmarkRule()
