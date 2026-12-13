"""The ``PackCatalog`` scan checks each Effect pack item's Effect option declarations.

Every test lays out an Effect pack with the shared ``pack_tree`` builder and
observes the scanned registry or the error the scan raises.
"""

from __future__ import annotations

import pytest

from engine.pack_catalog import (
    EffectOptionDeclarationError,
    MalformedManifestError,
    MalformedSceneError,
    ReservedOptionError,
)

_GLOW = {"glow": "BUILD = 1"}


def _scan_glow_declaring(pack_tree, effects: object):
    root = pack_tree.root("eo_flash")
    pack_tree.effect_pack(root, "basic", items=_GLOW, effects=effects)
    return pack_tree.scan_roots(root)


def _glow_options(options: object) -> dict:
    return {"glow": {"options": options}}


def test_a_declared_option_reaches_the_registry_with_its_range_and_live_flag(pack_tree) -> None:
    catalog = _scan_glow_declaring(
        pack_tree,
        _glow_options({"speed": {"type": "float", "default": 1, "min": 0, "max": 2, "live": True}}),
    )

    speed = catalog.effect_registry.option_declarations("basic", "glow")["speed"]

    assert (speed.type_name, speed.default, speed.minimum, speed.maximum, speed.live) == (
        "float",
        1.0,
        0.0,
        2.0,
        True,
    )


def test_an_item_the_effects_section_leaves_out_declares_no_options(pack_tree) -> None:
    catalog = _scan_glow_declaring(pack_tree, None)

    assert catalog.effect_registry.option_declarations("basic", "glow") == {}


@pytest.mark.parametrize(
    "declaration",
    [
        pytest.param("int", id="not an object"),
        pytest.param({"type": "int", "step": 1}, id="unknown key"),
        pytest.param({"type": "colour"}, id="unknown type"),
        pytest.param({"type": "int", "default": 1.5}, id="default of the wrong type"),
        pytest.param({"type": "int", "default": 11, "max": 10}, id="default above max"),
        pytest.param({"type": "float", "default": -0.5, "min": 0.0}, id="default below min"),
        pytest.param({"type": "str", "min": 0}, id="range on a type without one"),
        pytest.param({"type": "int", "min": 0.5}, id="bound of the wrong type"),
        pytest.param({"type": "int", "min": 5, "max": 1}, id="min above max"),
        pytest.param({"type": "bool", "live": "yes"}, id="live not a bool"),
        pytest.param({"type": "int", "description": 7}, id="description not a string"),
    ],
)
def test_a_malformed_declaration_raises_effect_option_declaration_error_naming_it(
    pack_tree, declaration
) -> None:
    with pytest.raises(EffectOptionDeclarationError) as excinfo:
        _scan_glow_declaring(pack_tree, _glow_options({"speed": declaration}))

    assert (excinfo.value.effect, excinfo.value.option) == ("glow", "speed")
    assert excinfo.value.path.endswith("effects.json")


def test_a_declaration_of_level_raises_reserved_option_error(pack_tree) -> None:
    with pytest.raises(ReservedOptionError) as excinfo:
        _scan_glow_declaring(pack_tree, _glow_options({"level": {"type": "int", "default": 1}}))

    assert (excinfo.value.effect, excinfo.value.option) == ("glow", "level")


@pytest.mark.parametrize(
    "effects",
    [
        pytest.param([], id="section not an object"),
        pytest.param({"spark": {"options": {}}}, id="names no item of the pack"),
        pytest.param({"glow": []}, id="item entry not an object"),
        pytest.param({"glow": {"settings": {}}}, id="item entry with an unknown key"),
        pytest.param({"glow": {"options": []}}, id="options not an object"),
    ],
)
def test_a_malformed_effects_section_raises_malformed_manifest_error(pack_tree, effects) -> None:
    with pytest.raises(MalformedManifestError):
        _scan_glow_declaring(pack_tree, effects)


def _scan_scene_glow_declaring(pack_tree, effect_options: object):
    root = pack_tree.root("eo_scene")
    pack_tree.scene(root, "game", effects=_GLOW, effect_options=effect_options)
    return pack_tree.scan_roots(root)


def test_a_scene_local_declaration_reaches_the_scene_local_registry(pack_tree) -> None:
    catalog = _scan_scene_glow_declaring(
        pack_tree, _glow_options({"speed": {"type": "float", "min": 0, "max": 2}})
    )

    local = catalog.scene_registry.get("game").local_effect_registry
    speed = local.option_declarations("glow")["speed"]

    assert (speed.type_name, speed.required, speed.minimum, speed.maximum) == (
        "float",
        True,
        0.0,
        2.0,
    )


def test_a_scene_local_effect_the_scene_leaves_out_declares_no_options(pack_tree) -> None:
    catalog = _scan_scene_glow_declaring(pack_tree, None)

    local = catalog.scene_registry.get("game").local_effect_registry
    assert local.option_declarations("glow") == {}


def test_a_malformed_scene_local_declaration_raises_effect_option_declaration_error(
    pack_tree,
) -> None:
    with pytest.raises(EffectOptionDeclarationError) as excinfo:
        _scan_scene_glow_declaring(pack_tree, _glow_options({"speed": {"type": "colour"}}))

    assert (excinfo.value.effect, excinfo.value.option) == ("glow", "speed")
    assert excinfo.value.path.endswith("scene.json")


def test_a_scene_local_declaration_of_level_raises_reserved_option_error(pack_tree) -> None:
    with pytest.raises(ReservedOptionError):
        _scan_scene_glow_declaring(pack_tree, _glow_options({"level": {"type": "int"}}))


@pytest.mark.parametrize(
    "effects",
    [
        pytest.param([], id="section not an object"),
        pytest.param({"spark": {"options": {}}}, id="names no scene-local effect"),
        pytest.param({"glow": {"options": []}}, id="options not an object"),
    ],
)
def test_a_malformed_scene_effects_section_raises_malformed_scene_error(pack_tree, effects) -> None:
    with pytest.raises(MalformedSceneError):
        _scan_scene_glow_declaring(pack_tree, effects)
