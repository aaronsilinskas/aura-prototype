class Layer:
    """Base interface for effect layers (ADR-0019).

    A layer renders a whole frame in one call: ``fill`` overwrites the first
    ``count`` values of its Renderer's list, ``add_to`` adds to them. A layer
    overrides the one its Renderer calls.
    """

    __slots__ = []

    def update(self, elapsed: float) -> None:
        """Advance internal simulation state by ``elapsed`` seconds."""
        raise NotImplementedError

    def fill(self, values: list[float], count: int) -> None:
        """Write the frame's ``count`` intensities, in ``[0.0, 1.0]``, to ``values[:count]``."""
        raise NotImplementedError

    def add_to(self, values: list[float], count: int) -> None:
        """Add the frame's ``count`` intensities to ``values[:count]``."""
        raise NotImplementedError


class ScrollableLayer(Layer):
    """A Layer that can also fill a frame with its positions shifted, for ``ScrollLayer``."""

    __slots__ = []

    def fill_scrolled(self, values: list[float], count: int, offset: float) -> None:
        """Fill as ``fill`` does, giving pixel ``i`` the value at ``(i / count + offset) % 1.0``.

        A ``ScrollLayer`` calls it once a frame with its ``Scroll``'s ``offset``.
        """
        raise NotImplementedError
