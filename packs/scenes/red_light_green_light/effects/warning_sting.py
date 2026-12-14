"""RLGL scene "warning_sting" effect — looping warning pulse with a sting + click on each peak.

Built on ``basic.pulse``. Its one option, ``pulse_duration`` (seconds per
pulse, required), is declared in the scene's ``scene.json``. The rule behind
Red Warning and Green Warning passes the Game Level's duration, scaled between
the ``warning_pulse_max`` and ``warning_pulse_min`` Settings.

The effect owns its look, with no off phase so one pulse runs straight into
the next, and it exposes none of the pulse's color or phase options.
"""

from __future__ import annotations

from effects.effect import (
    AudioPlaybackConfig,
    EffectAudio,
    EffectConfig,
    EffectHaptic,
    HapticPattern,
)
from engine.effects.builder import ComposedEffectBuilder
from packs.effects.basic.helpers.pulse_effect import PulseEffect

TYPE_CHECKING = False

if TYPE_CHECKING:
    from typing import Final

_BRIGHTEN_SHARE: Final = 0.3
_ON_SHARE: Final = 0.4
_DARKEN_SHARE: Final = 0.3

_WARNING_STING_AUDIO: Final = EffectAudio(
    clips={PulseEffect.PEAK: AudioPlaybackConfig(name="scene.warning_sting_peak", loop=False)}
)

_WARNING_STING_HAPTIC: Final = EffectHaptic(
    patterns={PulseEffect.PEAK: HapticPattern([HapticPattern.STRONG_CLICK])}
)


class _Builder(ComposedEffectBuilder):
    def derive_options(self, config: EffectConfig, options: dict[str, object]) -> None:
        pulse = config.get_option("pulse_duration")
        options["brighten_duration"] = pulse * _BRIGHTEN_SHARE
        options["on_duration"] = pulse * _ON_SHARE
        options["darken_duration"] = pulse * _DARKEN_SHARE


BUILD = _Builder(
    "basic.pulse",
    options={"end_color": 0xFFFF00, "off_duration": 0.0},
    audio=_WARNING_STING_AUDIO,
    haptic=_WARNING_STING_HAPTIC,
)
