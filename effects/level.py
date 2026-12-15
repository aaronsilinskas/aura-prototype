"""The Effect Level: an effect's build-time intensity in the range [1, 10].

Builders interpolate across it with ``engine.lerp.level_lerp``, passing
``EFFECT_TOP_LEVEL``.
"""

from __future__ import annotations

TYPE_CHECKING = False

if TYPE_CHECKING:
    from typing import Final

    from effects.effect import EffectConfig

EFFECT_TOP_LEVEL: Final = 10


def effect_level(config: EffectConfig) -> int:
    """Return the ``level`` option, which the engine checked, clamped and defaulted to 1."""
    level: int = config.get_option("level")
    return level
