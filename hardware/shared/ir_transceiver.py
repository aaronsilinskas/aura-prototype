"""InfraredTransceiver — single owner of the IR hardware subsystem.

Pumps its own transmitters directly rather than through an ``engine``-side
seam. Exposed as ``DeviceHardware.ir``.
"""

from engine.network import IR_EMITTERS
from hardware.shared.ir_codecs.aura import AuraInfraredDecoder, AuraInfraredEncoder
from hardware.shared.ir_codecs.base import InfraredDecoder, InfraredEncoder
from hardware.shared.ir_telemetry import IrTelemetryGate, IrTelemetrySnapshot
from hardware.shared.ir_transport import PulseReader, PulseWriter
from hardware.shared.polled_part import PolledPart

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import TypeVar

    # A pin is whatever the platform's writer factory takes (a board pin, a
    # pin reference), so it is passed through untouched.
    Pin = TypeVar("Pin")

__all__ = ["InfraredTransceiver"]


class _IrTransmitGate:
    """Coordinates transmit and receive so a device never decodes its own
    **self-echo** — the IR pulses its own receiver captures while its own
    emitter is lit.

    The single seam between an otherwise-decoupled transmitter and receiver:
    transmitters *drive* the gate (:meth:`begin_transmit` / :meth:`end_transmit`
    bracketing emission), the receiver *reads* it through the single
    :meth:`should_discard` query (:attr:`transmitting` stays exposed as a cheap,
    side-effect-free "is the emitter lit?" window for tests and telemetry).
    Neither side references the other.

    Tracks an active-emission depth (not a bare boolean) so suppression stays
    armed across concurrent or back-to-back emissions, falling to "not
    transmitting" only when the last active emission ends.
    """

    __slots__ = ("_depth", "_flush_pending")

    def __init__(self) -> None:
        self._depth: int = 0
        self._flush_pending: bool = False

    def begin_transmit(self) -> None:
        """Mark one emission as starting."""
        self._depth += 1

    def end_transmit(self) -> None:
        """Mark one emission as ending.

        Arms the one-shot flush latch so the receiver performs exactly one more
        drain-and-discard on its next poll.
        """
        self._depth -= 1
        self._flush_pending = True

    @property
    def transmitting(self) -> bool:
        """``True`` while at least one emission is active."""
        return self._depth > 0

    def should_discard(self) -> bool:
        """Return whether the receiver should drain-and-discard this tick.

        The receiver's single self-echo query. Short-circuits ``True`` while
        transmitting *without* touching the flush latch, so the falling-edge
        one-shot is preserved for the tick after emission ends. Once idle,
        consumes the one-shot latch: ``True`` exactly once on the falling edge,
        then ``False``.
        """
        if self._depth > 0:
            return True
        if self._flush_pending:
            self._flush_pending = False
            return True
        return False


