class Layer:
    """Base interface for effect layers (ADR-0019).

    A layer renders a whole frame in one call: ``fill`` overwrites the first
    ``count`` values of its Renderer's list, ``add_to`` adds to them. A layer
    overrides the one its Renderer calls.

    Until every layer renders a whole frame, the base ``fill`` and ``add_to``
    call ``sample`` once a pixel, so a layer that still overrides only
    ``sample`` keeps working.
    """

    __slots__ = []

    def update(self, elapsed: float) -> None:
        """Advance internal simulation state by ``elapsed`` seconds."""
        raise NotImplementedError

    def fill(self, values: list[float], count: int) -> None:
        """Write the frame's ``count`` intensities, in ``[0.0, 1.0]``, to ``values[:count]``."""
        inv_count = 1.0 / count
        for i in range(count):
            values[i] = self.sample(i * inv_count, count)

    def add_to(self, values: list[float], count: int) -> None:
        """Add the frame's ``count`` intensities to ``values[:count]``."""
        inv_count = 1.0 / count
        for i in range(count):
            values[i] += self.sample(i * inv_count, count)

    def sample(self, position: float, pixel_count: int) -> float:
        """Return the intensity at normalised position ``[0.0, 1.0)`` in ``[0.0, 1.0]``.

        ``pixel_count`` is the number of pixels in the output.  Layers
        that need per-pixel falloff (e.g. ``SparkleLayer``) use it; others
        accept the argument and ignore it.
        """
        raise NotImplementedError
