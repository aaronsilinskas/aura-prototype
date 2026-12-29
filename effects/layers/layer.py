class Layer:
    """Base interface for effect layers (ADR-0019).

    A layer renders a whole frame in one call: ``add_to`` adds to the first
    ``count`` values of its Renderer's list, and ``fill`` overwrites them. Every
    layer implements ``add_to``; the default ``fill`` zeroes the values, then
    adds. A layer overrides ``fill`` only to write a frame faster than that.
    """

    __slots__ = []

    def update(self, elapsed: float) -> None:
        """Advance internal simulation state by ``elapsed`` seconds."""
        raise NotImplementedError

    def fill(self, values: list[float], count: int) -> None:
        """Write the frame's ``count`` intensities, in ``[0.0, 1.0]``, to ``values[:count]``."""
        for i in range(count):
            values[i] = 0.0
        self.add_to(values, count)

    def add_to(self, values: list[float], count: int) -> None:
        """Add the frame's ``count`` intensities to ``values[:count]``."""
        raise NotImplementedError


class ScrollableLayer(Layer):
    """A Layer that can also render a frame with its positions shifted, for ``ScrollLayer``.

    Every scrollable layer implements ``add_to_scrolled``; the default
    ``fill_scrolled`` zeroes the values, then adds. A layer overrides
    ``fill_scrolled`` only to write a frame faster than that.
    """

    __slots__ = []

    def fill_scrolled(self, values: list[float], count: int, offset: float) -> None:
        """Fill as ``fill`` does, giving pixel ``i`` the value at ``(i / count + offset) % 1.0``.

        A ``ScrollLayer`` calls it once a frame with its ``Scroll``'s ``offset``.
        """
        for i in range(count):
            values[i] = 0.0
        self.add_to_scrolled(values, count, offset)

    def add_to(self, values: list[float], count: int) -> None:
        """Add as ``add_to_scrolled`` does with no offset."""
        self.add_to_scrolled(values, count, 0.0)

    def add_to_scrolled(self, values: list[float], count: int, offset: float) -> None:
        """Add as ``add_to`` does, with pixel ``i`` at ``(i / count + offset) % 1.0``."""
        raise NotImplementedError