class _InfraredTransmitter:
    """Transmits IR payloads through a :class:`PulseWriter`, hiding whether the
    underlying write is blocking or non-blocking from callers — one class
    drives both kinds of writer.

    Send/poll model:
      - :meth:`send` starts the write immediately if the writer is idle; if
        busy, *data* is appended to an unbounded FIFO queue of buffered
        payloads instead of overwriting anything already queued.
      - :meth:`poll` must be called every tick. It does nothing while the
        writer is busy; once idle, it releases a deferred gate (see *Gate
        timing* below) and starts the oldest queued payload, if any.
      - Encoding happens exactly once per transmitted payload, at
        start-of-write — never per-tick.

    Gate timing:
      - Starting a write first releases any gate a finished write left
        armed, then calls :meth:`_IrTransmitGate.begin_transmit`, encodes,
        calls :meth:`PulseWriter.write_pulses`, arms the deferred-release
        flag, then calls :meth:`_release_gate_when_idle`. If the writer is
        already idle (a blocking writer finished synchronously)
        :meth:`_IrTransmitGate.end_transmit` fires immediately. If the writer
        is still busy (e.g. DMA in flight) the flag stays armed until the next
        :meth:`poll` or write start that observes idle releases it, via the
        same :meth:`_release_gate_when_idle`. Each ``begin_transmit`` thus
        pairs with exactly one ``end_transmit``, even when a :meth:`send`
        follows a finished write with no :meth:`poll` between.

    Error semantics:
      - An encode error raised while kicking off a write from :meth:`send`
        propagates immediately (the gate is still released via
        ``try``/``finally``).
      - An encode error on a payload that was queued surfaces later, from
        the :meth:`poll` call that attempts to start it — accepted for a
        fire-and-forget API. The failing payload is removed from the queue
        before the error propagates, so later polls keep draining the
        payloads queued after it.

    Args:
        pulse_writer: Hardware port that physically transmits pulses.
        encoder: :class:`~hardware.shared.ir_codecs.base.InfraredEncoder` subclass
            that converts bytes to a pulse-duration array.
        gate: :class:`_IrTransmitGate` driven across the write so the receiver
            can suppress self-echo.
    """

    def __init__(
        self,
        pulse_writer: PulseWriter,
        encoder: InfraredEncoder,
        gate: _IrTransmitGate,
    ) -> None:
        self._writer = pulse_writer
        self._encoder = encoder
        self._gate = gate
        self._pending_queue: list[bytes] = []
        self._gate_armed: bool = False

    def set_encoder(self, encoder: InfraredEncoder) -> None:
        """Replace the encoder used to encode not-yet-started payloads.

        The encoder is stateless and referenced only when a queued payload
        starts encoding (see :meth:`_start_write`), and the pending queue
        holds raw, not-yet-encoded payloads, so swapping the reference here
        is sufficient — nothing derived from the old encoder needs resetting.

        Args:
            encoder: The replacement encoder.
        """
        self._encoder = encoder

    def send(self, data: bytes) -> None:
        """Start transmitting *data* if idle, else append it to the FIFO queue.

        While a write is outstanding, *data* is appended to an unbounded FIFO
        queue of buffered payloads — nothing already queued is overwritten. No
        encoding happens for a queued payload until it is started.
        """
        if self._writer.is_busy():
            self._pending_queue.append(data)
            return
        self._start_write(data)

    def poll(self) -> bool:
        """Per-tick pump: release a deferred gate and start the oldest queued send.

        Must be called every tick.

        Returns:
            The writer's busy state evaluated at the end of the call — after
            any gate release and after starting a queued send, if one
            existed.

        Raises:
            Exception: Whatever the encoder raises, if a queued payload's
                encoding fails — surfaced here rather than at the original
                ``send()`` call. The failing payload is already popped from
                the queue, so later polls keep draining what follows it.
        """
        writer = self._writer
        if writer.is_busy():
            return True

        if self._gate_armed:  # checked here too: an idle tick skips the call
            self._release_gate_when_idle()

        pending_queue = self._pending_queue
        if not pending_queue:
            return False
        self._start_write(pending_queue.pop(0))
        return writer.is_busy()

    def _start_write(self, data: bytes) -> None:
        """Encode *data* and kick off the write, bracketing it with the gate."""
        self._release_gate_when_idle()
        gate = self._gate
        gate.begin_transmit()
        try:
            pulses = self._encoder.encode(data)
            self._writer.write_pulses(pulses)
        except Exception:
            gate.end_transmit()
            raise

        self._gate_armed = True
        self._release_gate_when_idle()

    def _release_gate_when_idle(self) -> None:
        """Fire the deferred ``end_transmit`` once the writer reports idle.

        No-op unless :attr:`_gate_armed` is set. A blocking writer is already
        idle by the time :meth:`_start_write` calls this, so the release
        happens inline; a non-blocking (e.g. DMA-backed) writer stays busy
        until a later :meth:`poll`, or the next :meth:`_start_write`, observes
        idle and releases it there. Either way this is the sole place
        ``_gate_armed`` is cleared and ``end_transmit`` fires, so both writer
        kinds get identical self-echo suppression.
        """
        if not self._gate_armed or self._writer.is_busy():
            return
        self._gate_armed = False
        self._gate.end_transmit()


