"""Stub CircuitPython-only hardware modules so the hardware code imports under CPython for tests."""

import sys
import types
from typing import Any, ClassVar


def _fake_module(name: str, **attrs: object) -> types.ModuleType:
    """Build a module named ``name`` holding ``attrs``, without registering it."""
    module = types.ModuleType(name)
    for attr, value in attrs.items():
        setattr(module, attr, value)
    return module


for _name in (
    "audiobusio",
    "audiocore",
    "audiomixer",
    "board",
    "busio",
    "digitalio",
    "neopixel",
    "pulseio",
):
    sys.modules.setdefault(_name, types.ModuleType(_name))

sys.modules.setdefault("microcontroller", _fake_module("microcontroller", Pin=type("Pin", (), {})))

_board = sys.modules["board"]


sys.modules.setdefault("adafruit_is31fl3741", _fake_module("adafruit_is31fl3741", MUST_BUFFER=1))
sys.modules.setdefault(
    "adafruit_is31fl3741.adafruit_rgbmatrixqt",
    _fake_module(
        "adafruit_is31fl3741.adafruit_rgbmatrixqt",
        Adafruit_RGBMatrixQT=type("Adafruit_RGBMatrixQT", (), {}),
    ),
)


class _Effect:
    """Minimal stub for adafruit_drv2605.Effect with equality comparison."""

    __slots__ = ("id",)

    def __init__(self, id: int) -> None:
        self.id = id

    def __eq__(self, other: object) -> bool:
        if isinstance(other, _Effect):
            return self.id == other.id
        return NotImplemented

    def __repr__(self) -> str:
        return f"Effect({self.id})"


class _Pause:
    """Minimal stub for adafruit_drv2605.Pause with equality comparison."""

    __slots__ = ("duration",)

    def __init__(self, duration: int) -> None:
        self.duration = duration

    def __eq__(self, other: object) -> bool:
        if isinstance(other, _Pause):
            return self.duration == other.duration
        return NotImplemented

    def __repr__(self) -> str:
        return f"Pause({self.duration})"


sys.modules["adafruit_drv2605"] = _fake_module("adafruit_drv2605", Effect=_Effect, Pause=_Pause)


sys.modules.setdefault(
    "adafruit_rfm69", _fake_module("adafruit_rfm69", RFM69=type("RFM69", (), {}))
)


sys.modules.setdefault("sdcardio", _fake_module("sdcardio", SDCard=type("SDCard", (), {})))
sys.modules.setdefault(
    "storage",
    _fake_module("storage", VfsFat=type("VfsFat", (), {}), mount=lambda *args, **kwargs: None),
)


class FakePixelBuf:
    """``adafruit_pixelbuf.PixelBuf``: ``show()`` transmits header, pixel bytes and trailer.

    ``built`` holds the arguments the last one was constructed with.
    """

    built: ClassVar[dict[str, object]] = {}

    def __init__(
        self, n: int, *, byteorder: str, header: bytes, trailer: bytes, **kwargs: object
    ) -> None:
        FakePixelBuf.built = {"n": n, "byteorder": byteorder, **kwargs}
        self._header = header
        self._trailer = trailer
        self._pixel_bytes = bytearray(n * len(byteorder))

    def __setitem__(self, index: int, color: int) -> None:
        pass

    def show(self) -> None:
        self._transmit(bytearray(self._header) + self._pixel_bytes + bytearray(self._trailer))

    def _transmit(self, buffer: bytearray) -> None:
        raise NotImplementedError


class FakeStrip(list):
    """A strip's pixel list: slice writes behave as on ``PixelBuf``, and ``show`` is counted.

    Build one with ``fake_strip``, which types it to stand in for a ``PixelBuf``.
    """

    def __init__(self, count: int, fill: int = 0) -> None:
        super().__init__([fill] * count)
        self.shows = 0

    def __setitem__(self, key, value) -> None:
        if isinstance(key, slice) and len(range(*key.indices(len(self)))) != len(value):
            raise ValueError("a slice write must keep the strip's length")
        super().__setitem__(key, value)

    def show(self) -> None:
        self.shows += 1


def fake_strip(count: int, fill: int = 0) -> Any:
    return FakeStrip(count, fill)


sys.modules.setdefault(
    "adafruit_pixelbuf", _fake_module("adafruit_pixelbuf", PixelBuf=FakePixelBuf)
)
