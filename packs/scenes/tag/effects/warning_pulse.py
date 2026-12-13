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
    Effect,
    EffectAudio,
    EffectConfig,
    EffectHaptic,
    HapticPattern,
)
from engine.effects.builder import EffectBuilder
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


class _Builder(EffectBuilder):
    def __call__(self, name: str, config: EffectConfig) -> Effect:
        pulse = config.get_option("pulse_duration")
        look: dict[str, object] = {
            "start_color": 0x000000,
            "end_color": 0xFFFFFF,
            "brighten_duration": pulse * _BRIGHTEN_SHARE,
            "on_duration": 0.0,
            "darken_duration": pulse * _DARKEN_SHARE,
            "off_duration": 0.0,
        }
        base = config.build_inner("basic.pulse", look)
        return Effect(
            name=name,
            pixels=base.pixels,
            audio=_WARNING_PULSE_AUDIO,
            haptic=_WARNING_PULSE_HAPTIC,
        )


BUILD = _Builder()
