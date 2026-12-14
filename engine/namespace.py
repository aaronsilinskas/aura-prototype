"""ActiveSceneNamespace — the names the active scene can reach, and how they resolve.

Owns the ``scene.``/``<pack>.`` routing, the declared-pack gate, the failure
when no scene is installed, and the wording of every name resolution error.
Hardware must not import this module (import-linter enforces it).
"""

from __future__ import annotations

__all__ = [
    "CLIP",
    "EFFECT",
    "ActiveSceneNamespace",
    "MissingPrefixError",
    "NoActiveSceneError",
    "UndeclaredPackError",
]

from engine.effect_options import check_wrapped_options
from engine.effects.builder import ComposedEffectBuilder, EffectBuilder
from engine.packs import PackRegistry, RegistryError, UnknownItemError, UnknownPackError

TYPE_CHECKING = False

if TYPE_CHECKING:
    from engine.effects.admin import SceneView
    from engine.scene import SceneLocalRegistry
    from engine.settings import OptionDeclaration

_SCENE_PREFIX = "scene"

# The kinds of name the namespace resolves; each error's ``kind`` is one of these.
EFFECT = "effect"
CLIP = "clip"


class NoActiveSceneError(RegistryError):
    def __init__(self, name: str, kind: str) -> None:
        self.name = name
        self.kind = kind
        super().__init__(f"Cannot resolve {kind} '{name}': no scene is active")


class MissingPrefixError(RegistryError):
    def __init__(self, name: str, kind: str) -> None:
        self.name = name
        self.kind = kind
        super().__init__(f"{kind.capitalize()} name '{name}' has no 'scene.' or '<pack>.' prefix")


class UndeclaredPackError(RegistryError):
    def __init__(self, name: str, kind: str, pack_name: str) -> None:
        self.name = name
        self.kind = kind
        self.pack_name = pack_name
        super().__init__(
            f"{kind.capitalize()} '{name}' uses pack '{pack_name}', "
            + "which the active scene does not declare in effect_packs"
        )


