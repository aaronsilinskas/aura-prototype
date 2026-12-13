import random

from effects.effect import Effect, EffectConfig
from effects.layers.add_samples_renderer import AddSamplesRenderer
from effects.layers.breeze_layer import BreezeLayer
from effects.level import EFFECT_TOP_LEVEL, effect_level
from effects.palette import PaletteLUT256
from engine.effects.builder import EffectBuilder
from engine.lerp import level_lerp

# fmt: off
_AIR_PALETTE = bytes([
      0,   0,   0,   0,
     68,  54,   0,  98,
    138, 176,  70, 224,
    216, 228, 198, 255,
    255, 255, 255, 255,
])
# fmt: on


class AirBuilder(EffectBuilder):
    def __call__(self, name: str, config: EffectConfig) -> Effect:
        level = effect_level(config)

        breeze_count = 1 + level // 5
        padding = level_lerp(level, 0.3, 0.0, EFFECT_TOP_LEVEL)
        multiplier_end = level_lerp(level, 0.0, 0.5, EFFECT_TOP_LEVEL) + 0.50 / breeze_count

        hide_dur_min = 0.5
        hide_dur_max = level_lerp(level, 3.0, 1.0, EFFECT_TOP_LEVEL)
        sweep_dur_min = 2.0
        sweep_dur_max = level_lerp(level, 2.5, 5.0, EFFECT_TOP_LEVEL)

        breezes: list[BreezeLayer] = []
        for _ in range(breeze_count):
            breezes.append(
                BreezeLayer(
                    padding,
                    multiplier_end,
                    hide_dur_min,
                    hide_dur_max,
                    sweep_dur_min,
                    sweep_dur_max,
                    initial_delay=random.uniform(0.0, hide_dur_max),
                )
            )

        return Effect(name=name, pixels=AddSamplesRenderer(breezes, PaletteLUT256(_AIR_PALETTE)))


BUILD = AirBuilder()
