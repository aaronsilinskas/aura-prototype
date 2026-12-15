_ZEROS: dict[int, tuple[slice, list[float]]] = {}
"""A slice and a list of zeros per count, built the first time the count is zeroed.

One entry stays per distinct count, which a device bounds to its scope keys' pixel counts.
"""


def zero_values(values: list[float], count: int) -> None:
    """Zero ``values[:count]`` by slice assignment, leaving the list's length as it is.

    Faster than a loop on the device; the cached slice and zeros mean a call allocates nothing.
    """
    zeros = _ZEROS.get(count)
    if zeros is None:
        zeros = _ZEROS[count] = (slice(0, count), [0.0] * count)
    values[zeros[0]] = zeros[1]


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
        zero_values(values, count)
        self.add_to(values, count)

    def add_to(self, values: list[float], count: int) -> None:
        """Add the frame's ``count`` intensities to ``values[:count]``."""
        raise NotImplementedError


class ScrollableLayer(Layer):
    """A Layer that can also render a frame with its positions shifted, for ``ScrollLayer``."""

    __slots__ = []

    def fill_scrolled(self, values: list[float], count: int, offset: float) -> None:
        """Fill as ``fill`` does, giving pixel ``i`` the value at ``(i / count + offset) % 1.0``.

        A ``ScrollLayer`` calls it once a frame with its ``Scroll``'s ``offset``.
        """
        raise NotImplementedError

    def add_to(self, values: list[float], count: int) -> None:
        """Add as ``add_to_scrolled`` does with no offset."""
        self.add_to_scrolled(values, count, 0.0)

    def add_to_scrolled(self, values: list[float], count: int, offset: float) -> None:
        """Add as ``add_to`` does, with pixel ``i`` at ``(i / count + offset) % 1.0``."""
        raise NotImplementedError
