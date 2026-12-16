from __future__ import annotations

from engine.state import EffectReceipt, StateSlot

TYPE_CHECKING = False

if TYPE_CHECKING:
    from typing import Final

_PHASE_STATE_KEY: Final = "rlgl_phase_state"


class RlglPhaseState:
    """Game Level and level bar state that survives phase transitions.

    ``level_bar`` is the ``basic.progress`` level bar on ``Scope.AMBIENT``,
    started by Ready and moved by Level Up through its live ``progress``.
    """

    __slots__ = (
        "level",
        "level_bar",
    )

    def __init__(self) -> None:
        self.level: int = 1
        self.level_bar: EffectReceipt | None = None


rlgl_phase_state = StateSlot(_PHASE_STATE_KEY, lambda s: RlglPhaseState(), RlglPhaseState)
