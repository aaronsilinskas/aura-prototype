from effects.layers.layer import ScrollableLayer


class PositionLayer(ScrollableLayer):
    """Layer that adds each pixel's scrolled position and has only ``add_to_scrolled``."""

    def __init__(self) -> None:
        self.update_count = 0

    def update(self, elapsed: float) -> None:
        self.update_count += 1

    def add_to_scrolled(self, values: list[float], count: int, offset: float) -> None:
        for i in range(count):
            values[i] += (i / count + offset) % 1.0
