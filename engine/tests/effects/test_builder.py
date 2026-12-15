import pytest

from effects.effect import (
    AudioPlaybackConfig,
    EffectAudio,
    EffectConfig,
    EffectHaptic,
    EffectVerb,
    HapticPattern,
)
from engine.effects.builder import ComposedEffectBuilder, EffectBuilder
from engine.tests.effects.helpers import CapturingEffectBuilder, SpyEffectBuilder
from packs.effects.basic.helpers.pulse_effect import PulseEffect
from packs.effects.basic.pulse import PulseBuilder
from packs.tests.effect_options_helper import declared_config

_AUDIO = EffectAudio(clips={EffectVerb.START: AudioPlaybackConfig(name="sfx.boom", loop=False)})
_HAPTIC = EffectHaptic(patterns={EffectVerb.START: HapticPattern([HapticPattern.STRONG_CLICK])})


def test_without_a_base_the_effect_has_no_pixels_and_the_declared_audio_and_haptic() -> None:
    build = ComposedEffectBuilder(audio=_AUDIO, haptic=_HAPTIC)

    effect = build("scene.cue", EffectConfig(resolution=10))

    assert effect.name == "scene.cue"
    assert effect.pixels is None
    assert effect.audio is _AUDIO
    assert effect.haptic is _HAPTIC


def test_fixed_options_without_a_base_are_rejected() -> None:
    with pytest.raises(ValueError, match="base"):
        ComposedEffectBuilder(options={"color": 0xFFFFFF})


def _resolved(
    base: EffectBuilder,
    resolved: dict[str, object] | None = None,
    builder: type[ComposedEffectBuilder] = ComposedEffectBuilder,
    audio: EffectAudio | None = None,
    haptic: EffectHaptic | None = None,
) -> ComposedEffectBuilder:
    """A wrapper over ``basic.base``, resolved as the namespace would, with *resolved* options."""
    build = builder("basic.base", audio=audio, haptic=haptic)
    build.resolve(base, resolved if resolved is not None else {})
    return build


def test_with_a_base_the_effect_carries_the_base_pixels_and_the_declared_audio_and_haptic() -> None:
    base = SpyEffectBuilder()
    build = _resolved(base, audio=_AUDIO, haptic=_HAPTIC)

    effect = build("hit", EffectConfig(7))

    assert effect.name == "hit"
    assert base.created == [effect.pixels]
    assert effect.audio is _AUDIO
    assert effect.haptic is _HAPTIC


def test_with_a_base_and_nothing_added_the_effect_has_no_audio_or_haptic() -> None:
    effect = _resolved(SpyEffectBuilder())("glow", EffectConfig(7))

    assert effect.pixels is not None
    assert effect.audio is None
    assert effect.haptic is None


def test_the_base_gets_its_resolved_options_with_the_callers_laid_over_them() -> None:
    base = CapturingEffectBuilder()
    build = _resolved(base, {"color": 0xFFFFFF, "level": 1})

    build("flash", EffectConfig(7, {"level": 3, "tint": 2}))

    assert base.last_config is not None
    assert [base.last_config.get_option(k) for k in ("color", "level", "tint")] == [0xFFFFFF, 3, 2]


def test_the_base_gets_the_wrappers_resolution_and_listeners() -> None:
    heard: list[EffectVerb] = []
    base = CapturingEffectBuilder()

    _resolved(base)("flash", EffectConfig(7, listeners=[heard.append]))

    assert base.last_config is not None
    base.last_config.notify_listeners(EffectVerb.START)
    assert base.last_config.resolution == 7
    assert heard == [EffectVerb.START]


def test_building_leaves_the_caller_config_and_the_resolved_options_unchanged() -> None:
    resolved: dict[str, object] = {"color": 0xFFFFFF}
    caller = EffectConfig(7, {"level": 2})

    _resolved(CapturingEffectBuilder(), resolved)("flash", caller)

    assert resolved == {"color": 0xFFFFFF}
    assert caller.copy_options() == {"level": 2}


class _Doubling(ComposedEffectBuilder):
    def derive_options(self, config: EffectConfig, options: dict[str, object]) -> None:
        options["speed"] = config.get_option("pace") * 2


def test_derive_options_sets_base_options_computed_from_the_callers() -> None:
    base = CapturingEffectBuilder()

    _resolved(base, {"speed": 1}, _Doubling)("flash", EffectConfig(7, {"pace": 3}))

    assert base.last_config is not None
    assert base.last_config.get_option("speed") == 6


def test_a_wrapper_built_before_its_base_is_resolved_raises() -> None:
    build = ComposedEffectBuilder("basic.solid")

    assert not build.is_resolved()
    with pytest.raises(RuntimeError, match="flash"):
        build("flash", EffectConfig(7))


def test_the_effect_emits_the_custom_verbs_its_base_pixels_declare() -> None:
    build = _resolved(PulseBuilder(), declared_config("basic.pulse").copy_options(), audio=_AUDIO)

    effect = build("warn", EffectConfig(10))

    assert PulseEffect.PEAK in effect.emitted_verbs()
