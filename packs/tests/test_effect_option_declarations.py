"""Every Effect pack item builds from its declared defaults alone.

A builder reads its options with no default of its own, so an option it reads
that its pack's ``effects.json`` doesn't declare with a default fails here.
"""

from __future__ import annotations

import pytest

from engine.effects.builder import EffectBuilder
from packs.tests.effect_options_helper import declared_config, packs_catalog


def _effect_pack_items() -> list[str]:
    registry = packs_catalog().effect_registry
    return [pack + "." + item for pack in registry.names() for item in registry.items(pack)]


@pytest.mark.parametrize("effect", _effect_pack_items())
def test_an_effect_pack_item_builds_pixels_from_its_declared_defaults_alone(effect: str) -> None:
    pack, item = effect.split(".", 1)
    builder = packs_catalog().effect_registry.get(pack, item, EffectBuilder)

    built = builder(effect, declared_config(effect))

    assert built.pixels is not None
