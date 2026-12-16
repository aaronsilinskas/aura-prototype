"""IR transport layer.

Provides the public ``PulseReader`` / ``PulseWriter`` ports the platform
adapters implement, and the module-private transmitter, receiver and IR
transmit gate that only ``InfraredTransceiver`` builds and drives.

``PulseReader`` and ``PulseWriter`` are plain base classes (ADR-0012).
"""

TYPE_CHECKING = False
if TYPE_CHECKING:
    from array import array


class PulseWriter:
    """Port through which the IR subsystem sends one emitter's pulses."""

    def write_pulses(self, durations: "array[int]") -> None:
        """Transmit a sequence of pulse durations in microseconds.

        Args:
            durations: An ``array('H', …)`` of pulse durations (µs), as an
                encoder returns them, alternating mark/space, starting and
                ending with a mark, so odd-length. A writer may reject an
                even-length frame with ``ValueError``.
        """
        raise NotImplementedError

    def is_busy(self) -> bool:
        """Return ``True`` while a previously started send is still outstanding.

        A truthful query, not a hard-coded constant — a blocking writer
        reports ``True`` only for the (externally unobservable, on a
        single-core runtime) duration of its blocking send; a non-blocking
        (e.g. DMA-backed) writer reports ``True`` until the hardware signals
        completion.
        """
        raise NotImplementedError


class PulseReader:
    """Port through which receivers consume IR pulses one at a time.

    Attributes:
        buffer_full_on_poll: Monotonic-since-boot count of reads that
            observed a full underlying buffer — a proxy for overrun pulse
            loss. Defaults to 0 so readers that cannot detect overrun (e.g.
            test fakes) still satisfy the telemetry contract.
    """

    # The IR receive-path telemetry counter this class owns, which
    # ``_InfraredReceiver.telemetry()`` sums across every reader.
    OWNED_TELEMETRY_FIELDS = ("buffer_full_on_poll",)

    buffer_full_on_poll: int = 0

    def read_pulse(self) -> "int | None":
        """Return the next available pulse duration in microseconds, or ``None``.

        The caller must be able to call this repeatedly without blocking —
        it returns ``None`` immediately when no pulse is available.

        Returns:
            Pulse duration in µs, or ``None`` if no pulse is ready.
        """
        raise NotImplementedError
