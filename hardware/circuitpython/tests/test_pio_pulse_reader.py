"""Tests for PioPulseReader, the RP2040/RP2350 PIO-backed IR PulseReader.

``rp2pio`` doesn't exist on CPython, so a fake state machine stands in for it.
Its ``background_read`` keeps the ring buffer the reader hands it, and
``capture`` writes pulse words into that ring the way the DMA does: in order,
wrapping at its end.
"""

from typing import TYPE_CHECKING, cast

from hardware.circuitpython.pio_pulse_reader import (
    LONGEST_PULSE_US,
    PioPulseReader,
    pulse_word,
)

if TYPE_CHECKING:
    import rp2pio


class _FakeStateMachine:
    """An ``rp2pio.StateMachine`` whose background read is a ring the test fills."""

    def __init__(self) -> None:
        self.loop: object = None
        self._next = 0

    def background_read(self, *, loop: object) -> None:
        self.loop = loop

    def capture(self, *durations_us: int) -> None:
        ring = cast("list[int]", self.loop)
        for duration in durations_us:
            ring[self._next] = pulse_word(duration)
            self._next = (self._next + 1) % len(ring)


def _reader(ring_size: int = 8) -> tuple[PioPulseReader, _FakeStateMachine]:
    sm = _FakeStateMachine()
    return PioPulseReader(cast("rp2pio.StateMachine", sm), ring_size), sm


def _read_all(reader: PioPulseReader) -> list[int]:
    pulses = []
    while (pulse := reader.read_pulse()) is not None:
        pulses.append(pulse)
    return pulses


def test_read_pulse_returns_none_before_any_pulse_is_captured():
    reader, _sm = _reader()

    assert reader.read_pulse() is None


def test_read_pulse_returns_captured_durations_oldest_first():
    reader, sm = _reader()
    sm.capture(4000, 3000, 500)

    assert _read_all(reader) == [4000, 3000, 500]


def test_each_captured_pulse_is_read_once():
    reader, sm = _reader()
    sm.capture(4000)
    reader.read_pulse()

    assert reader.read_pulse() is None


def test_read_pulse_follows_the_capture_around_the_end_of_the_ring():
    reader, sm = _reader(ring_size=4)
    sm.capture(1, 2, 3)
    _read_all(reader)
    sm.capture(4, 5, 6)

    assert _read_all(reader) == [4, 5, 6]


def test_an_overlong_pulse_reads_as_the_longest_pulse():
    reader, sm = _reader()
    sm.capture(LONGEST_PULSE_US)

    assert reader.read_pulse() == LONGEST_PULSE_US


def test_a_pulse_word_stays_a_small_int_so_reading_it_allocates_nothing():
    assert max(pulse_word(0), pulse_word(LONGEST_PULSE_US)) < 2**30


def test_no_buffer_overrun_is_counted_while_reads_keep_up():
    reader, sm = _reader(ring_size=4)
    for _ in range(3):
        sm.capture(1, 2, 3)
        _read_all(reader)

    assert reader.buffer_full_on_poll == 0


def test_a_capture_that_laps_the_reader_counts_a_buffer_overrun():
    reader, sm = _reader(ring_size=4)
    sm.capture(1, 2, 3, 4, 5)

    reader.read_pulse()

    assert reader.buffer_full_on_poll == 1
