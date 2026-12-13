"""``effect_level`` reads the ``level`` option; the engine clamps and defaults it at build.

The clamping and the default are tested where they happen, at ``set_effect``
(``engine/tests/effects/test_manager_effect_options.py``).
"""

from effects.effect import EffectConfig
from effects.level import effect_level


def test_effect_level_returns_the_level_option() -> None:
    for level in range(1, 11):
        assert effect_level(EffectConfig(resolution=8, options={"level": level})) == level
