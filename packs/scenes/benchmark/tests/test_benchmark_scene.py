"""The benchmark scene booted on the Simulation test harness."""

from __future__ import annotations

from app.simulation import TICK, Simulation
from engine.state import Scope
from packs.scenes.benchmark.rules.benchmark_rule import SETTLE_SECONDS


def test_once_settled_it_lights_global_main(simulation: Simulation):
    device = simulation.add_device("red", scene="benchmark")

    simulation.advance(SETTLE_SECONDS + TICK * 10)

    assert not device.strip(Scope.Global.MAIN).dark
