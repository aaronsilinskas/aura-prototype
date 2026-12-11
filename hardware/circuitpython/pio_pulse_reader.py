"""RP2040/RP2350 PIO-backed IR :class:`PulseReader` adapter.

``pulseio.PulseIn`` on these chips samples its pin once a microsecond and
interrupts the CPU every 32 samples to count the run lengths in C, whether or
not anything is being sent: about 5% of the CPU per receiver on an RP2350.
:class:`PioPulseReader` times each pulse inside the state machine instead and
hands the CPU one word per edge, which DMA writes into a ring buffer, so an
idle receiver costs the CPU nothing.

Timing model
------------
The state machine runs at 2 MHz, and each pass of its mark or space loop takes
two clocks, so it counts pulses in whole microseconds. A pulse word is the
count, with bit 16 set so that no word is ever 0, the reader's mark for a ring
slot not yet written. A pulse longer than :data:`LONGEST_PULSE_US` reads as
that length; after an overlong space the state machine waits for the next mark
without reporting anything else, as ``PulseIn`` caps its pulses at 65535 µs.
"""

from __future__ import annotations

from array import array

from hardware.shared.ir_transport import PulseReader

TYPE_CHECKING = False

if TYPE_CHECKING:
    from typing import Final

    import microcontroller
    import rp2pio

__all__ = ["LONGEST_PULSE_US", "PioPulseReader", "make_reader_state_machine", "pulse_word"]

_SM_HZ: Final = 2_000_000

LONGEST_PULSE_US: Final = 0xFFFF
_WORD_MARK: Final = 0x10000

# Pulses the ring holds between two reads.
_RING_SIZE: Final = 256

# The receiver idles high, so a mark is the pin low. x counts down from y
# (LONGEST_PULSE_US) once a microsecond; a pulse ends when the pin changes,
# and `in y, 1` / `in x, 16` push _WORD_MARK | x, the count left. An overlong
# pulse runs x out and reports 0 left, the longest pulse.
_PIO_SOURCE: Final = """
.program ir_pulse_timer
    mov osr, ~null
    out y, 16
.wrap_target
    wait 0 pin 0
mark_start:
    mov x, y
mark:
    jmp pin mark_end
    jmp x-- mark
    mov x, null
    wait 1 pin 0
mark_end:
    in y, 1
    in x, 16
    push noblock
    mov x, y
space:
    jmp pin space_high
    in y, 1
    in x, 16
    push noblock
    jmp mark_start
space_high:
    jmp x-- space
    mov x, null
    in y, 1
    in x, 16
    push noblock
.wrap
"""


def pulse_word(duration_us: int) -> int:
    """Return the word the state machine pushes for a pulse of *duration_us*."""
    return _WORD_MARK | (LONGEST_PULSE_US - duration_us)


def make_reader_state_machine(pin: microcontroller.Pin) -> rp2pio.StateMachine:
    """Build one ``rp2pio.StateMachine`` timing the pulses on *pin*.

    The ``rp2pio`` / ``adafruit_pioasm`` imports happen here, not at module
    load, so this module imports cleanly on boards without PIO.
    """
    import adafruit_pioasm
    import rp2pio

    program = adafruit_pioasm.Program(_PIO_SOURCE)
    return rp2pio.StateMachine(
        program.assembled,
        _SM_HZ,
        first_in_pin=pin,
        jmp_pin=pin,
        in_shift_right=False,
        **program.pio_kwargs,
    )


class PioPulseReader(PulseReader):
    """Reads IR pulses an ``rp2pio.StateMachine`` timed, one at a time.

    Starts a looping background read of the state machine into a ring of
    *ring_size* pulse words, and reads each word back, clearing its slot, in
    the order the DMA wrote them.

    Args:
        state_machine: A state machine running the pulse-timer program (see
            :func:`make_reader_state_machine`).
        ring_size: Pulses the ring holds between two reads.
    """

    __slots__ = ("_next", "_ring", "_sm", "buffer_full_on_poll")

    def __init__(self, state_machine: rp2pio.StateMachine, ring_size: int = _RING_SIZE) -> None:
        # "I" is four bytes on both CPython and CircuitPython; DMA writes whole words.
        self._ring = array("I", bytes(4 * ring_size))
        self._next = 0
        self.buffer_full_on_poll: int = 0
        # Held so the state machine, and the DMA into the ring, live as long as the reader.
        self._sm = state_machine
        state_machine.background_read(loop=self._ring)

    def read_pulse(self) -> int | None:
        """Return the oldest unread pulse duration in µs, or ``None``.

        Non-blocking. Increments ``buffer_full_on_poll`` when the slot behind
        the one read is already written again, so the ring was full and the
        DMA may have overwritten unread pulses.
        """
        ring = self._ring
        i = self._next
        word = ring[i]
        if word == 0:
            return None
        ring[i] = 0
        if ring[i - 1]:
            self.buffer_full_on_poll += 1
        i += 1
        self._next = 0 if i == len(ring) else i
        return LONGEST_PULSE_US - (word & LONGEST_PULSE_US)
