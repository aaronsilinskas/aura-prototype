from __future__ import annotations

from engine.state import EffectReceipt, StateSlot

TYPE_CHECKING = False

if TYPE_CHECKING:
    from typing import Final

_STATE_KEY: Final = "tag_state"


class ReloadHold:
    """A hold-to-reload in progress: when it began and its ``scene.reload`` effect.

    *started_at* is the ``state.total`` timestamp the hold began; *receipt*
    is the ``scene.reload`` effect on ``Scope.Global.BUFF``.
    """

    __slots__ = ("receipt", "started_at")

    def __init__(self, started_at: float, receipt: EffectReceipt) -> None:
        self.started_at = started_at
        self.receipt = receipt


class ShotState:
    """Ammo, shot-cooldown and reload tracking; ``reload`` is ``None`` when not reloading.

    ``ammo_bar`` is the ``basic.progress`` ammo bar on ``Scope.Global.BUFF``
    while it shows, and ``None`` once another ammo effect takes the scope.
    """

    __slots__ = (
        "ammo",
        "ammo_bar",
        "last_shot_at",
        "reload",
    )

    def __init__(self) -> None:
        self.ammo = 0
        self.ammo_bar: EffectReceipt | None = None
        self.last_shot_at = float("-inf")
        self.reload: ReloadHold | None = None


class TagState:
    """Gameplay state shared by the Tag rules; phase state lives in the :class:`PhaseMachine`.

    Receipts are typed nullable fields (``EffectReceipt | None``) rather than
    opaque ``GameState`` keys, so no runtime ``isinstance`` validation is
    needed to read them back. The Playing rule owns ``hitpoints_receipt``,
    whose ``progress`` the hit rule sets, and clears it and the shot receipts in its
    ``on_exit``.
    """

    __slots__ = (
        "hitpoints",
        "hitpoints_receipt",
        "shot",
    )

    def __init__(self) -> None:
        self.hitpoints = 0
        self.hitpoints_receipt: EffectReceipt | None = None
        self.shot = ShotState()


tag_state = StateSlot(_STATE_KEY, lambda s: TagState(), TagState)
