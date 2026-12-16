"""Opening a host serial port, shared by the Console channel and the Data channel."""

import time
from typing import Final

TYPE_CHECKING = False
if TYPE_CHECKING:
    from serial import Serial

_OPEN_RETRY_SECONDS: Final = 10.0
_OPEN_RETRY_INTERVAL: Final = 0.5


def open_serial_with_retry(
    port: str,
    baud: int,
    *,
    window: float = _OPEN_RETRY_SECONDS,
    interval: float = _OPEN_RETRY_INTERVAL,
) -> "Serial":
    """Open a serial port, retrying for *window* seconds on failure.

    Returns the open ``serial.Serial`` object or raises ``OSError`` if the
    port cannot be opened within the retry window.
    """
    import serial

    deadline = time.monotonic() + window
    last_exc: Exception | None = None
    while time.monotonic() < deadline:
        try:
            return serial.Serial(port, baud, timeout=0.1)
        except serial.SerialException as exc:
            last_exc = exc
            time.sleep(interval)
    raise OSError(f"Could not open {port} after {window}s: {last_exc}") from last_exc


class SerialHandle:
    """Mutable holder for the live ``serial.Serial`` connection to *port*.

    On some board/driver combinations (observed on an RP2350 CircuitPython
    build over macOS's CDC-ACM driver), a read around the reboot boundary
    raises ``SerialException`` ("device disconnected or multiple access on
    port?") even though the device never actually leaves the USB bus --
    reopening the same port immediately afterwards succeeds and the stream
    resumes normally. ``iter_serial_lines`` swaps ``.ser`` out in place when
    this happens, so both the pre-banner and post-banner reads of one
    ``deploy_and_capture`` call observe the reconnected handle.
    """

    __slots__ = ("baud", "port", "ser")

    def __init__(self, ser: "Serial", port: str, baud: int) -> None:
        self.ser = ser
        self.port = port
        self.baud = baud

    def close(self) -> None:
        self.ser.close()
