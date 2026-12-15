"""Three progress bars, one per axis of a 3-axis sensor reading."""

from __future__ import annotations

from engine.state import EffectReceipt, Scope, StateSlot

TYPE_CHECKING = False

if TYPE_CHECKING:
    from typing import Final

    from engine.input import AccelerationData, MagneticData
    from engine.state import EffectControls

_STATE_KEY: Final = "hw_axis_bars"

# Each axis: its reading field, the strip that shows it, and its bar color
# for a positive and a negative reading.
_AXES: Final = (
    ("x", Scope.PERSONAL, 0xFF0000, 0x00FFFF),
    ("y", Scope.DIRECTIONAL, 0x00FF00, 0xFF00FF),
    ("z", Scope.Global.ALL, 0x0000FF, 0xFFFF00),
)


class AxisBars:
    """The running bars' receipts, one per axis in ``x``, ``y``, ``z`` order."""

    __slots__ = ("receipts",)

    def __init__(self) -> None:
        self.receipts: tuple[EffectReceipt, ...] = ()

    def start(self, effect_controls: EffectControls) -> None:
        self.receipts = tuple(
            effect_controls.set_effect(scope, "basic.progress", {"color": pos, "progress": 0.0})
            for _field, scope, pos, _neg in _AXES
        )

    def show(self, reading: AccelerationData | MagneticData, full_scale: float) -> None:
        """Fill each axis's bar by its share of ``full_scale``, colored by the reading's sign."""
        receipts = self.receipts
        for i in range(len(receipts)):
            field, _scope, pos_color, neg_color = _AXES[i]
            value = getattr(reading, field)
            bar = receipts[i]
            bar.set_option("color", pos_color if value >= 0 else neg_color)
            bar.set_option("progress", min(1.0, abs(value) / full_scale))


axis_bars = StateSlot(_STATE_KEY, lambda s: AxisBars(), AxisBars)
