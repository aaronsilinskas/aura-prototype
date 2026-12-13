from __future__ import annotations

from engine.engine import GameRule
from engine.input import InputEvents
from engine.network import NetworkEvents
from engine.state import EffectReceipt, GameState, Scope
from packs.scenes.ir_range_receiver.rules.helpers.ir_range_meter import ir_range_meter
from packs.scenes.ir_range_receiver.rules.helpers.reception_quality_meter import (
    STATE_PARTIAL,
    ReceptionQuality,
)

TYPE_CHECKING = False

if TYPE_CHECKING:
    from typing import Final

_LAST_RENDER_KEY: Final = "ir_range_last_render"
_BAR_KEY: Final = "ir_range_bar"
_NEXT_PRINT_KEY: Final = "ir_range_next_print"
_PRINT_INTERVAL: Final = 1.0


class IrRangeReceiverRule(GameRule):
    """Renders a green/yellow/red pixel meter from IR reception quality.

    The ``Sensors`` heartbeat drives the meter's silence timeout: no event fires
    when transmission goes quiet. A partial reading shows a bar, whose live
    ``progress`` follows the rate while the reading stays partial; a perfect or
    silent reading shows a solid color in its place.
    """

    def __init__(self) -> None:
        self.on(NetworkEvents.IRReceived, self._on_ir_received)
        self.on(InputEvents.Sensors, self._on_sensors)

    def _on_ir_received(self, event: NetworkEvents.IRReceived, state: GameState) -> None:
        # Byte 0 is the sequence number; the rest is telemetry the meter
        # has no use for.
        ir_range_meter(state).record(event.data[0], state.total)

    def _on_sensors(self, event: InputEvents.Sensors, state: GameState) -> None:
        quality = ir_range_meter(state).evaluate(state.total)

        render_key = (quality.state, quality.progress)
        if state.get(_LAST_RENDER_KEY, None) != render_key:
            state.set(_LAST_RENDER_KEY, render_key)
            self._render(quality, state)

        self._maybe_print(quality, state)

    def _render(self, quality: ReceptionQuality, state: GameState) -> None:
        if quality.state != STATE_PARTIAL:
            state.effect_controls.set_effect(
                Scope.NON_AMBIENT, "basic.solid", {"color": quality.color}
            )
            state.delete(_BAR_KEY)
            return
        bar = state.get_or_none(_BAR_KEY, EffectReceipt)
        if bar is not None:
            bar.set_option("progress", quality.progress)
            return
        bar = state.effect_controls.set_effect(
            Scope.NON_AMBIENT,
            "basic.progress",
            {"progress": quality.progress, "color": quality.color},
        )
        state.set(_BAR_KEY, bar)

    def _maybe_print(self, quality: ReceptionQuality, state: GameState) -> None:
        if state.total < state.get(_NEXT_PRINT_KEY, 0.0):
            return
        state.set(_NEXT_PRINT_KEY, state.total + _PRINT_INTERVAL)
        print(
            "[ir_range state="
            + quality.state
            + " rate="
            + str(quality.progress)
            + " received="
            + str(quality.received)
            + " dropped="
            + str(quality.dropped)
            + "]"
        )


RULE = IrRangeReceiverRule()
