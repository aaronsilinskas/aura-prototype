"""``effect_level`` reads the ``level`` option; the engine clamps and defaults it at build."""

from effects.effect import EffectConfig
from effects.level import effect_level


def test_effect_level_returns_the_level_option() -> None:
    for level in range(1, 11):
        assert effect_level(EffectConfig(resolution=8, options={"level": level})) == level
