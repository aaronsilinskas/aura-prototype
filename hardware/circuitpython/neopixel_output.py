"""NeoPixel effect output — one strip, multiple scope segments."""

from __future__ import annotations

from effects.effect import PixelBuffer
from engine.effects.output import EffectOutput
from engine.state import ScopeValue

TYPE_CHECKING = False

if TYPE_CHECKING:
    from adafruit_pixelbuf import PixelBuf

__all__ = ["NeoPixelEffectOutput"]


class NeoPixelEffectOutput(EffectOutput):
    """Routes scope-keyed pixel writes to the correct offset within a physical NeoPixel strip.

    Per-strip brightness is a hardware-init concern applied to the
    strip's ``PixelBuf`` at construction (the library scales it at
    ``show()``) — this output holds no brightness of its own and does no
    brightness or layer-compositing math; ``update_pixels`` receives one
    already-composed buffer from the active ``MergeStrategy`` and writes it
    verbatim.

    Args:
        strip: Strip object supporting slice assignment of packed RGB ints
            (``strip[start:stop] = colors``) and ``strip.show()``.
        scope_pixels: Mapping of scope key to a ``range`` of pixel indices
            within the strip.

    Raises:
        ValueError: *scope_pixels* is empty.
    """

    __slots__ = ("_scope_pixels", "_slices", "_strip", "_zeros")

    def __init__(
        self,
        strip: PixelBuf,
        scope_pixels: dict[str, range],
    ) -> None:
        if not scope_pixels:
            raise ValueError("NeoPixelEffectOutput needs at least one scope in scope_pixels")
        super().__init__()
        self._strip = strip
        self._scope_pixels: dict[str, range] = scope_pixels
        self.scopes: list[ScopeValue] = [ScopeValue(key) for key in scope_pixels]
        self.min_resolution: int = max(len(r) for r in scope_pixels.values())
        self._slices = {key: slice(r.start, r.stop) for key, r in scope_pixels.items()}
        self._zeros = {key: [0] * len(r) for key, r in scope_pixels.items()}

    def create_buffer(self, scope_key: str) -> PixelBuffer:
        return PixelBuffer(len(self._scope_pixels[scope_key]))

    def update_pixels(self, scope_key: str, buffer: PixelBuffer) -> None:
        # The buffer is one create_buffer made for this key, so its list fills
        # the segment exactly: one slice write, no call per pixel.
        # Stub defect: circuitpython-stubs types a slice write's value as a 1-tuple
        # or an invariant List, so it rejects list[int]; the firmware takes any
        # sized iterable of colours. Upstream report drafted in
        # https://github.com/aaronsilinskas/aura-prototype/issues/1558; swap in its
        # adafruit/circuitpython URL once filed.
        self._strip[self._slices[scope_key]] = buffer.raw  # type: ignore[assignment]

    def clear_pixels(self, scope_key: str) -> None:
        # Stub defect, as in update_pixels (issues/1558).
        self._strip[self._slices[scope_key]] = self._zeros[scope_key]  # type: ignore[assignment]

    def flush(self) -> None:
        self._strip.show()
