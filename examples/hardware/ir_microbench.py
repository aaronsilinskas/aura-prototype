"""On-device microbenchmark of the IR subsystem's per-tick cost.

Deploy it and read the ``MB`` lines it prints::

    uv run python -m scripts.deploy_watch examples/hardware/ir_microbench.py \
        --until "MB end" --seconds 300

It reads the ``ir`` pins from the board's ``aura-device.json`` and runs inside
``microcontroller.internal_memory``, as ``app.run_scene`` runs a scene.

- ``steal.<reader>.<k>``: a fixed empty loop's time per pass with *k* readers
  of each kind open, before and after the line emitter sends a frame they all
  see. ``pulsein`` is ``pulseio.PulseIn``; ``pio`` is ``PioPulseReader``.
  Its rise over ``steal.none`` is CPU time the readers take in the background.
- ``idle.<reader>``: pulses each reader caught in 5 s with nothing sending.
- ``loop.<reader>``: the durations and payload each reader decoded from the
  line emitter's frame, to check the readers agree.
- ``part.*``: microseconds per call of each piece of the IR tick, with the
  whole transceiver built on each reader kind, the best of ``_ROUNDS`` rounds.
"""

from __future__ import annotations

import json
import time

import board
import microcontroller
import pulseio

from hardware.circuitpython.infrared_io import PulseInReader
from hardware.circuitpython.pio_pulse_reader import PioPulseReader, make_reader_state_machine
from hardware.circuitpython.pio_pulse_writer import PioPulseWriter, make_state_machine
from hardware.shared.ir_codecs.aura import AuraInfraredDecoder, AuraInfraredEncoder
from hardware.shared.ir_transceiver import InfraredTransceiver
from hardware.shared.ir_transport import PulseReader, _InfraredReceiver, _IrTransmitGate

TYPE_CHECKING = False

if TYPE_CHECKING:
    from collections.abc import Callable

_ROUNDS = 5
_PASSES = 5000
_PAYLOAD = b"\x01\x02\x03"
_IDLE_SECONDS = 5.0


def _report(name: str, *values: object) -> None:
    print("MB", name, *values)


def _best(run: Callable[[int], None], calls: int) -> float:
    best = -1.0
    for _ in range(_ROUNDS):
        start = time.monotonic_ns()
        run(calls)
        took = (time.monotonic_ns() - start) / 1000 / calls
        if best < 0.0 or took < best:
            best = took
    return best


def _loop_us() -> str:
    """Return the empty loop's µs per pass, mean and spread over the rounds."""
    times = []
    for _ in range(_ROUNDS):
        start = time.monotonic_ns()
        for _i in range(_PASSES):
            pass
        times.append((time.monotonic_ns() - start) / 1000 / _PASSES)
    return "mean=" + str(round(sum(times) / len(times), 3)) + " min=" + str(round(min(times), 3))


def _pins() -> tuple[list[object], dict[str, object]]:
    """Return the receiver pins and the emitter pins ``aura-device.json`` declares."""
    with open("/aura-device.json") as f:
        ir = json.load(f)["ir"]
    rx = ir["rx"] if isinstance(ir["rx"], list) else [ir["rx"]]
    emitters = {
        key: getattr(board, ir[key]) for key in ("line", "cone", "area_of_effect") if key in ir
    }
    return [getattr(board, name) for name in rx], emitters


def _send_frame(writer: PioPulseWriter) -> None:
    writer.write_pulses(AuraInfraredEncoder().encode(_PAYLOAD))
    while writer.is_busy():
        pass
    time.sleep(0.1)


def _drain(reader: PulseReader) -> list[int]:
    pulses = []
    while True:
        pulse = reader.read_pulse()
        if pulse is None:
            return pulses
        pulses.append(pulse)


def _decode(pulses: list[int]) -> bytearray | None:
    decoder = AuraInfraredDecoder()
    for pulse in pulses:
        packet = decoder.decode(pulse)
        if packet is not None:
            return packet
    return None


def _open_pulsein(pin: object) -> tuple[PulseReader, Callable[[], None]]:
    pulsein = pulseio.PulseIn(pin, maxlen=256, idle_state=True)
    return PulseInReader(pulsein), pulsein.deinit


def _open_pio(pin: object) -> tuple[PulseReader, Callable[[], None]]:
    sm = make_reader_state_machine(pin)
    return PioPulseReader(sm), sm.deinit


_OPENERS = (("pulsein", _open_pulsein), ("pio", _open_pio))


def _bench_steal(rx: list[object], writer: PioPulseWriter) -> None:
    _report("steal.none", _loop_us())
    for kind, open_reader in _OPENERS:
        for k in range(1, len(rx) + 1):
            opened = [open_reader(pin) for pin in rx[:k]]
            _report("steal." + kind + "." + str(k) + ".before_edge", _loop_us())
            if k == len(rx):
                time.sleep(_IDLE_SECONDS)
                _report("idle." + kind, [len(_drain(reader)) for reader, _ in opened])
            _send_frame(writer)
            caught = [_drain(reader) for reader, _ in opened]
            _report("steal." + kind + "." + str(k) + ".after_edge", _loop_us())
            if k == len(rx):
                for i, pulses in enumerate(caught):
                    _report("loop." + kind + "." + str(i), len(pulses), pulses[:6], _decode(pulses))
            for _, close in opened:
                close()


