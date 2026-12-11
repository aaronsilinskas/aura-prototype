"""The benchmark scene booted on the Simulation test harness."""

from __future__ import annotations

from app.simulation import TICK, Simulation
from engine.state import Scope


def test_on_boot_it_lights_global_main(simulation: Simulation):
    device = simulation.add_device("red", scene="benchmark")

    simulation.advance(TICK * 10)

    assert not device.strip(Scope.Global.MAIN).dark
