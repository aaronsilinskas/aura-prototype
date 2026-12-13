import pytest

from effects.effect import (
    AudioPlaybackConfig,
    Effect,
    EffectAudio,
    EffectConfig,
    EffectHaptic,
    EffectListenerFunc,
    EffectVerb,
    HapticPattern,
)
from engine.effects.builder import ComposedEffectBuilder, EffectBuilder
from engine.tests.effects.helpers import CapturingEffectBuilder, SpyEffectBuilder
from packs.effects.basic.helpers.pulse_effect import PulseEffect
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


class _InnerBuilds:
    """A fake engine behind ``EffectConfig.build_inner``: builds *builder*, records each call."""

    def __init__(self, builder: EffectBuilder) -> None:
        self.builder = builder
        self.calls: list[tuple[str, dict[str, object]]] = []

    def __call__(self, effect: str, options: dict[str, object], outer: EffectConfig) -> Effect:
        self.calls.append((effect, options))
        return self.builder(effect, EffectConfig(outer.resolution, options, outer.listeners))


def _config(
    inner: _InnerBuilds,
    options: dict[str, object] | None = None,
    listeners: list[EffectListenerFunc] | None = None,
) -> EffectConfig:
    return EffectConfig(7, options, listeners, inner)


def test_with_a_base_the_effect_carries_the_base_pixels_and_the_declared_audio_and_haptic() -> None:
    inner = _InnerBuilds(SpyEffectBuilder())
    build = ComposedEffectBuilder("basic.spy", audio=_AUDIO, haptic=_HAPTIC)

    effect = build("hit", _config(inner))

    assert effect.name == "hit"
    assert inner.calls == [("basic.spy", {})]
    assert isinstance(inner.builder, SpyEffectBuilder)
    assert inner.builder.created == [effect.pixels]
    assert effect.audio is _AUDIO
    assert effect.haptic is _HAPTIC


def test_with_a_base_and_nothing_added_the_effect_has_no_audio_or_haptic() -> None:
    build = ComposedEffectBuilder("basic.spy")

    effect = build("glow", _config(_InnerBuilds(SpyEffectBuilder())))

    assert effect.pixels is not None
    assert effect.audio is None
    assert effect.haptic is None


def test_the_wrappers_own_options_pass_to_the_base() -> None:
    inner = _InnerBuilds(CapturingEffectBuilder())
    build = ComposedEffectBuilder("basic.solid")

    build("hit", _config(inner, {"level": 3}))

    assert inner.calls == [("basic.solid", {"level": 3})]


def test_fixed_options_join_the_wrappers_own_options_on_the_base() -> None:
    inner = _InnerBuilds(CapturingEffectBuilder())
    build = ComposedEffectBuilder("basic.solid", options={"color": 0xFFFFFF})

    build("flash", _config(inner, {"color": 0x00FF00, "level": 3}))

    assert inner.calls == [("basic.solid", {"color": 0xFFFFFF, "level": 3})]


def test_the_base_gets_the_wrappers_resolution_and_listeners() -> None:
    heard: list[EffectVerb] = []
    capturing = CapturingEffectBuilder()
    build = ComposedEffectBuilder("basic.solid", options={"color": 0xFFFFFF})

    build("flash", _config(_InnerBuilds(capturing), listeners=[heard.append]))

    assert capturing.last_config is not None
    capturing.last_config.notify_listeners(EffectVerb.START)
    assert capturing.last_config.resolution == 7
    assert heard == [EffectVerb.START]


def test_fixed_options_leave_the_caller_config_unchanged() -> None:
    build = ComposedEffectBuilder("basic.solid", options={"color": 0xFFFFFF})
    caller = _config(_InnerBuilds(CapturingEffectBuilder()), {"color": 0x00FF00})

    build("flash", caller)

    assert caller.get_option("color") == 0x00FF00


def test_a_base_needs_a_config_the_engine_made() -> None:
    build = ComposedEffectBuilder("basic.solid")

    with pytest.raises(RuntimeError, match=r"basic\.solid"):
        build("flash", EffectConfig(resolution=7))


def test_the_effect_emits_the_custom_verbs_its_base_pixels_declare() -> None:
    build = ComposedEffectBuilder("basic.pulse", audio=_AUDIO)

    effect = build("warn", declared_config("basic.pulse", resolution=10))

    assert PulseEffect.PEAK in effect.emitted_verbs()