def _bench_parts(rx: list[object], emitter_pins: dict[str, object]) -> None:
    machines: list = []

    def make_writer(_emitter: str, pin: object) -> tuple[PioPulseWriter, str]:
        machines.append(make_state_machine(pin))
        return PioPulseWriter(machines[-1]), "pio"

    for kind, open_reader in _OPENERS:
        opened = [open_reader(pin) for pin in rx]
        ir = InfraredTransceiver([reader for reader, _ in opened], emitter_pins, make_writer)
        ir.send(_PAYLOAD, "line")
        while ir.busy("line"):
            pass
        time.sleep(0.1)
        ir.update(0.0)  # drains and discards the self-echo, releasing the gate
        ir.update(0.0)
        receiver = ir._receiver
        assert receiver is not None
        reader = opened[0][0]
        gate = receiver._gate

        def update(calls: int, ir: InfraredTransceiver = ir) -> None:
            for _ in range(calls):
                ir.update(0.03)

        def busy(calls: int, ir: InfraredTransceiver = ir) -> None:
            for _ in range(calls):
                ir.busy("line")

        def receive(calls: int, receiver: _InfraredReceiver = receiver) -> None:
            for _ in range(calls):
                receiver.receive()

        def read_pulse(calls: int, reader: PulseReader = reader) -> None:
            for _ in range(calls):
                reader.read_pulse()

        def should_discard(calls: int, gate: _IrTransmitGate = gate) -> None:
            for _ in range(calls):
                gate.should_discard()

        def drain(calls: int, receiver: _InfraredReceiver = receiver) -> None:
            for _ in range(calls):
                receiver._drain_discard_all()

        def telemetry(calls: int, ir: InfraredTransceiver = ir) -> None:
            for _ in range(calls):
                ir.telemetry_line()

        for name, run in (
            ("update", update),
            ("busy_line", busy),
            ("receive", receive),
            ("read_pulse", read_pulse),
            ("should_discard", should_discard),
            ("drain_empty", drain),
            ("telemetry_line", telemetry),
        ):
            _report("part." + kind + "." + name, "us=" + str(round(_best(run, 200), 1)))

        ir.send(_PAYLOAD, "line")
        while ir.busy("line"):
            pass
        time.sleep(0.1)
        start = time.monotonic_ns()
        ir.update(0.03)
        _report(
            "part." + kind + ".update_discarding_a_frame",
            "us=" + str(round((time.monotonic_ns() - start) / 1000, 1)),
        )
        for _, close in opened:
            close()
        while machines:
            machines.pop().deinit()


class _ListReader(PulseReader):
    """Replays one frame's pulses, then reports none."""

    def __init__(self, pulses: list[int]) -> None:
        self._pulses = pulses
        self._i = 0

    def rewind(self) -> None:
        self._i = 0

    def read_pulse(self) -> int | None:
        i = self._i
        if i == len(self._pulses):
            return None
        self._i = i + 1
        return self._pulses[i]


def _bench_decode() -> None:
    pulses = list(AuraInfraredEncoder().encode(_PAYLOAD))
    readers = [_ListReader(pulses) for _ in range(3)]
    receiver = _InfraredReceiver(readers, AuraInfraredDecoder, _IrTransmitGate())

    def receive(calls: int) -> None:
        for _ in range(calls):
            for reader in readers:
                reader.rewind()
            receiver.receive()

    _report(
        "part.receive_frame_on_3_readers", len(pulses), "us=" + str(round(_best(receive, 20), 1))
    )


_WAVE_SOURCE = """
.program wave
    pull block
    out x, 16
    set pins, 0
low:
    jmp x-- low
    pull block
    out x, 16
    set pins, 1
high:
    jmp x-- high
"""


def _bench_wave(pin: object) -> None:
    """Play an encoded frame as a demodulated waveform on *pin* and read it with a PIO reader."""
    from array import array

    import adafruit_pioasm
    import rp2pio

    from hardware.circuitpython import pio_pulse_reader

    wave = rp2pio.StateMachine(
        adafruit_pioasm.Program(_WAVE_SOURCE).assembled,
        1_000_000,
        first_set_pin=pin,
        initial_set_pin_state=1,
        initial_set_pin_direction=1,
        exclusive_pin_use=False,
    )
    program = adafruit_pioasm.Program(pio_pulse_reader._PIO_SOURCE)
    sm = rp2pio.StateMachine(
        program.assembled,
        pio_pulse_reader._SM_HZ,
        first_in_pin=pin,
        jmp_pin=pin,
        in_shift_right=False,
        exclusive_pin_use=False,
        **program.pio_kwargs,
    )
    reader = PioPulseReader(sm)
    frame = list(AuraInfraredEncoder().encode(_PAYLOAD))
    sent = frame + [20000]
    wave.write(array("H", sent))
    time.sleep(0.3)
    got = _drain(reader)
    errors = [got[i] - frame[i] for i in range(min(len(got), len(frame)))]
    _report("wave.pio", "sent=" + str(len(frame)), "got=" + str(len(got)), got[:6])
    _report(
        "wave.pio.error_us",
        "min=" + str(min(errors) if errors else None),
        "max=" + str(max(errors) if errors else None),
        "decoded=" + str(_decode(got)),
    )
    sm.deinit()
    wave.deinit()


def _main() -> None:
    print("MB start")
    rx, emitter_pins = _pins()
    line_sm = make_state_machine(emitter_pins["line"])
    _bench_steal(rx, PioPulseWriter(line_sm))
    line_sm.deinit()
    _bench_wave(emitter_pins["cone"])
    _bench_parts(rx, emitter_pins)
    _bench_decode()
    print("MB end")


internal_memory = microcontroller.internal_memory
if internal_memory is not None:
    # Entered for the rest of the run: the board reloads when it ends, so nothing exits.
    internal_memory.__enter__()
_main()
