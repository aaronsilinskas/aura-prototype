"""RP2040/RP2350 NeoPixel strip whose ``show()`` starts a DMA write and returns.

The stock ``neopixel`` driver blocks the CPU while a strip's data clocks out,
about 30 µs a pixel. :class:`PioNeoPixel` keeps the same ``PixelBuf`` (so pixel
order, brightness and indexing behave as the stock driver's do) and replaces
only the transmit: each frame is copied into one of two DMA buffers and handed
to the strip's own PIO state machine with ``background_write``.

Frame format
------------
Each DMA buffer holds one frame as 32-bit words: a header word holding the
frame's bit count minus one, then the pixel bytes, then zero padding to a whole
word. ``PixelBuf`` builds the header and padding itself, as the ``header`` and
``trailer`` it sends with every frame (see :func:`frame_bounds`). The PIO
program clocks out exactly that many bits, then holds the line low for the
reset gap that latches the frame, so frames queued back to back stay apart.

PIO budget
----------
Each strip holds one state machine for the whole boot, and the program takes
11 of a PIO block's 32 instruction slots, shared by every strip in that block.
The stock driver isn't a fallback when none is free: on RP2040/RP2350 its
``show()`` claims a state machine of its own for each write.
"""

from __future__ import annotations

import adafruit_pixelbuf

TYPE_CHECKING = False

if TYPE_CHECKING:
    from typing import Final

    import microcontroller
    import rp2pio

__all__ = ["PioNeoPixel", "PioStripWriter", "frame_bounds", "make_strip_state_machine"]

# 800 kHz data, 10 state-machine clocks a bit (see _PIO_SOURCE).
_SM_HZ: Final = 8_000_000

_WORD_BYTES: Final = 4

# One bit is 10 clocks: low for 3 (`out`), high for 2 (`jmp !x`), then high
# for 5 more for a one or low for 5 for a zero. The latch loop holds the line
# low for 6 x 32 x 16 clocks, about 385 µs, longer than the 280 µs reset the
# newest WS2812B parts need. With autopull on, the `pull block` that starts a
# frame is a fence: if the header was already autopulled it does nothing.
_PIO_SOURCE: Final = """
.program aura_neopixel
.side_set 1
    pull block          side 0
    out y, 32           side 0
bitloop:
    out x, 1            side 0 [2]
    jmp !x do_zero      side 1 [1]
    jmp y-- bitloop     side 1 [4]
    jmp latch           side 0
do_zero:
    jmp y-- bitloop     side 0 [4]
latch:
    set y, 5            side 0
latch_outer:
    set x, 31           side 0
latch_inner:
    jmp x-- latch_inner side 0 [15]
    jmp y-- latch_outer side 0
"""


def frame_bounds(pixel_bytes: int) -> tuple[bytes, bytes]:
    """Return the header and trailer that wrap *pixel_bytes* bytes of pixels into one frame.

    The header is big-endian because each word is byte-swapped on its way to
    the state machine, which then reads the pixel bytes in order.
    """
    bits = pixel_bytes * 8 - 1
    header = bytes(((bits >> 24) & 0xFF, (bits >> 16) & 0xFF, (bits >> 8) & 0xFF, bits & 0xFF))
    return header, bytes(-pixel_bytes % _WORD_BYTES)


def make_strip_state_machine(pin: microcontroller.Pin) -> rp2pio.StateMachine:
    """Build one ``rp2pio.StateMachine`` clocking frames out on *pin*.

    The ``rp2pio`` and ``adafruit_pioasm`` imports happen here, so this module
    imports on boards without PIO.
    """
    import adafruit_pioasm
    import rp2pio

    program = adafruit_pioasm.Program(_PIO_SOURCE)
    return rp2pio.StateMachine(
        program.assembled,
        _SM_HZ,
        first_sideset_pin=pin,
        auto_pull=True,
        pull_threshold=32,
        out_shift_right=False,
        **program.pio_kwargs,
    )


class PioStripWriter:
    """Hands frames to a state machine by DMA, double-buffered.

    Each frame is copied into whichever of two buffers DMA is not reading and
    queued with ``background_write``, so the CPU never writes a buffer while
    DMA still reads it. ``write`` returns once the frame is queued; it waits
    only if the frame before last hasn't finished, which happens only when
    frames come faster than the strip takes them.

    Args:
        state_machine: A state machine built by :func:`make_strip_state_machine`.
        frame_bytes: The length of every frame, a whole number of words.
    """

    __slots__ = ("_buffers", "_next", "_sm", "_words")

    def __init__(self, state_machine: rp2pio.StateMachine, frame_bytes: int) -> None:
        self._sm = state_machine
        self._buffers = (bytearray(frame_bytes), bytearray(frame_bytes))
        self._words = tuple(memoryview(buffer).cast("I") for buffer in self._buffers)
        self._next = 0

    def write(self, frame: bytearray) -> None:
        """Queue *frame* behind any frame still going out, and return.

        ``pending_write`` counts the queued buffers DMA hasn't started. At 0,
        the frame queued last has started, so the buffer before it, the one
        this frame fills, is free.
        """
        sm = self._sm
        while sm.pending_write:
            pass
        index = self._next
        self._buffers[index][:] = frame
        sm.background_write(self._words[index], swap=True)
        self._next = 1 - index


class PioNeoPixel(adafruit_pixelbuf.PixelBuf):
    """A NeoPixel strip on *pin* whose ``show()`` returns once its frame is queued.

    Takes the stock ``neopixel.NeoPixel`` arguments it is used with, and never
    writes on assignment (``auto_write`` is off).
    """

    __slots__ = ("_writer",)

    def __init__(
        self, pin: microcontroller.Pin, n: int, *, pixel_order: str, brightness: float
    ) -> None:
        pixel_bytes = n * len(pixel_order)
        header, trailer = frame_bounds(pixel_bytes)
        super().__init__(
            n,
            byteorder=pixel_order,
            brightness=brightness,
            auto_write=False,
            header=header,
            trailer=trailer,
        )
        self._writer = PioStripWriter(
            make_strip_state_machine(pin), len(header) + pixel_bytes + len(trailer)
        )

    def _transmit(self, buffer: bytearray) -> None:
        self._writer.write(buffer)
