"""The benchmark scene's rule, driven tick by tick with a recording EffectControls."""

from __future__ import annotations

from engine.input import ButtonData, InputEvents
from engine.state import (
    EffectControls,
    EffectReceipt,
    GameState,
    SceneControls,
    SceneRun,
    Scope,
    ScopeValue,
)
from packs.scenes.benchmark.rules.benchmark_rule import (
    EFFECT_SECONDS,
    EFFECTS,
    SETTLE_SECONDS,
    BenchmarkRule,
)

_SENSORS = InputEvents.Sensors(ButtonData(states={}))
_WHOLE_RUN = SETTLE_SECONDS + EFFECT_SECONDS * len(EFFECTS) + 5.0


class RecordingEffectControls(EffectControls):
    """Records each effect started and each scope stopped, in order."""

    def __init__(self) -> None:
        self.started: list[tuple[ScopeValue, str, dict[str, object]]] = []
        self.stopped: list[ScopeValue] = []

    def set_effect(self, scope: ScopeValue, name: str, options: dict[str, object]) -> EffectReceipt:
        self.started.append((scope, name, options))
        return EffectReceipt(len(self.started))

    def stop_effect(self, scope: ScopeValue) -> None:
        self.stopped.append(scope)


class Bench:
    """A SceneRun of the benchmark rule alone, ticked at a fixed frame time."""

    def __init__(self) -> None:
        self.lines: list[str] = []
        self.effects = RecordingEffectControls()
        self._run = SceneRun(
            GameState(self.effects, SceneControls()), [BenchmarkRule(output=self.lines.append)]
        )

    def play(self, seconds: float, frame: float) -> None:
        """Tick for *seconds* of game time, one frame of *frame* seconds per tick."""
        for _ in range(round(seconds / frame)):
            self._run.state.queue_event(_SENSORS)
            self._run.tick(frame)


def test_plays_fire_dark_lightning_and_time_in_turn_at_effect_level_10_on_global_main():
    bench = Bench()

    bench.play(_WHOLE_RUN, 0.1)

    assert bench.effects.started == [
        (Scope.Global.MAIN, "elements.fire", {"level": 10}),
        (Scope.Global.MAIN, "elements.dark", {"level": 10}),
        (Scope.Global.MAIN, "elements.lightning", {"level": 10}),
        (Scope.Global.MAIN, "elements.time", {"level": 10}),
    ]


def test_prints_one_tagged_frame_rate_line_per_effect_then_the_end_marker():
    bench = Bench()

    bench.play(_WHOLE_RUN, 0.1)

    assert bench.lines == [
        "BENCH fire fps=10.0",
        "BENCH dark fps=10.0",
        "BENCH lightning fps=10.0",
        "BENCH time fps=10.0",
        "BENCH end",
    ]


def test_the_first_3_seconds_of_an_effect_are_not_counted():
    bench = Bench()
    bench.play(SETTLE_SECONDS, 0.1)

    bench.play(3.0, 0.5)
    bench.play(18.0, 0.05)

    assert bench.lines == ["BENCH fire fps=20.0"]


def test_an_effect_plays_for_20_seconds_before_its_line():
    bench = Bench()
    bench.play(SETTLE_SECONDS, 0.1)

    bench.play(19.5, 0.1)
    before = list(bench.lines)
    bench.play(1.0, 0.1)

    assert (before, bench.lines) == ([], ["BENCH fire fps=10.0"])


def test_after_the_last_effect_it_stops_the_effect():
    bench = Bench()

    bench.play(_WHOLE_RUN, 0.1)

    assert bench.effects.stopped == [Scope.Global.MAIN]


def test_after_the_end_marker_it_starts_and_prints_nothing_more():
    bench = Bench()
    bench.play(_WHOLE_RUN, 0.1)
    started, lines = len(bench.effects.started), len(bench.lines)

    bench.play(30.0, 0.1)

    assert (len(bench.effects.started), len(bench.lines)) == (started, lines)


def test_no_effect_starts_in_the_first_30_seconds_after_boot():
    bench = Bench()

    bench.play(29.5, 0.1)
    before = list(bench.effects.started)
    bench.play(1.0, 0.1)

    assert (before, [name for _, name, _ in bench.effects.started]) == ([], ["elements.fire"])
