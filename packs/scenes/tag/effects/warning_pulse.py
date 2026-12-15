"""Tag scene "warning_pulse" effect — looping countdown pulse with a blip + buzz on each peak.

Built on ``basic.pulse``. Its one option, ``pulse_duration`` (seconds per
pulse, required), is declared in the scene's ``scene.json``. The Starting rule
passes the ``warning_pulse_duration`` Setting.

The effect owns its look, so it exposes none of the pulse's color or phase
options.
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

_BRIGHTEN_SHARE: Final = 0.5
_DARKEN_SHARE: Final = 0.5

_WARNING_PULSE_AUDIO: Final = EffectAudio(
    clips={PulseEffect.PEAK: AudioPlaybackConfig(name="scene.warning_pulse_peak", loop=False)}
)

_WARNING_PULSE_HAPTIC: Final = EffectHaptic(
    patterns={PulseEffect.PEAK: HapticPattern([HapticPattern.SHARP_CLICK])}
)


class _Builder(ComposedEffectBuilder):
    def derive_options(self, config: EffectConfig, options: dict[str, object]) -> None:
        pulse = config.get_option("pulse_duration")
        options["brighten_duration"] = pulse * _BRIGHTEN_SHARE
        options["darken_duration"] = pulse * _DARKEN_SHARE


BUILD = _Builder(
    "basic.pulse",
    options={"on_duration": 0.0, "off_duration": 0.0},
    audio=_WARNING_PULSE_AUDIO,
    haptic=_WARNING_PULSE_HAPTIC,
)
