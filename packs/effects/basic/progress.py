from effects.effect import Effect, EffectConfig
from effects.layers.progress_layer import ProgressLayer
from effects.layers.progress_renderer import ProgressRenderer
from engine.effects.builder import EffectBuilder


class ProgressBuilder(EffectBuilder):
    """Builds a progress bar from the ``color`` and ``progress`` options, both live."""

    def __call__(self, name: str, config: EffectConfig) -> Effect:
        color = config.get_option("color")
        progress = config.get_option("progress")
        return Effect(name=name, pixels=ProgressRenderer(ProgressLayer(progress), color))


BUILD = ProgressBuilder()
