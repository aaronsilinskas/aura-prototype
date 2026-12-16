"""Behaviour-driven tests for the tick ``build_scene_boot`` hands back, the
per-tick body the device and the Simulated device share: each test boots the
probe scene and checks what its rule hears.
"""

import pytest

from engine.input import AccelerationData, ButtonData, InputEvents, MagneticData
from engine.log import Logger
from engine.network import NetworkEvents
from engine.tests.helpers import FrozenTimer, SpyNetworkControls
from engine.timer import Timer
from hardware.shared.debounced_buttons import DebouncedButtons
from hardware.shared.device_hardware import DeviceHardware
from hardware.shared.ir_transceiver import InfraredTransceiver
from hardware.shared.polled_part import PolledPart
from hardware.shared.polled_sensor import PolledSensor
from hardware.shared.radio_transceiver import RadioTransceiver
from hardware.shared.tests.ir_fakes import EmitterWriterFactory, ReplayingPulseReader, aura_pulses
from hardware.shared.tests.recording_parts import ScriptedRadioTransport


def _hw(
    probe,
    buttons=None,
    accelerometer=None,
    magnetometer=None,
    ir=None,
    radio=None,
    other_polled=(),
):
    """Return a DeviceHardware of CPython-safe fakes, carrying the probe's card.

    Its ``polled`` lists every part given, as the Device assembly lists what it
    built, followed by ``other_polled``.
    """
    buttons = buttons if buttons is not None else DebouncedButtons([])
    built = (buttons, accelerometer, magnetometer, radio, ir)
    return DeviceHardware(
        outputs=[],
        buttons=buttons,
        accelerometer=accelerometer,
        magnetometer=magnetometer,
        network_controls=SpyNetworkControls(),
        ir=ir,
        radio=radio,
        storage=probe.storage,
        capabilities=frozenset(),
        polled=tuple(part for part in built if part is not None) + tuple(other_polled),
    )


def test_each_tick_delivers_one_sensors_event_carrying_the_debounced_button_states(probe):
    tick = probe.boot(_hw(probe, buttons=DebouncedButtons([("A", lambda: True)]))).tick

    tick()

    [sensors] = probe.events(InputEvents.Sensors)
    assert sensors.buttons.get("A") == ButtonData.UP


def test_every_tick_queues_a_sensors_event_even_with_no_part_to_read(probe):
    # A PhaseRule's declared end is checked on Sensors, so it must arrive every tick.
    tick = probe.boot(_hw(probe)).tick

    for _ in range(5):
        tick()

    assert len(probe.events(InputEvents.Sensors)) == 5


def test_ticks_reuse_one_sensors_event_and_button_buffer_instead_of_allocating(probe):
    tick = probe.boot(_hw(probe, buttons=DebouncedButtons([("A", lambda: True)]))).tick

    tick()
    tick()
    tick()

    first, *rest = probe.events(InputEvents.Sensors)
    assert len(rest) == 2
    assert all(event is first for event in rest)
    assert all(event.buttons is first.buttons for event in rest)


def test_the_sensors_event_carries_the_latest_accelerometer_and_magnetometer_readings(probe):
    hw = _hw(
        probe,
        accelerometer=PolledSensor(
            lambda: (1.0, 2.0, 3.0), AccelerationData(0.0, 0.0, 0.0), "accelerometer", Logger.SILENT
        ),
        magnetometer=PolledSensor(
            lambda: (4.0, 5.0, 6.0), MagneticData(0.0, 0.0, 0.0), "magnetometer", Logger.SILENT
        ),
    )
    tick = probe.boot(hw).tick

    tick()

    [event] = probe.events(InputEvents.Sensors)
    assert event.acceleration is not None
    assert event.magnetic is not None
    assert (event.acceleration.x, event.acceleration.y, event.acceleration.z) == (1.0, 2.0, 3.0)
    assert (event.magnetic.x, event.magnetic.y, event.magnetic.z) == (4.0, 5.0, 6.0)


def test_a_device_without_an_accelerometer_or_magnetometer_reports_none_for_them(probe):
    tick = probe.boot(_hw(probe)).tick

    tick()

    [event] = probe.events(InputEvents.Sensors)
    assert event.acceleration is None
    assert event.magnetic is None


def _ir_over(reader: ReplayingPulseReader) -> InfraredTransceiver:
    """A receive-only InfraredTransceiver over *reader*."""
    return InfraredTransceiver([reader], {}, EmitterWriterFactory())


