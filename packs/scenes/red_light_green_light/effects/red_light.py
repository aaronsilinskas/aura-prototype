from effects.effect import AudioPlaybackConfig, EffectAudio, EffectVerb
from engine.effects.builder import ComposedEffectBuilder

BUILD = ComposedEffectBuilder(
    "basic.solid",
    options={"color": 0xFF0000},
    audio=EffectAudio(
        clips={EffectVerb.START: AudioPlaybackConfig(name="scene.red_light_music_start", loop=True)}
    ),
)
