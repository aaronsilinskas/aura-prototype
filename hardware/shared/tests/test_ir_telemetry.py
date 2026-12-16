"""Behaviour-driven tests for the IR receive-path telemetry and its counter owners."""

import tracemalloc

from hardware.shared.ir_codecs.base import InfraredDecoder
from hardware.shared.ir_telemetry import (
    IrTelemetryGate,
    IrTelemetrySnapshot,
    format_ir_telemetry_line,
)
from hardware.shared.ir_transceiver import _InfraredReceiver
from hardware.shared.ir_transport import PulseReader


def _snapshot(**overrides) -> IrTelemetrySnapshot:
    fields = {
        "pulses_seen": 0,
        "buffer_full_on_poll": 0,
        "packets_started": 0,
        "preamble_reject": 0,
        "mark_reject": 0,
        "space_reject": 0,
        "packets_completed": 0,
        "packets_surfaced": 0,
        "pulses_dropped_transmitting": 0,
    }
    fields.update(overrides)
    return IrTelemetrySnapshot(**fields)


def test_format_line_matches_the_exact_serial_summary_string():
    """Regression pin: this is the exact line ``run_scene`` prints to the
    serial console, asserted byte-for-byte so a refactor cannot silently
    change what downstream log consumers see.
    """
    snapshot = _snapshot(
        pulses_seen=10,
        buffer_full_on_poll=1,
        packets_started=2,
        preamble_reject=3,
        mark_reject=4,
        space_reject=5,
        packets_completed=6,
        packets_surfaced=7,
        pulses_dropped_transmitting=9,
    )

    line = format_ir_telemetry_line(snapshot)

    assert line == (
        "ir: pulses_seen=10 buffer_full_on_poll=1 packets_started=2 "
        "preamble_reject=3 mark_reject=4 space_reject=5 packets_completed=6 "
        "packets_surfaced=7 pulses_dropped_transmitting=9"
    )


def test_gate_returns_line_on_first_poll():
    """The very first poll has no prior baseline, so it always reports."""
    gate = IrTelemetryGate()

    result = gate.poll(_snapshot())

    assert result is not None


def test_gate_returns_none_when_nothing_changed_since_last_poll():
    gate = IrTelemetryGate()
    gate.poll(_snapshot())

    assert gate.poll(_snapshot()) is None


def test_gate_returns_line_when_a_counter_changed():
    gate = IrTelemetryGate()
    gate.poll(_snapshot())

    result = gate.poll(_snapshot(pulses_seen=1))

    assert result is not None
    assert "pulses_seen=1" in result


def test_gate_does_not_report_again_until_another_change():
    gate = IrTelemetryGate()
    gate.poll(_snapshot())
    gate.poll(_snapshot(packets_surfaced=1))

    assert gate.poll(_snapshot(packets_surfaced=1)) is None


def test_gate_poll_allocates_nothing_when_unchanged():
    """The no-pulse tick is the common hot path and must not allocate."""
    gate = IrTelemetryGate()
    snapshot = _snapshot()
    gate.poll(snapshot)  # warm up / establish baseline

    tracemalloc.start()
    before = tracemalloc.take_snapshot()

    for _ in range(100):
        gate.poll(snapshot)

    after = tracemalloc.take_snapshot()
    tracemalloc.stop()

    diff = [
        stat
        for stat in after.compare_to(before, "lineno")
        if "ir_telemetry.py" in stat.traceback[0].filename and stat.size_diff > 0
    ]
    assert not diff, f"Unexpected allocations in ir_telemetry.py during unchanged poll: {diff}"


def test_ir_telemetry_field_ownership_partitions_every_snapshot_field_with_no_overlap():
    """Each IrTelemetrySnapshot field has exactly one declared owner —
    InfraredDecoder, PulseReader, or the receiver. A counter with no
    owner (missing from the union) or two owners (present in more than one
    tuple) fails this test.
    """
    # Receiver seam: the receiver's own field tuple has no transceiver route,
    # and an overlap would silently overwrite a counter in the telemetry line.
    owned_field_tuples = [
        InfraredDecoder.OWNED_TELEMETRY_FIELDS,
        PulseReader.OWNED_TELEMETRY_FIELDS,
        _InfraredReceiver.OWNED_TELEMETRY_FIELDS,
    ]

    union: set[str] = set()
    for fields in owned_field_tuples:
        assert union.isdisjoint(fields), f"{fields} overlaps an already-claimed field"
        union.update(fields)

    assert union == set(IrTelemetrySnapshot.FIELDS)
