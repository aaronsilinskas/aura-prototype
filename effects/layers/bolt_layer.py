import random

from effects.layers.layer import Layer
from effects.value import GAMMA_FACTOR

_PHASE_IDLE = 0
_PHASE_STRIKE = 1


class BoltLayer(Layer):
    """One lightning bolt: alternates between idle (dark) and a strike that flashes and fades.

    A strike lands at a random offset and lights a centred, gamma-corrected peak,
    with ``padding`` of the strip dark on each side, as
    ``Shape.padded(padding, Shape.centered_gradient())`` does. ``at_strike`` is
    true after an update in which the bolt went from idle to strike.
    """

    __slots__ = [
        "_bolt_offset",
        "_hide_max",
        "_inv_span",
        "_lower",
        "_phase",
        "_phase_duration",
        "_phase_elapsed",
        "_start_brightness",
        "_strike_duration_max",
        "_strike_duration_min",
        "_upper",
        "at_strike",
    ]

    def __init__(
        self,
        padding: float,
        hide_max: float,
        strike_duration_min: float,
        strike_duration_max: float,
    ) -> None:
        """``padding`` must be below ``0.5``; a negative one counts as ``0.0``."""
        clamped_padding = max(0.0, padding)
        self._lower = clamped_padding
        self._upper = 1.0 - clamped_padding
        self._inv_span = 1.0 / (1.0 - 2.0 * clamped_padding)
        self._hide_max = hide_max
        self._strike_duration_min = strike_duration_min
        self._strike_duration_max = strike_duration_max
        self._bolt_offset = 0.0
        self._start_brightness = 1.0
        self._phase = _PHASE_IDLE
        self._phase_elapsed = 0.0
        self._phase_duration = random.uniform(0.1, hide_max)
        self.at_strike = False

    def update(self, elapsed: float) -> None:
        self._phase_elapsed += elapsed
        if self._phase_elapsed < self._phase_duration:
            self.at_strike = False
            return

        transitioning_from_idle = self._phase == _PHASE_IDLE
        if transitioning_from_idle:
            self._bolt_offset = random.random()
            self._start_brightness = random.uniform(0.25, 1.0)
            self._phase_duration = random.uniform(
                self._strike_duration_min, self._strike_duration_max
            )
        else:
            self._phase_duration = random.uniform(0.1, self._hide_max)

        self._phase = _PHASE_STRIKE if self._phase == _PHASE_IDLE else _PHASE_IDLE
        self._phase_elapsed = 0.0
        self.at_strike = transitioning_from_idle

    def add_to(self, values: list[float], count: int) -> None:
        if self._phase == _PHASE_IDLE:
            return
        progress = self._phase_elapsed / self._phase_duration if self._phase_duration > 0.0 else 1.0
        brightness = self._start_brightness * (1.0 - progress)
        offset = self._bolt_offset
        lower = self._lower
        upper = self._upper
        inv_span = self._inv_span
        gamma = GAMMA_FACTOR
        inv_count = 1.0 / count
        for i in range(count):
            # The same float operations, in the same order, as the shape functions.
            pos = ((i * inv_count + offset) % 1.0) % 1.0
            if pos < lower or pos > upper:
                continue
            p = ((pos - lower) * inv_span) % 1.0
            if p < 0.5:
                values[i] += pow(p * 2.0, gamma) * brightness
            else:
                values[i] += pow((1.0 - p) * 2.0, gamma) * brightness
