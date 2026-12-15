import random

from effects.layers.layer import ScrollableLayer


class FlameLayer(ScrollableLayer):
    """Pure flame simulation — no rendering, no palette."""

    __slots__ = [
        "_cool_rate",
        "_flame_buffer",
        "_flame_count",
        "_heat_rate",
        "_spark_buffer",
        "_spark_count",
        "_spark_flags",
        "_sparks_to_remove",
        "_spread_offsets",
        "_spread_weights",
    ]

    def __init__(
        self,
        spark_count: int,
        heat_rate: float,
        extra_cool_rate: float,
        resolution: int,
        spread: float,
    ) -> None:
        self._spark_count = spark_count
        self._flame_count = max(resolution, spark_count * 2)
        self._heat_rate = heat_rate
        spread = min(max(spread, 0.0), 1.0)
        half_flame_spread = int(spread * self._flame_count) // 2

        heat_per_spark = heat_rate
        if half_flame_spread > 0:
            heat_per_spark += heat_rate * (half_flame_spread + 2)
        total_spark_heat = heat_per_spark * spark_count
        cooling_buffer_size = self._flame_count - spark_count
        self._cool_rate = total_spark_heat / cooling_buffer_size + extra_cool_rate

        # Pre-compute non-zero spread offsets and their weights once; avoids
        # per-frame division and abs() calls inside the spark update loop.
        if half_flame_spread > 0:
            inv_hfs = 1.0 / half_flame_spread
            offsets = [o for o in range(-half_flame_spread, half_flame_spread + 1) if o != 0]
            self._spread_offsets: list[int] = offsets
            self._spread_weights: list[float] = [
                (1 + half_flame_spread - abs(o)) * inv_hfs for o in offsets
            ]
        else:
            self._spread_offsets = []
            self._spread_weights = []

        self._flame_buffer = [0.0] * self._flame_count
        # The set gives the sparks' order; the flags answer "is this cell a spark?"
        # far faster than the set does on the device.
        self._spark_buffer: set[int] = set()
        self._spark_flags = bytearray(self._flame_count)
        for _ in range(spark_count):
            self._add_spark(random.randint(0, self._flame_count - 1))
        self._sparks_to_remove = [0] * spark_count

    def update(self, elapsed: float) -> None:
        flame_buffer = self._flame_buffer
        spark_buffer = self._spark_buffer
        spark_flags = self._spark_flags
        flame_count = self._flame_count
        spread_offsets = self._spread_offsets
        spread_weights = self._spread_weights
        n_spread = len(spread_offsets)

        cool_delta = self._cool_rate * elapsed
        for i in range(flame_count):
            if not spark_flags[i]:
                v = flame_buffer[i] - cool_delta
                flame_buffer[i] = v if v > 0.0 else 0.0

        spark_heat = self._heat_rate * elapsed
        remove_count = 0
        sparks_to_remove = self._sparks_to_remove

        for spark_index in spark_buffer:
            if flame_buffer[spark_index] < 1.0:
                flame_buffer[spark_index] += spark_heat
                for k in range(n_spread):
                    flame_buffer[(spark_index + spread_offsets[k]) % flame_count] += (
                        spark_heat * spread_weights[k]
                    )
            else:
                sparks_to_remove[remove_count] = spark_index
                remove_count += 1

        for i in range(remove_count):
            spark_index = sparks_to_remove[i]
            spark_buffer.discard(spark_index)
            spark_flags[spark_index] = 0

        while len(spark_buffer) < self._spark_count:
            self._add_spark(random.randint(0, flame_count - 1))

    def _add_spark(self, index: int) -> None:
        self._spark_buffer.add(index)
        self._spark_flags[index] = 1

    def fill(self, values: list[float], count: int) -> None:
        """Write the heat at each of ``count`` pixels, interpolated between flame cells."""
        flame_count = self._flame_count
        flame_buffer = self._flame_buffer
        inv_count = 1.0 / count
        for i in range(count):
            flame_offset = (i * inv_count) * flame_count
            left = int(flame_offset) % flame_count
            right = (left + 1) % flame_count
            start = flame_buffer[left]
            value = start + (flame_buffer[right] - start) * (flame_offset % 1.0)
            values[i] = value if value <= 1.0 else 1.0

    def add_to(self, values: list[float], count: int) -> None:
        """Add the heat, as ``fill`` writes it, to each of ``count`` pixels."""
        flame_count = self._flame_count
        flame_buffer = self._flame_buffer
        inv_count = 1.0 / count
        for i in range(count):
            flame_offset = (i * inv_count) * flame_count
            left = int(flame_offset) % flame_count
            right = (left + 1) % flame_count
            start = flame_buffer[left]
            value = start + (flame_buffer[right] - start) * (flame_offset % 1.0)
            values[i] += value if value <= 1.0 else 1.0

    def fill_scrolled(self, values: list[float], count: int, offset: float) -> None:
        """Write the heat as ``fill`` does, with each pixel's position scrolled by ``offset``."""
        flame_count = self._flame_count
        flame_buffer = self._flame_buffer
        inv_count = 1.0 / count
        for i in range(count):
            flame_offset = ((i * inv_count + offset) % 1.0) * flame_count
            left = int(flame_offset) % flame_count
            right = (left + 1) % flame_count
            start = flame_buffer[left]
            value = start + (flame_buffer[right] - start) * (flame_offset % 1.0)
            values[i] = value if value <= 1.0 else 1.0

    def add_to_scrolled(self, values: list[float], count: int, offset: float) -> None:
        """Add the heat as ``add_to`` does, with each pixel's position scrolled by ``offset``."""
        flame_count = self._flame_count
        flame_buffer = self._flame_buffer
        inv_count = 1.0 / count
        for i in range(count):
            flame_offset = ((i * inv_count + offset) % 1.0) * flame_count
            left = int(flame_offset) % flame_count
            right = (left + 1) % flame_count
            start = flame_buffer[left]
            value = start + (flame_buffer[right] - start) * (flame_offset % 1.0)
            values[i] += value if value <= 1.0 else 1.0