class _InfraredReceiver:
    """Polls one or more :class:`PulseReader` instances and returns the best packet.

    Each reader is paired with its own decoder, built fresh from
    *decoder_factory*. When more than one decoder completes a packet in the
    same tick, the reader with the **lowest error margin** wins (the first
    such reader on a tie), for reliability, not direction (ADR-0016). A
    device with one ``rx`` pin runs the same loop as one with several.

    ``receive()`` is polled every tick and must not allocate: CircuitPython's
    garbage collector would otherwise run mid-game.

    Telemetry: :meth:`telemetry` walks ``OWNED_TELEMETRY_FIELDS`` declared on
    :class:`~hardware.shared.ir_codecs.base.InfraredDecoder`,
    :class:`PulseReader`, and this class — decoder-owned fields are summed
    across every decoder, reader-owned fields across every reader, and
    receiver-owned fields read directly off ``self``, so there is
    no hand-maintained field list to drift from ``IrTelemetrySnapshot``.

    Telemetry note — **dedup, not loss**: with several readers the summed
    ``packets_completed`` may exceed ``packets_surfaced`` even though nothing
    was dropped. Several decoders can each complete the same in-flight shot
    in one tick; only the winner surfaces from :meth:`receive`.

    Args:
        pulse_readers: The :class:`PulseReader` instances to poll; never empty.
        decoder_factory: Called with no arguments once per reader to build that
            reader's :class:`~hardware.shared.ir_codecs.base.InfraredDecoder`.
        gate: :class:`_IrTransmitGate` read for self-echo suppression.

    Attributes:
        pulses_seen: Count of pulses drained from every reader and decoded.
        packets_surfaced: Count of packets returned by :meth:`receive`.
        pulses_dropped_transmitting: Count of pulses drained and discarded
            under **drain-but-discard** while the :class:`_IrTransmitGate` was
            transmitting or flushing. Kept out of ``pulses_seen``.
    """

    # The IR receive-path telemetry counters this class owns; decoders and
    # readers declare their own.
    OWNED_TELEMETRY_FIELDS = ("pulses_seen", "packets_surfaced", "pulses_dropped_transmitting")

    def __init__(
        self,
        pulse_readers: "list[PulseReader]",
        decoder_factory: "Callable[[], InfraredDecoder]",
        gate: _IrTransmitGate,
    ) -> None:
        readers = list(pulse_readers)
        self._readers = readers
        self._decoders = [decoder_factory() for _ in readers]
        self._gate = gate
        self._count = len(readers)
        self._telemetry_gate = IrTelemetryGate()

        self.pulses_seen: int = 0
        self.packets_surfaced: int = 0
        self.pulses_dropped_transmitting: int = 0

        # Read live, not copied: a decoder's margin changes only when it
        # completes a packet, and every completed packet enters that tick's
        # pick. Held as the object, not its index, because apply_codec
        # replaces the decoder list and the last packet's signal outlives that.
        self._last_winning_decoder: InfraredDecoder | None = None
        self._last_best_receiver: PulseReader | None = None

    def receive(self) -> "bytearray | None":
        """Poll every reader and return the best packet this tick, or ``None``.

        Must be called every tick. Each reader surfaces at most one packet
        per tick. Pulses captured while the gate reports transmitting are
        drained and discarded across every reader rather than decoded
        (self-echo suppression).

        Returns:
            ``bytearray`` payload from the lowest-error-margin reader, or ``None``.
        """
        if self._gate.should_discard():
            self._drain_discard_all()
            return None

        readers = self._readers
        decoders = self._decoders
        best_i = -1
        best_margin: int | None = None
        best_packet = None
        for i in range(self._count):
            reader = readers[i]
            decoder = decoders[i]
            while True:
                pulse = reader.read_pulse()
                if pulse is None:
                    break
                self.pulses_seen += 1
                packet = decoder.decode(pulse)
                if packet is not None:
                    margin = decoder.last_error_margin
                    # Strict < keeps the first reader on a tie. A decoded packet
                    # always sets a margin; a missing one would rank worst.
                    if best_packet is None or (
                        margin is not None and (best_margin is None or margin < best_margin)
                    ):
                        best_i = i
                        best_margin = margin
                        best_packet = packet
                    break  # one packet per reader per tick

        if best_packet is None:
            return None

        self._last_winning_decoder = decoders[best_i]
        self._last_best_receiver = readers[best_i]
        self.packets_surfaced += 1

        return best_packet

    def set_decoder(self, decoder_factory: "Callable[[], InfraredDecoder]") -> None:
        """Rebuild the per-reader decoder list from *decoder_factory*.

        Builds one **fresh** decoder per reader, so stateful decoders are
        never shared across readers.

        Args:
            decoder_factory: Called with no arguments once per reader, as at
                construction.
        """
        self._decoders = [decoder_factory() for _ in self._readers]

    def _drain_discard_all(self) -> None:
        """Drain every available pulse from every reader, discarding each.

        Increments ``pulses_dropped_transmitting`` per pulse (not
        ``pulses_seen``) and resets every decoder so no in-progress decode
        survives. Allocates nothing.
        """
        readers = self._readers
        decoders = self._decoders
        dropped = 0
        for i in range(self._count):
            reader = readers[i]
            while reader.read_pulse() is not None:
                dropped += 1
            decoders[i].reset()
        self.pulses_dropped_transmitting += dropped

    def telemetry(self) -> IrTelemetrySnapshot:
        """Build a snapshot by walking each counter's declared owner.

        Built from keyword arguments, so the mapping cannot drift from
        ``IrTelemetrySnapshot.FIELDS`` regardless of field order.

        Returns:
            The current tick's :class:`IrTelemetrySnapshot`.
        """
        fields: dict[str, int] = {}

        for name in _InfraredReceiver.OWNED_TELEMETRY_FIELDS:
            fields[name] = getattr(self, name)

        for name in InfraredDecoder.OWNED_TELEMETRY_FIELDS:
            fields[name] = sum(getattr(decoder, name) for decoder in self._decoders)

        for name in PulseReader.OWNED_TELEMETRY_FIELDS:
            fields[name] = sum(getattr(reader, name) for reader in self._readers)

        return IrTelemetrySnapshot(**fields)

    def telemetry_line(self) -> "str | None":
        """Return a change-gated one-line telemetry summary, or ``None``.

        Polls :meth:`telemetry` through this receiver's own
        :class:`IrTelemetryGate`, so callers (``run_scene``) only ever see a
        line when a counter changed since the last call.

        Returns:
            A formatted summary line, or ``None`` when no counter changed
            since the last call.
        """
        return self._telemetry_gate.poll(self.telemetry())

    @property
    def last_signal_strength(self) -> "float | None":
        """Normalised signal quality (0.0–1.0) of the last winning packet, or
        ``None`` before any packet has been received.
        """
        decoder = self._last_winning_decoder
        return decoder.last_signal_strength if decoder is not None else None

    @property
    def last_error_margin(self) -> "int | None":
        """Worst-case timing deviation (µs) of the last winning packet, or
        ``None`` before any packet has been received.
        """
        decoder = self._last_winning_decoder
        return decoder.last_error_margin if decoder is not None else None

    @property
    def last_best_receiver(self) -> "PulseReader | None":
        """The :class:`PulseReader` that produced the last winning packet.

        ``None`` before any packet has been received, and always ``None``
        with a single reader — there is no pick to report.
        """
        if self._count == 1:
            return None
        return self._last_best_receiver


