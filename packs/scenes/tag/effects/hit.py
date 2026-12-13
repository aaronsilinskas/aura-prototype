"""Tag scene "hit" effect — shared, unmistakable hit moment on ``Scope.Global.MAIN``.

A black-to-white pulse whose options override anything a caller passes. The
clip's ``stops_effect=True`` ends the effect, returning the scope to dark, the
moment the clip finishes.
"""

from effects.effect import (
    AudioPlaybackConfig,
    EffectAudio,
    EffectHaptic,
    EffectVerb,
    HapticPattern,
)
from engine.effects.builder import ComposedEffectBuilder
from packs.effects.basic.pulse import PulseBuilder

BUILD = ComposedEffectBuilder(
    PulseBuilder(),
    options={
        "start_color": 0x000000,
        "end_color": 0xFFFFFF,
        "brighten_duration": 0.5,
        "on_duration": 0.5,
        "darken_duration": 0.5,
        "off_duration": 0.5,
    },
    audio=EffectAudio(
        clips={
            EffectVerb.START: AudioPlaybackConfig(
                name="scene.hit_start", loop=False, stops_effect=True
            )
        }
    ),
    haptic=EffectHaptic(
        patterns={
            EffectVerb.START: HapticPattern(
                [
                    HapticPattern.STRONG_BUZZ,
                    HapticPattern.PAUSE_250,
                    HapticPattern.STRONG_CLICK,
                ]
            )
        }
    ),
)