class ActiveSceneNamespace:
    """Resolves names against the Scene view last installed.

    Nothing is cached between lookups beyond what the registries cache
    themselves, and the base a wrapper effect resolves to the first time.
    """

    __slots__ = (
        "_declared_packs",
        "_effect_registry",
        "_known_packs",
        "_local_effects",
        "_local_sounds",
        "_pack_sounds",
    )

    def __init__(self, effect_registry: PackRegistry, pack_sounds: dict[str, str]) -> None:
        self._effect_registry: PackRegistry = effect_registry
        self._known_packs: frozenset[str] = frozenset(effect_registry.names())
        self._pack_sounds: dict[str, str] = pack_sounds
        self._local_effects: SceneLocalRegistry | None = None
        self._local_sounds: dict[str, str] = {}
        self._declared_packs: frozenset[str] | None = None

    def install(self, view: SceneView) -> None:
        """Replace the installed Scene view with *view*."""
        self._local_effects = view.local_effects
        self._local_sounds = view.local_sounds
        self._declared_packs = view.declared_packs

    def resolve_effect(self, name: str) -> tuple[EffectBuilder, str, str]:
        """Return ``(builder, pack_name, effect_name)`` for the qualified effect *name*.

        ``scene.<effect>`` resolves against the installed local effects (and
        ``pack_name`` is ``"scene"``); ``<pack>.<effect>`` against a shared
        pack the installed scene declared.

        The first time it resolves a wrapper effect (a ``ComposedEffectBuilder``
        with a base), it resolves the base by name the same way and checks the
        options the wrapper fixes against the base's declaration, once.

        Raises, in check order:
            MissingPrefixError: *name* has no prefix (even before any install).
            NoActiveSceneError: no scene has been installed.
            UnknownPackError: the pack is not an installed effect pack.
            UndeclaredPackError: the pack is installed but not declared.
            UnknownItemError: the scene's locals or the pack have no such effect.
            ItemTypeError, MissingItemAttributeError: the item's ``BUILD`` is
                bad or missing; propagated unchanged from the registry.
            WrapperOptionError: a wrapper's fixed options fail its base's
                declaration, or it declares one of the base's options.
        """
        pack_name, item_name, declared_packs = self._split(name, EFFECT)
        if pack_name == _SCENE_PREFIX:
            local_effects = self._local_effects
            if local_effects is None:
                raise UnknownItemError(item_name, [], name=name, kind=EFFECT)
            try:
                builder = local_effects.get(item_name, EffectBuilder)
            except UnknownItemError as exc:
                raise UnknownItemError(item_name, exc.available, name=name, kind=EFFECT) from exc
        else:
            self._check_pack(name, EFFECT, pack_name, declared_packs)
            try:
                builder = self._effect_registry.get(pack_name, item_name, EffectBuilder)
            except UnknownItemError as exc:
                raise UnknownItemError(
                    item_name, exc.available, pack_name=pack_name, name=name, kind=EFFECT
                ) from exc
        if isinstance(builder, ComposedEffectBuilder) and not builder.is_resolved():
            self._resolve_wrapper(builder, pack_name, item_name)
        return builder, pack_name, item_name

    def _resolve_wrapper(
        self, wrapper: ComposedEffectBuilder, pack_name: str, item_name: str
    ) -> None:
        base_name = wrapper.base
        assert base_name is not None  # is_resolved() is True without a base
        base, base_pack, base_item = self.resolve_effect(base_name)
        options = check_wrapped_options(
            pack_name + "." + item_name,
            self.option_declarations(pack_name, item_name),
            base_pack + "." + base_item,
            self.option_declarations(base_pack, base_item),
            wrapper.fixed_options,
        )
        wrapper.resolve(base, options)

    def option_declarations(self, pack_name: str, effect_name: str) -> dict[str, OptionDeclaration]:
        """Return the **Effect option** declarations of an effect ``resolve_effect`` returned.

        A Scene-local effect's (*pack_name* ``scene``) come from the installed
        scene's ``scene.json``, an Effect pack item's from its ``effects.json``.
        """
        if pack_name == _SCENE_PREFIX:
            local_effects = self._local_effects
            if local_effects is None:
                return {}
            return local_effects.option_declarations(effect_name)
        return self._effect_registry.option_declarations(pack_name, effect_name)

    def resolve_clip(self, name: str) -> str:
        """Return the WAV path for the qualified clip *name*.

        Routes like ``resolve_effect``: ``scene.<clip>`` against the installed
        local sounds, ``<pack>.<clip>`` against a declared effect pack's
        sounds. A clip inside a pack effect gets no allowance for that
        effect's own pack; every clip resolves against the active scene.

        Raises, in check order:
            MissingPrefixError: *name* has no prefix (even before any install).
            NoActiveSceneError: no scene has been installed.
            UnknownPackError: the pack is not an installed effect pack.
            UndeclaredPackError: the pack is installed but not declared.
            UnknownItemError: the scene or the pack has no such clip. A pack
                with no sounds is still known, so it lands here too.
        """
        pack_name, item_name, declared_packs = self._split(name, CLIP)
        if pack_name == _SCENE_PREFIX:
            path = self._local_sounds.get(item_name)
            if path is None:
                raise UnknownItemError(item_name, sorted(self._local_sounds), name=name, kind=CLIP)
            return path
        self._check_pack(name, CLIP, pack_name, declared_packs)
        path = self._pack_sounds.get(name)
        if path is None:
            prefix = pack_name + "."
            available = sorted(k[len(prefix) :] for k in self._pack_sounds if k.startswith(prefix))
            raise UnknownItemError(item_name, available, pack_name=pack_name, name=name, kind=CLIP)
        return path

    def _split(self, name: str, kind: str) -> tuple[str, str, frozenset[str]]:
        """Split *name* into ``(prefix, item, declared_packs)`` for the installed scene."""
        if "." not in name:
            raise MissingPrefixError(name, kind)
        declared_packs = self._declared_packs
        if declared_packs is None:
            raise NoActiveSceneError(name, kind)
        pack_name, item_name = name.split(".", 1)
        return pack_name, item_name, declared_packs

    def _check_pack(
        self, name: str, kind: str, pack_name: str, declared_packs: frozenset[str]
    ) -> None:
        if pack_name not in self._known_packs:
            raise UnknownPackError(pack_name, name=name, kind=kind)
        if pack_name not in declared_packs:
            raise UndeclaredPackError(name, kind, pack_name)
