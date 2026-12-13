"""Check options against the real Effect option declarations, so tests never restate a default."""

from __future__ import annotations

from pathlib import Path

from effects.effect import EffectConfig
from engine.effect_options import check_options
from engine.pack_catalog import PackCatalog, scan_pack_roots

TYPE_CHECKING = False

if TYPE_CHECKING:
    from effects.effect import EffectListenerFunc

_PACKS_ROOT = Path(__file__).resolve().parents[1]

_catalog: list[PackCatalog] = []


def packs_catalog() -> PackCatalog:
    """The real ``packs/`` tree, scanned once the way the device scans its flash root."""
    if not _catalog:
        _catalog.append(scan_pack_roots([str(_PACKS_ROOT)]))
    return _catalog[0]


def declared_config(
    effect: str,
    options: dict[str, object] | None = None,
    *,
    resolution: int = 16,
    listeners: list[EffectListenerFunc] | None = None,
) -> EffectConfig:
    """Return the ``EffectConfig`` the engine builds Effect pack item *effect* (``pack.item``) with.

    *options* are checked against the item's declaration in its pack's
    ``effects.json``, clamped and filled with the declared defaults, as at
    ``set_effect``.

    Raises:
        EffectOptionError: *options* fail the declaration.
    """
    pack, item = effect.split(".", 1)
    declarations = packs_catalog().effect_registry.option_declarations(pack, item)
    checked = check_options(effect, declarations, options or {})
    return EffectConfig(resolution, checked, listeners)
