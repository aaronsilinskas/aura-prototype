"""Tests for the PIO NeoPixel strip's frame format and its double-buffered DMA writer.

``rp2pio`` and ``adafruit_pixelbuf`` exist only on the board, so a fake state
machine stands in for the first, and a minimal ``PixelBuf`` for the second.
What the PIO program does with a frame is checked on the board, not here.
"""

import sys
import types
from typing import TYPE_CHECKING, cast

import pytest

if TYPE_CHECKING:
    import rp2pio


class _FakePixelBuf:
    """``adafruit_pixelbuf.PixelBuf``: ``show()`` transmits header, pixel bytes and trailer."""

    def __init__(self, n: int, **kwargs: object) -> None:
        self.n = n
        self.kwargs = kwargs
        order = cast("str", kwargs["byteorder"])
        self.pixel_bytes = bytearray(n * len(order))

    def show(self) -> None:
        header = cast("bytes", self.kwargs["header"])
        trailer = cast("bytes", self.kwargs["trailer"])
        self._transmit(bytearray(header) + self.pixel_bytes + bytearray(trailer))  # type: ignore[attr-defined]


sys.modules.setdefault("adafruit_pixelbuf", types.ModuleType("adafruit_pixelbuf"))
sys.modules["adafruit_pixelbuf"].PixelBuf = _FakePixelBuf  # type: ignore[attr-defined]

from hardware.circuitpython.pio_neopixel import (  # noqa: E402
    PioStripWriter,
    frame_bounds,
)


class _FakeStateMachine:
    """``rp2pio.StateMachine`` recording each queued buffer, as DMA will read it.

    ``unstarted`` is how many queued buffers DMA hasn't started; each read of
    ``pending_write`` reports it, then lets DMA start one, as time passing
    would while the writer waits.
    """

    def __init__(self) -> None:
        self.unstarted = 0
        self.polls = 0
        self.queued: list[tuple[memoryview, bool]] = []

    @property
    def pending_write(self) -> int:
        self.polls += 1
        pending = self.unstarted
        if pending:
            self.unstarted -= 1
        return pending

    def background_write(self, words: memoryview, *, swap: bool) -> None:
        self.queued.append((words, swap))


def _writer(frame_bytes: int = 8) -> tuple[PioStripWriter, _FakeStateMachine]:
    sm = _FakeStateMachine()
    return PioStripWriter(cast("rp2pio.StateMachine", sm), frame_bytes), sm


def test_frame_header_is_the_bit_count_minus_one_big_endian() -> None:
    header, _trailer = frame_bounds(75 * 3)

    assert header == (75 * 3 * 8 - 1).to_bytes(4, "big")


@pytest.mark.parametrize(("pixel_bytes", "padding"), [(72, 0), (225, 3), (226, 2), (227, 1)])
def test_frame_trailer_pads_header_and_pixels_to_whole_words(
    pixel_bytes: int, padding: int
) -> None:
    header, trailer = frame_bounds(pixel_bytes)

    assert (trailer, (len(header) + pixel_bytes + len(trailer)) % 4) == (bytes(padding), 0)


def test_write_queues_the_frame_as_byte_swapped_words() -> None:
    writer, sm = _writer()

    writer.write(bytearray(b"\x00\x00\x00\x0f\x12\x34\x56\x00"))

    ((words, swap),) = sm.queued
    assert (words.format, bytes(words), swap) == ("I", b"\x00\x00\x00\x0f\x12\x34\x56\x00", True)


def test_write_queues_a_copy_so_the_next_render_cannot_change_a_frame_in_flight() -> None:
    writer, sm = _writer()
    frame = bytearray(b"\x00\x00\x00\x0f\x12\x34\x56\x00")

    writer.write(frame)
    frame[4] = 0xFF

    assert bytes(sm.queued[0][0])[4] == 0x12


def test_consecutive_frames_alternate_between_two_buffers() -> None:
    writer, sm = _writer()

    for value in range(3):
        writer.write(bytearray([value] * 8))

    buffers = [words.obj for words, _swap in sm.queued]
    assert (buffers[0] is not buffers[1], buffers[2] is buffers[0]) == (True, True)


def test_write_waits_for_the_previous_frame_to_start_before_refilling_the_buffer_before_it() -> (
    None
):
    writer, sm = _writer()
    writer.write(bytearray(8))
    writer.write(bytearray(8))
    sm.unstarted = 2
    sm.polls = 0

    writer.write(bytearray([7] * 8))

    assert (sm.polls, sm.unstarted, bytes(sm.queued[-1][0])) == (3, 0, bytes([7] * 8))
