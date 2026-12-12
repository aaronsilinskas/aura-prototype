"""Visual glitch check for the NeoPixel strips in ``aura-device.json``.

Lights each enabled strip the same way every loop: its first quarter black, the
rest one steady bright colour, a different colour per strip. The frame is
rewritten every loop while the CPU reads a large buffer and collects garbage,
so DMA and the CPU compete as they do in a busy scene.

A frame that latched early shows as a one-frame bright flash in a black
section. Film the strip starts in slow motion (120-240 fps) for a minute or
two and step through the footage; there should be no flashes. Once a second
the serial console prints the mean time ``show()`` took.

Deploy it with::

    uv run python -m scripts.deploy_watch examples/hardware/neopixel_glitch_check.py --seconds 120
"""

import gc
import time

import microcontroller

from hardware.circuitpython.circuitpython_parts import CircuitPythonParts
from hardware.circuitpython.device_builder import load_device_config
from hardware.shared.device_config import NeoPixelPixelsConfig

COLORS = (0x00FF00, 0x0000FF, 0xFF0000, 0xFFFFFF)
STRESS_BYTES = 64 * 1024
STRESS_STRIDE = 64
TICKS_PER_COLLECT = 30


def main() -> None:
    """Build the strips in internal SRAM, as ``run_scene`` does, then rewrite them forever."""
    parts = CircuitPythonParts()
    frames = []
    outputs = []
    for entry in load_device_config().pixels:
        if not isinstance(entry, NeoPixelPixelsConfig) or not entry.enabled:
            continue
        for strip in entry.strips:
            output = parts.neopixel_strip(strip, strip.pin)
            color = COLORS[len(outputs) % len(COLORS)]
            outputs.append(output)
            black_until = strip.count // 4
            for scope, pixels in strip.scope_pixels.items():
                buffer = output.create_buffer(scope)
                for j in range(len(pixels)):
                    buffer[j] = 0 if pixels.start + j < black_until else color
                frames.append((output, scope, buffer))
            print(f"{strip.pin.name}: {strip.count} px, {black_until} black, 0x{color:06x}")

    stress = bytearray(STRESS_BYTES)
    loops = 0
    show_ns = 0
    reported = time.monotonic()
    while True:
        for output, scope, buffer in frames:
            output.update_pixels(scope, buffer)
        started = time.monotonic_ns()
        for output in outputs:
            output.flush()
        show_ns += time.monotonic_ns() - started
        total = 0
        for i in range(0, STRESS_BYTES, STRESS_STRIDE):
            total += stress[i]
        loops += 1
        if loops % TICKS_PER_COLLECT == 0:
            gc.collect()
        now = time.monotonic()
        if now - reported >= 1.0:
            print(f"loops={loops} show_us={show_ns / loops / 1000:.0f}")
            loops = 0
            show_ns = 0
            reported = now


internal_memory = microcontroller.internal_memory
if internal_memory is None:
    main()
else:
    with internal_memory:  # type: ignore[call-arg]
        main()
