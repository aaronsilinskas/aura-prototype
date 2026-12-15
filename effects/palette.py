class Palette:
    """Maps a normalized float value to a packed RGB color."""

    @staticmethod
    def pack_rgb(r: int, g: int, b: int) -> int:
        """Pack ``r``, ``g``, ``b`` bytes into a single 24-bit integer."""
        return (r << 16) | (g << 8) | b

    def lookup(self, value: float) -> int:
        """Return a packed RGB color for a normalized ``value`` in ``[0.0, 1.0]``."""
        raise NotImplementedError("Palette implementations must implement lookup()")

    def paint(self, values: list[float], count: int, pixels: list[int]) -> None:
        """Write the color ``lookup`` gives each of ``values[:count]`` to ``pixels[:count]``.

        One call maps a whole frame, so a Renderer pays no call per pixel.
        """
        raise NotImplementedError("Palette implementations must implement paint()")

    def add_paint(self, values: list[float], count: int, pixels: list[int]) -> None:
        """Add the color ``lookup`` gives each of ``values[:count]`` to ``pixels[:count]``.

        Each channel adds on its own and caps at ``255``.
        """
        raise NotImplementedError("Palette implementations must implement add_paint()")


class PaletteLUT256(Palette):
    """A 256-entry lookup table palette built from a compact palette definition.

    At construction time, ``color_stops`` is expanded into a full 256-color
    LUT by linearly interpolating between the defined color stops. Lookups are
    then a single list index — no interpolation at runtime.

    Palette format:
    - A flat ``bytes`` object where each color stop is 4 bytes: ``[index, r, g, b]``.
    - ``index`` is the LUT position (``0``–``255``) for that stop.
    - Stops need not cover ``0`` or ``255``; endpoints are added automatically.
    - Length must be a multiple of 4.
    """

    __slots__ = ("colors",)

    def __init__(self, color_stops: bytes) -> None:
        self.colors: list[int] = PaletteLUT256._build_lookup(color_stops)

    @staticmethod
    def _build_lookup(color_stops: bytes) -> list[int]:
        if len(color_stops) == 0:
            return [0] * 256
        if len(color_stops) % 4 != 0:
            raise ValueError("Color stops length must be a multiple of 4")

        anchored_stops = color_stops[:]
        if anchored_stops[0] != 0:
            anchored_stops = bytes([0, 0, 0, 0]) + anchored_stops
        if anchored_stops[-4] != 255:
            anchored_stops = anchored_stops + bytes([255, 0, 0, 0])

        lookup_palette: list[int] = [0] * 256

        for anchor_index in range(0, len(anchored_stops) - 4, 4):
            start_index = anchored_stops[anchor_index]
            start_r = anchored_stops[anchor_index + 1]
            start_g = anchored_stops[anchor_index + 2]
            start_b = anchored_stops[anchor_index + 3]

            end_index = anchored_stops[anchor_index + 4]
            end_r = anchored_stops[anchor_index + 5]
            end_g = anchored_stops[anchor_index + 6]
            end_b = anchored_stops[anchor_index + 7]

            lookup_palette[start_index] = Palette.pack_rgb(start_r, start_g, start_b)

            for i in range(start_index + 1, end_index):
                weight = (i - start_index) / (end_index - start_index)
                r = int(start_r + weight * (end_r - start_r))
                g = int(start_g + weight * (end_g - start_g))
                b = int(start_b + weight * (end_b - start_b))
                lookup_palette[i] = Palette.pack_rgb(r, g, b)

        # The loop only writes each segment's start color, so set the final stop here
        lookup_palette[255] = Palette.pack_rgb(
            anchored_stops[-3], anchored_stops[-2], anchored_stops[-1]
        )

        return lookup_palette

    def lookup(self, value: float) -> int:
        """Return the packed RGB color for ``value`` in ``[0.0, 1.0]``.

        Values at or below ``0.0`` map to the first color stop; values at or
        above ``1.0`` map to the last.
        """
        if value <= 0.0:
            return self.colors[0]
        if value >= 1.0:
            return self.colors[255]

        index = int(value * 255.0)
        return self.colors[index]

    def paint(self, values: list[float], count: int, pixels: list[int]) -> None:
        colors = self.colors
        low = colors[0]
        high = colors[255]
        for i in range(count):
            v = values[i]
            if v <= 0.0:
                pixels[i] = low
            elif v >= 1.0:
                pixels[i] = high
            else:
                pixels[i] = colors[int(v * 255.0)]

    def add_paint(self, values: list[float], count: int, pixels: list[int]) -> None:
        colors = self.colors
        low = colors[0]
        high = colors[255]
        for i in range(count):
            v = values[i]
            if v <= 0.0:
                c2 = low
            elif v >= 1.0:
                c2 = high
            else:
                c2 = colors[int(v * 255.0)]
            c1 = pixels[i]
            r = ((c1 >> 16) & 255) + ((c2 >> 16) & 255)
            g = ((c1 >> 8) & 255) + ((c2 >> 8) & 255)
            b = (c1 & 255) + (c2 & 255)
            if r > 255:
                r = 255
            if g > 255:
                g = 255
            if b > 255:
                b = 255
            pixels[i] = (r << 16) | (g << 8) | b
