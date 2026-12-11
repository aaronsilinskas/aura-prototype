from __future__ import annotations

from engine.engine import GameRule
from engine.input import InputEvents
from engine.state import GameState, Scope, StateSlot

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

SETTLE_SECONDS: Final = 30.0
"""How long after boot the first effect waits: see ``docs/perf/frame-rate.md``."""

EFFECT_SECONDS: Final = 20.0
WARM_UP_SECONDS: Final = 3.0
_LEVEL: Final = 10
_DONE: Final = len(EFFECTS)


class _Progress:
    """Which effect is playing, since when, and the frames counted since its warm-up ended.

    ``index`` is -1 before the first effect and ``len(EFFECTS)`` after the last;
    ``frames`` is -1 until the warm-up ends.
    """

    __slots__ = ("effect_start", "frames", "index", "window_start")

    def __init__(self) -> None:
        self.index: int = -1
        self.effect_start: float = 0.0
        self.window_start: float = 0.0
        self.frames: int = -1

    def start(self, index: int, now: float, state: GameState) -> None:
        state.effect_controls.set_effect(SCOPE, "elements." + EFFECTS[index], {"level": _LEVEL})
        self.index = index
        self.effect_start = now
        self.frames = -1


_progress: Final = StateSlot("bench_progress", lambda s: _Progress(), _Progress)


class BenchmarkRule(GameRule):
    """Plays each of ``EFFECTS`` for ``EFFECT_SECONDS`` and prints its frame rate.

    The first effect starts ``SETTLE_SECONDS`` after boot.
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
        progress = _progress(state)
        index = progress.index
        if index == _DONE:
            return
        now = state.total
        if index < 0:
            if now >= SETTLE_SECONDS:
                progress.start(0, now, state)
            return
        if now - progress.effect_start < WARM_UP_SECONDS:
            return
        if progress.frames < 0:
            progress.frames = 0
            progress.window_start = now
            return
        progress.frames += 1
        if now - progress.effect_start < EFFECT_SECONDS:
            return
        rate = progress.frames / (now - progress.window_start)
        self._output(f"{TAG} {EFFECTS[index]} fps={rate:.1f}")
        if index + 1 < _DONE:
            progress.start(index + 1, now, state)
            return
        state.effect_controls.stop_effect(SCOPE)
        progress.index = _DONE
        self._output(END_MARKER)


RULE = BenchmarkRule()
