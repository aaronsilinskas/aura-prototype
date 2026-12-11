"""Device-only scene entry point — brings hardware up and runs any standard-IR scene.

It imports ``microcontroller``, and ``build_hardware`` imports board, busio
and digitalio, so this module runs only on the device; the board-free
boot lives in ``app.scene_composition``.
"""

from __future__ import annotations

import gc

import microcontroller

TYPE_CHECKING = False

if TYPE_CHECKING:
    from typing import Final

__all__ = ["run_scene"]

_TICKS_PER_COLLECT: Final = 30
"""Ticks between explicit collections, as ``docs/perf/frame-rate.md`` measures."""


def run_scene() -> None:
    """Run the resolved boot scene forever, with everything it allocates in internal RAM.

    On a board with PSRAM, CircuitPython 11 puts the heap there first, and the
    whole tick runs slower. Inside ``microcontroller.internal_memory`` every
    allocation goes to internal SRAM instead, so ``_boot_and_tick``'s imports sit
    inside the block too: the objects an import creates (functions, class and
    module dicts) are read every tick, like the frame state.
    ``docs/perf/frame-rate.md`` has the measurements.
    """
    internal_memory = microcontroller.internal_memory
    if internal_memory is None:
        _boot_and_tick()
        return
    # Stub defect: circuitpython-stubs declares each native __exit__ without the
    # three exception arguments that `with` passes, which the firmware accepts.
    with internal_memory:  # type: ignore[call-arg]
        _boot_and_tick()


def _boot_and_tick() -> None:
    """Bring hardware up via ``build_hardware``, then tick the boot scene forever.

    Hardware comes up before the boot because the mounted SD card can name the
    scene, so ``hw.storage`` must exist before a scene name is known to be valid.
    """
    from app.scene_composition import build_scene_boot
    from engine.log import Logger
    from hardware.circuitpython.device_builder import build_hardware, load_device_config
    from hardware.shared.device_boot import read_boot_mapping

    hw_logger = Logger("[hw]")
    hw = build_hardware(load_device_config(), logger=hw_logger)

    tick = build_scene_boot(
        hw, read_boot_mapping(), reset=microcontroller.reset, logger=hw_logger
    ).tick

    ticks_since_collect = 0
    while True:
        tick()
        ticks_since_collect += 1
        if ticks_since_collect == _TICKS_PER_COLLECT:
            ticks_since_collect = 0
            gc.collect()
