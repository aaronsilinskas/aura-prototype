from __future__ import annotations

from effects.effect import Effect, EffectAudio, EffectConfig, EffectHaptic


class EffectBuilder:
    """Factory interface for constructing ``Effect`` instances by name."""

    def __call__(self, name: str, config: EffectConfig) -> Effect:
        """Build an Effect for the named effect.

        Args:
            name: The bare effect name, without its pack or ``scene`` prefix
                (e.g. ``"flash"`` for ``"color.flash"``).
            config: Runtime configuration for the render pass. ``config.get_option``
                carries any effect-specific parameters (e.g. duration, color).
                ``config.resolution`` describes the output hardware.

        Returns:
            A configured ``Effect`` ready to be advanced each frame, new on
            every call, so callers such as ``ComposedEffectBuilder`` may modify it.
        """
        raise NotImplementedError


class ComposedEffectBuilder(EffectBuilder):
    """Builds a base effect's pixels plus a declared ``EffectAudio`` and ``EffectHaptic``.

    *base* is the qualified name of the effect this wrapper is built over, and
    *options* fix some of its options. The first time the Active scene
    namespace resolves the wrapper, it checks *options* against the base's
    declaration and hands ``resolve`` the base's builder and its full options
    (``check_wrapped_options``). Each build then gives the base those options,
    with the caller's checked options and ``derive_options`` laid over them,
    and the caller's resolution and listeners. The base's pixels carry their
    declared custom verbs, so clips and patterns may be keyed on them (a
    pulse's ``PEAK``), and ``EffectManager`` checks those keys as for any
    effect. Without a base the effect has no pixels. Whatever audio or haptic
    the base built is replaced.

    Raises:
        ValueError: *options* are given without a *base* to apply them to.
    """

    def __init__(
        self,
        base: str | None = None,
        options: dict[str, object] | None = None,
        audio: EffectAudio | None = None,
        haptic: EffectHaptic | None = None,
    ) -> None:
        if base is None and options is not None:
            raise ValueError("ComposedEffectBuilder options need a base to apply them to")
        self.base = base
        self.fixed_options = options if options is not None else {}
        self._audio = audio
        self._haptic = haptic
        self._base_builder: EffectBuilder | None = None
        self._base_options: dict[str, object] = {}

    def is_resolved(self) -> bool:
        """Whether the wrapper can build: it has no base, or ``resolve`` has run."""
        return self.base is None or self._base_builder is not None

    def resolve(self, builder: EffectBuilder, options: dict[str, object]) -> None:
        """Build the base with *builder* from *options*: the checked fixed ones and its defaults."""
        self._base_builder = builder
        self._base_options = options

    def derive_options(self, config: EffectConfig, options: dict[str, object]) -> None:
        """Set base options computed from *config* in *options*; nothing checks them.

        A wrapper whose look follows one of its own options overrides this.
        """

    def __call__(self, name: str, config: EffectConfig) -> Effect:
        builder = self._base_builder
        if builder is None:
            if self.base is not None:
                raise RuntimeError(f"Wrapper '{name}' was built before its base was resolved")
            return Effect(name, audio=self._audio, haptic=self._haptic)
        options = dict(self._base_options)
        options.update(config.copy_options())
        self.derive_options(config, options)
        effect = builder(name, EffectConfig(config.resolution, options, config.listeners))
        effect.audio = self._audio
        effect.haptic = self._haptic
        return effect
