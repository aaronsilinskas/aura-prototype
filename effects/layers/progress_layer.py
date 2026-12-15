from effects.layers.layer import Layer


class ProgressLayer(Layer):
    """A color-agnostic linear progress bar expressed as per-pixel lit fractions.

    Stateless: ``update`` is a no-op. ``fill`` writes each pixel's lit
    fraction: ``1.0`` for fully-covered pixels, ``0.0`` for uncovered ones, and
    a partial value for the single boundary pixel (the anti-aliased edge of the
    bar). The lit fraction of pixel ``i`` is ``clamp(progress * count - i,
    0.0, 1.0)``, so the bar maps onto the actual pixel count, independent of
    ``EffectConfig.resolution``.
    """

    __slots__ = ["_progress"]

    def __init__(self, progress: float) -> None:
        self._progress = 0.0
        self.set_progress(progress)

    def set_progress(self, progress: float) -> None:
        """Set the lit fraction, clamping to ``[0.0, 1.0]``."""
        if progress < 0.0:
            progress = 0.0
        elif progress > 1.0:
            progress = 1.0
        self._progress = progress

    def update(self, elapsed: float) -> None:
        """No-op — the progress bar is stateless."""

    def fill(self, values: list[float], count: int) -> None:
        lit = self._progress * count
        for i in range(count):
            f = lit - i
            if f <= 0.0:
                values[i] = 0.0
            elif f >= 1.0:
                values[i] = 1.0
            else:
                values[i] = f

    def add_to(self, values: list[float], count: int) -> None:
        lit = self._progress * count
        for i in range(count):
            f = lit - i
            if f >= 1.0:
                values[i] += 1.0
            elif f > 0.0:
                values[i] += f
