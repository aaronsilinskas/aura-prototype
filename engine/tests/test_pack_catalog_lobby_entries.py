"""The ``PackCatalog`` scan checks the options of each entry in the lobby's ``entries`` Setting.

Each test lays out a ``lobby`` Rule pack, an Effect pack ``eo`` and a scene
running the lobby with ``pack_tree``, and observes whether the scan accepts
the scene's entries, given in its ``scene.json`` or as Setting overrides.
"""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from engine.pack_catalog import LobbyEntryError, PackScanError

_ITEM = "BUILD = 1\n"

_GLOW_OPTIONS = {
    "color": {"type": "int", "default": 0},
    "label": {"type": "str"},
}


def _scan(pack_tree, entries: Sequence[object], *, as_override: bool = False):
    root = pack_tree.root("lb_card")
    pack_tree.effect_pack(
        root, "eo", items={"glow": _ITEM}, effects={"glow": {"options": _GLOW_OPTIONS}}
    )
    pack_tree.rule_pack(root, "lobby", settings={"entries": {"type": "list", "default": []}})
    lobby: dict[str, object] = {"name": "lobby", "version": "1.0"}
    if not as_override:
        lobby["settings"] = {"entries": entries}
    pack_tree.scene(
        root,
        "hall",
        effect_packs=[{"name": "eo", "version": "1.0"}],
        rule_packs=[lobby],
        effects={"spark": _ITEM},
        effect_options={"spark": {"options": {"speed": {"type": "float", "default": 1.0}}}},
    )
    overrides = {"hall": {"rule_packs": {"lobby": {"entries": entries}}}} if as_override else None
    return pack_tree.scan_roots(root, setting_overrides=overrides)


def _entry(effect: str, options: object) -> dict[str, object]:
    return {"scene": "hall", "effect": effect, "options": options}


@pytest.mark.parametrize("as_override", [False, True], ids=["scene.json", "override"])
def test_entries_whose_options_match_their_effects_declarations_scan(
    pack_tree, as_override: bool
) -> None:
    entries = [
        _entry("eo.glow", {"label": "a", "color": 5, "level": 3}),
        _entry("scene.spark", {"speed": 2}),
        {"scene": "hall", "effect": "eo.glow", "options": {"label": "b"}},
    ]

    catalog = _scan(pack_tree, entries, as_override=as_override)

    assert catalog.scene_registry.get("hall").settings.get("lobby", "entries") == entries


@pytest.mark.parametrize("as_override", [False, True], ids=["scene.json", "override"])
@pytest.mark.parametrize(
    ("effect", "options", "reason"),
    [
        pytest.param(
            "eo.glow", {"label": "a", "colour": 5}, "'colour' is not declared", id="unknown"
        ),
        pytest.param("eo.glow", {"label": 7}, "'label' is 7, not a str", id="wrong type"),
        pytest.param("eo.glow", {}, "'label' is required", id="missing required"),
        pytest.param("scene.spark", {"spark": 1}, "'spark' is not declared", id="scene-local"),
    ],
)
def test_an_entry_with_a_bad_option_raises_lobby_entry_error(
    pack_tree, as_override: bool, effect: str, options: dict[str, object], reason: str
) -> None:
    entries = [_entry("eo.glow", {"label": "fine"}), _entry(effect, options)]

    with pytest.raises(LobbyEntryError) as excinfo:
        _scan(pack_tree, entries, as_override=as_override)

    error = excinfo.value
    assert (error.scene, error.index, error.effect) == ("hall", 1, effect)
    assert reason in str(error)
    assert isinstance(error, PackScanError)


@pytest.mark.parametrize(
    ("entry", "effect"),
    [
        pytest.param("eo.glow", None, id="not an object"),
        pytest.param({"scene": "hall"}, None, id="no effect"),
        pytest.param(_entry("eo.glow", [1]), "eo.glow", id="options not an object"),
        pytest.param(_entry("eo.dim", {}), "eo.dim", id="unknown effect"),
        pytest.param(_entry("other.glow", {}), "other.glow", id="undeclared pack"),
        pytest.param(_entry("scene.dim", {}), "scene.dim", id="unknown scene-local effect"),
    ],
)
def test_a_malformed_entry_raises_lobby_entry_error(pack_tree, entry: object, effect) -> None:
    with pytest.raises(LobbyEntryError) as excinfo:
        _scan(pack_tree, [entry])

    assert (excinfo.value.index, excinfo.value.effect) == (0, effect)
