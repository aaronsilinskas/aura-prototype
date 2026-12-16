from effects.effect import AudioPlaybackConfig, EffectAudio, EffectVerb
from engine.effects.builder import ComposedEffectBuilder

BUILD = ComposedEffectBuilder(
    "basic.solid",
    options={"color": 0x00FF00},
    audio=EffectAudio(
        clips={
            EffectVerb.START: AudioPlaybackConfig(name="scene.green_light_music_start", loop=True)
        }
    ),
)
