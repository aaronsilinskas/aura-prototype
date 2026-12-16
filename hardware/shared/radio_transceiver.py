"""RadioTransceiver — single owner of a device's radio subsystem.

Exposed as ``DeviceHardware.radio``. This class hands back the raw decoded
payload and sender byte rather than building a ``NetworkEvents.RadioReceived``
itself — it imports no ``engine.network`` vocabulary. The raw packet crosses
into game vocabulary only later, in the Scene boot's tick
(``app/scene_composition.py``), which builds the event next to the IR one.
"""

from hardware.shared.polled_part import PolledPart
from hardware.shared.radio_transport import RadioTransport

__all__ = ["RadioTransceiver"]


class RadioTransceiver(PolledPart):
    """Owns the per-tick radio receive poll and the fire-and-forget send.

    Args:
        transport: Polled every tick in :meth:`update` and written to by
            :meth:`send`.
    """

    __slots__ = ("_transport", "last_sender", "received")

    def __init__(self, transport: RadioTransport) -> None:
        self._transport = transport
        self.received: bytes | None = None
        self.last_sender: int | None = None

    def send(self, data: bytes) -> None:
        """Fire-and-forget *data* over the transport's single channel."""
        self._transport.send(data)

    def update(self, elapsed: float) -> None:
        """Poll the transport once and refresh :attr:`received`/:attr:`last_sender`.

        Receive only. This does not pump or gate anything: the chip is
        half-duplex, and a fire-and-forget :meth:`send` leaves nothing to
        pump and produces no self-echo to gate against.

        Sets :attr:`received` and :attr:`last_sender` together to this
        tick's decoded payload and RadioHead "From" byte, or both to
        ``None`` when nothing decoded — never left stale from a previous tick.
        """
        packet = self._transport.receive()

        if packet is None:
            self.received = None
            self.last_sender = None
            return

        self.last_sender, self.received = packet
