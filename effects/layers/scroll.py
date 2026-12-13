import random

from effects.value import lerp


class Scroll:
    """Base interface for position scroll helpers.

    ``offset``, in ``[0.0, 1.0)``, is how far positions have scrolled: a pixel
    at normalised position ``p`` shows what lies at ``(p + offset) % 1.0``.

    Uses ``raise NotImplementedError`` rather than ``abc.ABC`` /
    ``@abstractmethod`` for CircuitPython compatibility.
    """

    __slots__ = ["offset"]

    def __init__(self) -> None:
        self.offset = 0.0

    def update(self, elapsed: float) -> None:
        """Advance scroll state by ``elapsed`` seconds."""
        raise NotImplementedError


class ScrollOffset(Scroll):
    """Constant-speed position scroll."""

    __slots__ = ["_speed"]

    def __init__(self, speed: float) -> None:
        super().__init__()
        self._speed = speed

    def update(self, elapsed: float) -> None:
        self.offset = (self.offset + self._speed * elapsed) % 1.0


class PhaseScroll(Scroll):
    """Position scroll that periodically picks a new random direction.

    Each phase lasts ``min_phase``–``max_phase`` seconds. At the end of each
    phase a new target speed is chosen (``±speed``). The current speed lerps
    smoothly from the previous phase's terminal value to the new target over
    the next phase.
    """

    __slots__ = [
        "_current_speed",
        "_max_phase",
        "_min_phase",
        "_phase_duration",
        "_phase_elapsed",
        "_speed",
        "_start_speed",
        "_target_speed",
    ]

    def __init__(self, speed: float, min_phase: float, max_phase: float) -> None:
        super().__init__()
        self._speed = speed
        self._min_phase = min_phase
        self._max_phase = max_phase
        self._current_speed = 0.0
        self._start_speed = 0.0
        self._target_speed = speed * (1 if random.random() < 0.5 else -1)
        self._phase_elapsed = 0.0
        self._phase_duration = random.uniform(min_phase, max_phase)

    def update(self, elapsed: float) -> None:
        self._phase_elapsed += elapsed
        if self._phase_elapsed >= self._phase_duration:
            self._start_speed = self._current_speed
            self._target_speed = self._speed * (1 if random.random() < 0.5 else -1)
            self._phase_elapsed = 0.0
            self._phase_duration = random.uniform(self._min_phase, self._max_phase)

        progress = self._phase_elapsed / self._phase_duration
        self._current_speed = lerp(self._start_speed, self._target_speed, progress)
        self.offset = (self.offset + self._current_speed * elapsed) % 1.0