class InfraredTransceiver(PolledPart):
    """Owns and drives the whole IR subsystem for one device.

    Builds its own transmitters, receiver and shared IR transmit gate from
    what the platform provides. One gate is shared by the receiver and every
    transmitter, so a device never decodes its own self-echo. Everything
    speaks the Aura wire-frame until :meth:`apply_codec`.

    Reach a transmitter only through :meth:`send` and :meth:`busy`;
    :attr:`emitters` and :attr:`receives` say what is wired.

    Args:
        readers: One pulse reader per IR receiver; empty wires no receiver.
        emitter_pins: Emitter key (a member of ``IR_EMITTERS``) to whatever
            *writer_factory* needs to build that emitter's writer. An emitter
            absent from it is not wired, and :meth:`send` raises for it.
        writer_factory: Called with an emitter key and its pin, in
            ``IR_EMITTERS`` order; builds that emitter's writer and returns it
            paired with the writer kind.
    """

    __slots__ = ("_codec", "_receiver", "_transmitters", "_writer_kind", "received")

    def __init__(
        self,
        readers: "list[PulseReader]",
        emitter_pins: "dict[str, Pin]",
        writer_factory: "Callable[[str, Pin], tuple[PulseWriter, str]]",
    ) -> None:
        gate = _IrTransmitGate()
        self._receiver = _InfraredReceiver(readers, AuraInfraredDecoder, gate) if readers else None
        encoder = AuraInfraredEncoder()
        transmitters: dict[str, _InfraredTransmitter] = {}
        writer_kind: str | None = None
        for emitter in IR_EMITTERS:
            if emitter not in emitter_pins:
                continue
            writer, writer_kind = writer_factory(emitter, emitter_pins[emitter])
            transmitters[emitter] = _InfraredTransmitter(writer, encoder, gate)
        self._transmitters = transmitters
        self._writer_kind = writer_kind
        self._codec: tuple[type[InfraredEncoder], Callable[[], InfraredDecoder]] = (
            AuraInfraredEncoder,
            AuraInfraredDecoder,
        )
        self.received: bytearray | None = None

    @property
    def writer_kind(self) -> str | None:
        """The writer kind the writer factory last reported, for boot narration.

        ``None`` when no emitter is wired. Every emitter is on one board, so
        one kind describes them all.
        """
        return self._writer_kind

    @property
    def emitters(self) -> tuple[str, ...]:
        """The emitter constants a transmitter is wired to, in wiring order."""
        return tuple(self._transmitters)

    @property
    def receives(self) -> bool:
        return self._receiver is not None

    def send(self, data: bytes, emitter: str) -> None:
        """Route *data* to the transmitter wired to *emitter*.

        Fire-and-forget: whether the write completes synchronously or is
        still in flight stays a transmitter-level detail.

        Args:
            data: Opaque payload bytes to transmit.
            emitter: One of the emitter constants (``LINE``, ``CONE``,
                ``AREA_OF_EFFECT``).

        Raises:
            ValueError: If *emitter* is not in the transmitter map.
        """
        tx = self._transmitters.get(emitter)
        if tx is None:
            raise ValueError(f"No transmitter wired for emitter: {emitter}")
        tx.send(data)

    def busy(self, emitter: str) -> bool:
        """Pump *emitter*'s transmitter and report whether it is still busy.

        Pumping is scoped to *emitter* alone; :meth:`update` remains the only
        way to pump every wired transmitter each tick.

        Args:
            emitter: One of the emitter constants (``LINE``, ``CONE``,
                ``AREA_OF_EFFECT``).

        Raises:
            ValueError: If *emitter* is not in the transmitter map.
        """
        tx = self._transmitters.get(emitter)
        if tx is None:
            raise ValueError(f"No transmitter wired for emitter: {emitter}")
        return tx.poll()

    def update(self, elapsed: float) -> None:
        """Pump every transmitter, then receive — in that order, every tick.

        Pumping runs unconditionally, even with no receiver wired: a
        deferred ``end_transmit`` from a non-blocking write can complete this
        same tick, and a later gate check must see it released promptly. Sets
        :attr:`received` to this tick's decoded packet, or ``None`` when
        nothing decoded or no receiver is wired — never left stale from a
        previous tick.
        """
        for tx in self._transmitters.values():
            tx.poll()

        receiver = self._receiver
        self.received = receiver.receive() if receiver is not None else None

    def apply_codec(
        self,
        encoder_class: type[InfraredEncoder],
        decoder_factory: "Callable[[], InfraredDecoder]",
    ) -> None:
        """Install the codec *encoder_class* and *decoder_factory* make up.

        Builds one encoder that every transmitter shares, and hands
        *decoder_factory* to the receiver, which builds a fresh decoder per
        reader. Both are called with no arguments.

        Applied uniformly, with no "differs from default?" branch — intended
        for a single call before the first tick, not guarded against mid-run
        use.

        Args:
            encoder_class: The encoder class, as
                :func:`~hardware.shared.ir_codecs.codec_for` returns it.
            decoder_factory: Builds the matching decoder; usually the decoder
                class itself.
        """
        self._codec = (encoder_class, decoder_factory)

        encoder = encoder_class()
        for tx in self._transmitters.values():
            tx.set_encoder(encoder)

        receiver = self._receiver
        if receiver is not None:
            receiver.set_decoder(decoder_factory)

    @property
    def codec(self) -> "tuple[type[InfraredEncoder], Callable[[], InfraredDecoder]]":
        """The installed ``(encoder_class, decoder_factory)`` pair, as :meth:`apply_codec` took it.

        The Aura wire-frame pair until :meth:`apply_codec` is called.
        """
        return self._codec

    @property
    def last_signal_strength(self) -> float | None:
        receiver = self._receiver
        return receiver.last_signal_strength if receiver is not None else None

    @property
    def last_error_margin(self) -> int | None:
        receiver = self._receiver
        return receiver.last_error_margin if receiver is not None else None

    @property
    def last_best_receiver(self) -> PulseReader | None:
        receiver = self._receiver
        return receiver.last_best_receiver if receiver is not None else None

    def telemetry_line(self) -> str | None:
        receiver = self._receiver
        return receiver.telemetry_line() if receiver is not None else None