def test_a_received_ir_packet_reaches_the_rules_as_ir_received_in_the_same_tick(probe):
    # Every pulse 200 µs longer, so the packet decodes with a margin below perfect.
    reader = ReplayingPulseReader([pulse + 200 for pulse in aura_pulses(b"\x01\x02")])
    tick = probe.boot(_hw(probe, ir=_ir_over(reader))).tick

    tick()

    [event] = probe.events(NetworkEvents.IRReceived)
    assert event.data == b"\x01\x02"
    assert event.signal_strength == pytest.approx(0.5)
    assert event.error_margin == 200


def test_the_ir_is_polled_once_per_tick_so_queued_packets_arrive_one_tick_apart(probe):
    reader = ReplayingPulseReader(aura_pulses(b"\x01") + aura_pulses(b"\x02"))
    tick = probe.boot(_hw(probe, ir=_ir_over(reader))).tick

    tick()
    assert [event.data for event in probe.events(NetworkEvents.IRReceived)] == [b"\x01"]

    tick()
    assert [event.data for event in probe.events(NetworkEvents.IRReceived)] == [b"\x01", b"\x02"]


def test_a_received_radio_packet_reaches_the_rules_as_radio_received_in_the_same_tick(probe):
    radio = RadioTransceiver(ScriptedRadioTransport([(42, b"\x09")]))
    tick = probe.boot(_hw(probe, radio=radio)).tick

    tick()

    [event] = probe.events(NetworkEvents.RadioReceived)
    assert event.data == b"\x09"
    assert event.sender == "42"


class _CountingPart(PolledPart):
    """A Polled part the tick has never heard of: counts its updates."""

    def __init__(self) -> None:
        self.update_count = 0

    def update(self, elapsed: float) -> None:
        self.update_count += 1


def test_the_radio_and_other_polled_parts_are_updated_every_tick_even_when_no_event_results(
    probe,
):
    transport = ScriptedRadioTransport()
    part = _CountingPart()
    hw = _hw(probe, radio=RadioTransceiver(transport), other_polled=(part,))
    tick = probe.boot(hw).tick

    tick()
    tick()

    assert (transport.receive_calls, part.update_count) == (2, 2)
    assert probe.events(NetworkEvents.RadioReceived) == []


def test_the_ir_drains_its_reader_every_tick_even_when_no_packet_decodes(probe):
    reader = ReplayingPulseReader()
    tick = probe.boot(_hw(probe, ir=_ir_over(reader))).tick

    for _ in range(2):
        reader.load([100, 100, 100])  # too short for any frame: decodes nothing
        tick()
        assert reader.read_pulse() is None

    assert probe.events(NetworkEvents.IRReceived) == []


def test_the_ir_telemetry_line_prints_at_most_once_per_second_of_scene_time(probe, capsys):
    timer = FrozenTimer()
    reader = ReplayingPulseReader()
    tick = probe.boot(_hw(probe, ir=_ir_over(reader)), timer=timer).tick

    for _ in range(5):
        reader.load(aura_pulses(b"\x01"))  # a new packet every tick, so the counters change
        timer.total += 0.3
        tick()

    # totals 0.3, 0.6, 0.9, 1.2 (prints), 1.5 -> one line inside the first 1.5 s
    [line] = capsys.readouterr().out.splitlines()
    assert "packets_surfaced=4" in line.split()


def test_no_telemetry_prints_when_the_ir_reports_no_change(probe, capsys):
    timer = FrozenTimer()
    tick = probe.boot(_hw(probe, ir=_ir_over(ReplayingPulseReader())), timer=timer).tick
    timer.total = 5.0
    tick()
    capsys.readouterr()

    timer.total = 10.0
    tick()

    assert capsys.readouterr().out == ""


class _ScriptedClock(Timer):
    """A clock whose successive updates last the scripted *steps*, one per update."""

    def __init__(self, *steps: float) -> None:
        super().__init__()
        self._steps = list(steps)

    def update(self) -> None:
        self.elapsed = self._steps.pop(0)
        self.total += self.elapsed


class _ElapsedRecordingPart(PolledPart):
    """A Polled part that records the elapsed time of every update it is given."""

    def __init__(self) -> None:
        self.seen: list[float] = []

    def update(self, elapsed: float) -> None:
        self.seen.append(elapsed)


def test_a_polled_part_is_updated_with_the_elapsed_time_of_the_current_tick(probe):
    part = _ElapsedRecordingPart()
    tick = probe.boot(_hw(probe, other_polled=(part,)), timer=_ScriptedClock(0.5, 0.25)).tick

    tick()
    tick()

    assert part.seen == [0.5, 0.25]


def test_the_rules_see_the_same_elapsed_time_the_polled_parts_got_that_tick(probe):
    part = _ElapsedRecordingPart()
    tick = probe.boot(_hw(probe, other_polled=(part,)), timer=_ScriptedClock(0.5)).tick

    tick()

    assert probe.state().elapsed == part.seen[-1] == 0.5
