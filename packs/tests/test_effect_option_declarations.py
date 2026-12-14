"""Every Effect item builds from its declared defaults, with a sample for each required option.

A builder reads its options with no default of its own, so an option it reads
that its pack's ``effects.json``, or its scene's ``scene.json``, doesn't
declare fails here. So does a wrapper whose fixed options fail its base's
declaration, which the engine checks only when it first resolves the wrapper.
"""

from __future__ import annotations

import pytest

from engine.settings import OptionDeclaration
from packs.tests.effect_options_helper import build_declared, packs_catalog

# A value of each type for a required option, which has no default to build from.
_SAMPLES: dict[str, object] = {"int": 1, "float": 1.0, "bool": True, "str": "a", "list": []}


def _pack_items() -> list[pytest.ParameterSet]:
    registry = packs_catalog().effect_registry
    return [
        pytest.param(
            f"{pack}.{item}", registry.option_declarations(pack, item), id=f"{pack}.{item}"
        )
        for pack in registry.names()
        for item in registry.items(pack)
    ]


def _scene_local_items() -> list[pytest.ParameterSet]:
    scenes = packs_catalog().scene_registry
    items = []
    for scene in scenes.names():
        local = scenes.get(scene).local_effect_registry
        items += [
            pytest.param(
                scene, f"scene.{item}", local.option_declarations(item), id=f"{scene}.{item}"
            )
            for item in local.items()
        ]
    return items


def _required_samples(declarations: dict[str, OptionDeclaration]) -> dict[str, object]:
    return {
        name: declaration.clamp(_SAMPLES[declaration.type_name])
        for name, declaration in declarations.items()
        if declaration.required
    }


@pytest.mark.parametrize(("effect", "declarations"), _pack_items())
def test_an_effect_pack_item_builds_pixels_from_its_declared_defaults(
    effect: str, declarations: dict[str, OptionDeclaration]
) -> None:
    built = build_declared(effect, _required_samples(declarations))

    assert built.pixels is not None


@pytest.mark.parametrize(("scene", "effect", "declarations"), _scene_local_items())
def test_a_scene_local_effect_builds_from_its_declared_defaults(
    scene: str, effect: str, declarations: dict[str, OptionDeclaration]
) -> None:
    built = build_declared(effect, _required_samples(declarations), scene=scene)

    assert built.pixels is not None or built.audio is not None
