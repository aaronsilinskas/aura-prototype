import random

from effects.layers.layer import Layer
from effects.value import DynamicValue
from effects.value import ValueGenerator as VG


class DriftNoiseLayer(Layer):
    """Pure drifting noise simulation.

    A fixed-size noise buffer is initialised once with random values and slowly
    scrolled each frame at ``drift_speed``.  ``fill`` interpolates each pixel
    linearly across the buffer, so the noise flows rather than flickers.

    ``drift_speed`` and ``amplitude`` are resolved once at construction time (if
    callable).
    """

    __slots__ = ["_amplitude", "_buffer", "_buffer_count", "_drift_speed", "_offset"]

    def __init__(
        self,
        resolution: int,
        drift_speed: DynamicValue,
        amplitude: DynamicValue,
    ) -> None:
        self._buffer_count = max(1, resolution)
        self._drift_speed: float = VG.resolve(drift_speed)
        self._amplitude: float = VG.resolve(amplitude)
        self._offset = 0.0
        self._buffer = [random.random() for _ in range(self._buffer_count)]

    def update(self, elapsed: float) -> None:
        self._offset += self._drift_speed * elapsed * self._buffer_count
        self._offset %= self._buffer_count

    def fill(self, values: list[float], count: int) -> None:
        """Write the drift noise, in ``[0.0, amplitude]``, at each of ``count`` pixels."""
        buf_count = self._buffer_count
        buffer = self._buffer
        offset = self._offset
        amplitude = self._amplitude
        inv_count = 1.0 / count
        for i in range(count):
            sample_index = ((i * inv_count) * buf_count + offset) % buf_count
            left = int(sample_index)
            start = buffer[left]
            weight = sample_index - left
            values[i] = (start + (buffer[(left + 1) % buf_count] - start) * weight) * amplitude

    def add_to(self, values: list[float], count: int) -> None:
        """Add the drift noise, as ``fill`` writes it, to each of ``count`` pixels."""
        buf_count = self._buffer_count
        buffer = self._buffer
        offset = self._offset
        amplitude = self._amplitude
        inv_count = 1.0 / count
        for i in range(count):
            sample_index = ((i * inv_count) * buf_count + offset) % buf_count
            left = int(sample_index)
            start = buffer[left]
            weight = sample_index - left
            values[i] += (start + (buffer[(left + 1) % buf_count] - start) * weight) * amplitude
