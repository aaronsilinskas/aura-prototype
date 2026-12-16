"""Motion detection utilities for the Red Light Green Light mini-game.

Motion is isolated from gravity *vectorially*: a slowly-tracked gravity estimate
is subtracted from each acceleration sample, so :func:`linear_magnitude` is
equally sensitive to motion in any direction (subtracting the gravity *scalar*
would suppress motion perpendicular to gravity).  :func:`low_pass` is the shared
one-pole filter used both to track gravity and to smooth the motion signal for
spike rejection.  All values are in m/s².
"""

from __future__ import annotations

import math

from engine.state import StateSlot

TYPE_CHECKING = False

if TYPE_CHECKING:
    from typing import Final

    from engine.input import AccelerationData

_MOTION_KEY: Final = "rlgl_motion"

RED_MAX_MOTION_THRESHOLD: Final = 0.35
"""Player must not exceed this magnitude (m/s²) during a Red Light phase."""

GREEN_MIN_MOTION_THRESHOLD: Final = 2.0
"""Player must exceed this magnitude (m/s²) to count as moving on Green Light."""


def moves_on_green(ema: float) -> bool:
    """Return whether the motion EMA counts as moving on Green Light.

    Motion exactly at :data:`GREEN_MIN_MOTION_THRESHOLD` counts as still.
    """
    return ema > GREEN_MIN_MOTION_THRESHOLD


def low_pass(previous: float, sample: float, factor: float) -> float:
    """Ease ``previous`` toward ``sample`` by ``factor`` (a one-pole low-pass / EMA).

    ``factor`` of 1.0 snaps to ``sample`` (no smoothing); smaller values track
    more slowly.
    Allocation-free for hot paths.
    """
    return factor * sample + (1.0 - factor) * previous


def linear_magnitude(accel: AccelerationData, gx: float, gy: float, gz: float) -> float:
    """Magnitude (m/s²) of ``accel`` with the gravity vector ``(gx, gy, gz)`` removed.

    Orientation-independent: because gravity is subtracted as a vector before
    taking the magnitude, the same physical motion reads the same whether it is
    aligned with or perpendicular to gravity.  Always non-negative (it is a
    vector magnitude), so no clamping is needed.  Allocation-free for hot paths.
    """
    dx = accel.x - gx
    dy = accel.y - gy
    dz = accel.z - gz
    return math.sqrt(dx * dx + dy * dy + dz * dz)


class RlglMotion:
    """Mutable gravity/motion-EMA tracking state for the RLGL scene.

    The gravity estimate is tracked per-axis with a slow low-pass filter and
    subtracted as a vector from each sample so motion reads the same in any
    orientation. It is held in three float fields rather than a tuple so
    :meth:`update` advances it without allocating. "Unseeded" gravity is a
    distinct third state (neither zeroed nor an arbitrary orientation):
    each phase's reset clears the seeded flag so the next :meth:`update` call
    seeds gravity directly from that sample instead of carrying over a stale
    orientation.
    """

    __slots__ = (
        "_gravity_x",
        "_gravity_y",
        "_gravity_z",
        "_seeded",
        "ema",
        "last_motion_time",
    )

    def __init__(self) -> None:
        self._gravity_x = 0.0
        self._gravity_y = 0.0
        self._gravity_z = 0.0
        self._seeded = False
        self.ema = 0.0
        self.last_motion_time = 0.0

    def reset_for_red(self) -> None:
        """Start Red Light: re-seed gravity on the next :meth:`update` and clear the EMA."""
        self._seeded = False
        self.ema = 0.0

    def reset_for_green(self, now: float) -> None:
        """Start Green Light: as :meth:`reset_for_red`, and count ``now`` as the last motion."""
        self.reset_for_red()
        self.last_motion_time = now

    def update(
        self, accel: AccelerationData, gravity_beta: float, motion_smoothing: float
    ) -> float:
        """Advance the gravity estimate and motion EMA from ``accel``; return the EMA.

        On the first call after construction or a reset, gravity
        is seeded directly from ``accel`` (never starts at zero). Subsequent
        calls ease each gravity axis toward ``accel`` by ``gravity_beta``.
        Allocation-free: no tuples, lists, dicts, or objects are created.
        """
        if self._seeded:
            self._gravity_x = low_pass(self._gravity_x, accel.x, gravity_beta)
            self._gravity_y = low_pass(self._gravity_y, accel.y, gravity_beta)
            self._gravity_z = low_pass(self._gravity_z, accel.z, gravity_beta)
        else:
            self._gravity_x = accel.x
            self._gravity_y = accel.y
            self._gravity_z = accel.z
            self._seeded = True

        linear = linear_magnitude(accel, self._gravity_x, self._gravity_y, self._gravity_z)
        self.ema = low_pass(self.ema, linear, motion_smoothing)
        return self.ema


rlgl_motion = StateSlot(_MOTION_KEY, lambda s: RlglMotion(), RlglMotion)
