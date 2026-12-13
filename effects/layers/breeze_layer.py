import random

from effects.layers.layer import Layer
from effects.value import GAMMA_FACTOR, lerp

_PHASE_IDLE = 0
_PHASE_SWEEP = 1
_PHASE_FADE = 2


class BreezeLayer(Layer):
    """One breeze: IDLE → SWEEP (accelerate + fade-in) → FADE (decelerate + fade-out) → repeat.

    A sweep starts at a random offset and scrolls a gamma-corrected ramp that
    falls from ``1.0`` to ``0.0`` across the strip, with ``padding`` of the strip
    dark on each side, as ``Shape.padded(padding, Shape.reverse(Shape.gradient()))``
    does.
    """

    __slots__ = [
        "_base_offset",
        "_hide_dur_max",
        "_hide_dur_min",
        "_inv_span",
        "_lower",
        "_mult_end_phase",
        "_mult_start",
        "_multiplier",
        "_multiplier_end",
        "_phase",
        "_phase_duration",
        "_phase_elapsed",
        "_scroll_offset",
        "_speed",
        "_speed_end",
        "_speed_start",
        "_sweep_dur_max",
        "_sweep_dur_min",
        "_upper",
    ]

    def __init__(
        self,
        padding: float,
        multiplier_end: float,
        hide_dur_min: float,
        hide_dur_max: float,
        sweep_dur_min: float,
        sweep_dur_max: float,
        initial_delay: float,
    ) -> None:
        """``padding`` must be below ``0.5``; a negative one counts as ``0.0``."""
        clamped_padding = max(0.0, padding)
        self._lower = clamped_padding
        self._upper = 1.0 - clamped_padding
        self._inv_span = 1.0 / (1.0 - 2.0 * clamped_padding)
        self._multiplier_end = multiplier_end
        self._hide_dur_min = hide_dur_min
        self._hide_dur_max = hide_dur_max
        self._sweep_dur_min = sweep_dur_min
        self._sweep_dur_max = sweep_dur_max

        self._base_offset = 0.0
        self._scroll_offset = 0.0
        self._speed = 0.0
        self._speed_start = 0.0
        self._speed_end = 0.0
        self._multiplier = 0.0
        self._mult_start = 0.0
        self._mult_end_phase = 0.0

        # Start in IDLE with a staggered initial delay so multiple breezes don't sync
        self._phase = _PHASE_IDLE
        self._phase_elapsed = 0.0
        self._phase_duration = initial_delay

    def _start_sweep(self) -> None:
        self._phase = _PHASE_SWEEP
        self._phase_elapsed = 0.0
        self._phase_duration = random.uniform(self._sweep_dur_min, self._sweep_dur_max)
        self._base_offset = random.random()
        self._scroll_offset = 0.0
        self._speed_start = 0.3
        self._speed_end = random.uniform(0.75, 1.2)
        self._mult_start = 0.0
        self._mult_end_phase = self._multiplier_end
        self._speed = self._speed_start
        self._multiplier = 0.0

    def _start_fade(self) -> None:
        self._phase = _PHASE_FADE
        self._phase_elapsed = 0.0
        self._phase_duration = random.uniform(0.75, 1.25)
        self._speed_start = self._speed
        self._speed_end = 0.0
        self._mult_start = self._multiplier
        self._mult_end_phase = 0.0

    def _start_idle(self) -> None:
        self._phase = _PHASE_IDLE
        self._phase_elapsed = 0.0
        self._phase_duration = random.uniform(self._hide_dur_min, self._hide_dur_max)

    def update(self, elapsed: float) -> None:
        self._phase_elapsed += elapsed

        if self._phase == _PHASE_IDLE:
            if self._phase_elapsed >= self._phase_duration:
                self._start_sweep()
            return

        progress = self._phase_elapsed / self._phase_duration if self._phase_duration > 0.0 else 1.0
        if progress > 1.0:
            progress = 1.0

        self._speed = lerp(self._speed_start, self._speed_end, progress)
        self._multiplier = lerp(self._mult_start, self._mult_end_phase, progress)
        self._scroll_offset = (self._scroll_offset + self._speed * elapsed) % 1.0

        if self._phase_elapsed >= self._phase_duration:
            if self._phase == _PHASE_SWEEP:
                self._start_fade()
            else:
                self._start_idle()

    def add_to(self, values: list[float], count: int) -> None:
        if self._phase == _PHASE_IDLE:
            return
        base_offset = self._base_offset
        scroll_offset = self._scroll_offset
        multiplier = self._multiplier
        lower = self._lower
        upper = self._upper
        inv_span = self._inv_span
        gamma = GAMMA_FACTOR
        inv_count = 1.0 / count
        for i in range(count):
            # The same float operations, in the same order, as the shape functions.
            pos = ((i * inv_count + base_offset + scroll_offset) % 1.0) % 1.0
            if pos < lower or pos > upper:
                continue
            reversed_pos = 1.0 - (((pos - lower) * inv_span) % 1.0)
            values[i] += pow(reversed_pos % 1.0, gamma) * multiplier
