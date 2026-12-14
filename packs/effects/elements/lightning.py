from __future__ import annotations

from effects.effect import Effect, EffectConfig, EffectVerb
from effects.layers.add_samples_renderer import AddSamplesRenderer
from effects.layers.bolt_layer import BoltLayer
from effects.level import effect_level
from effects.palette import Palette, PaletteLUT256
from engine.effects.builder import EffectBuilder

TYPE_CHECKING = False

if TYPE_CHECKING:
    from typing import Final

# fmt: off
_LIGHTNING_PALETTE = bytes([  0,   0,   0,   0,
                             255, 255, 100,   0])
# fmt: on


class LightningEffect(AddSamplesRenderer):
    """Sums its bolts through a palette, emitting one ``STRIKE`` per update in which a bolt
    goes IDLE→STRIKE.
    """

    STRIKE: Final = EffectVerb("strike")
    VERBS: tuple[EffectVerb, ...] = (STRIKE,)

    __slots__ = ["_bolts", "_config"]

    def __init__(
        self,
        bolts: list[BoltLayer],
        palette: Palette,
        config: EffectConfig,
    ) -> None:
        super().__init__(bolts, palette)
        self._bolts = bolts
        self._config = config

    def update(self, elapsed: float) -> None:
        super().update(elapsed)
        for bolt in self._bolts:
            if bolt.at_strike:
                self._config.notify_listeners(self.STRIKE)
                return


class LightningBuilder(EffectBuilder):
    def __call__(self, name: str, config: EffectConfig) -> Effect:
        level = effect_level(config)

        hide_max = 1.5 - (1 - 1 / level)
        strike_duration_max = 1.25 - (1 - 1 / level)
        strike_duration_min = 0.5
        branch_count = max(1, level // 2)

        bolts = [
            BoltLayer(0.25, hide_max, strike_duration_min, strike_duration_max)
            for _ in range(branch_count)
        ]

        return Effect(
            name=name,
            pixels=LightningEffect(bolts, PaletteLUT256(_LIGHTNING_PALETTE), config),
        )


BUILD = LightningBuilder()
