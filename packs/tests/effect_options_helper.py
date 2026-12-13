"""Build Effect items the way the engine does, so tests never restate a declared default."""

from __future__ import annotations

from pathlib import Path

from effects.effect import EffectConfig
from engine.effect_options import check_options
from engine.effects.admin import SceneView
from engine.namespace import ActiveSceneNamespace
from engine.pack_catalog import PackCatalog, scan_pack_roots

TYPE_CHECKING = False

if TYPE_CHECKING:
    from effects.effect import Effect, EffectListenerFunc

_PACKS_ROOT = Path(__file__).resolve().parents[1]

_catalog: list[PackCatalog] = []


def packs_catalog() -> PackCatalog:
    """The real ``packs/`` tree, scanned once the way the device scans its flash root."""
    if not _catalog:
        _catalog.append(scan_pack_roots([str(_PACKS_ROOT)]))
    return _catalog[0]


def _namespace(scene: str | None) -> ActiveSceneNamespace:
    """The Active scene namespace with *scene*'s local effects and every Effect pack installed."""
    catalog = packs_catalog()
    namespace = ActiveSceneNamespace(catalog.effect_registry, catalog.pack_sounds)
    local = None if scene is None else catalog.scene_registry.get(scene).local_effect_registry
    namespace.install(SceneView(local, {}, frozenset(catalog.effect_registry.names())))
    return namespace


def declared_config(
    effect: str,
    options: dict[str, object] | None = None,
    *,
    scene: str | None = None,
    resolution: int = 16,
    listeners: list[EffectListenerFunc] | None = None,
) -> EffectConfig:
    """Return the ``EffectConfig`` the engine builds Effect item *effect* with.

    *effect* is qualified: ``pack.item``, or ``scene.item`` for one of
    *scene*'s local effects. *options* are checked against the item's
    declaration, clamped and filled with the declared defaults, as at
    ``set_effect``, and the config can build a wrapper's inner effect.

    Raises:
        EffectOptionError: *options* fail the declaration.
    """
    namespace = _namespace(scene)
    _, pack, item = namespace.resolve_effect(effect)
    checked = check_options(effect, namespace.option_declarations(pack, item), options or {})
    return EffectConfig(resolution, checked, listeners, namespace.build_inner)


def build_declared(
    effect: str,
    options: dict[str, object] | None = None,
    *,
    scene: str | None = None,
    resolution: int = 16,
    listeners: list[EffectListenerFunc] | None = None,
) -> Effect:
    """Build Effect item *effect* from *options* as ``set_effect`` does; see ``declared_config``.

    Raises:
        EffectOptionError: *options*, or the options a wrapper passes to its
            inner effect, fail their declaration.
    """
    outer = EffectConfig(resolution, None, listeners)
    return _namespace(scene).build_inner(effect, options or {}, outer)
