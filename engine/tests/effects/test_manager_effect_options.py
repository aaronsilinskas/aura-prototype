"""``set_effect`` and ``add_effect`` check a rule's Effect options against the declaration.

Driven like a rule, through the effect controls, against Effect packs and a
scene laid out on disk with ``pack_tree``. What the builder received is read
from ``CapturingEffectBuilder``; what keeps running, from the receipts and the
frames the output receives.
"""

from __future__ import annotations

import pytest

from effects.effect import EffectConfig
from engine.effect_options import EffectOptionError, WrapperOptionError
from engine.effects.admin import SceneView
from engine.effects.builder import EffectBuilder
from engine.effects.manager import EffectManager
from engine.namespace import ActiveSceneNamespace
from engine.pack_catalog import PackCatalog
from engine.state import Scope
from engine.tests.effects.helpers import CapturingEffectBuilder, SpyEffectOutput
from engine.timer import Timer

_CAPTURING = (
    "from engine.tests.effects.helpers import CapturingEffectBuilder\n"
    + "BUILD = CapturingEffectBuilder()\n"
)

_GLOW_OPTIONS = {
    "color": {"type": "int", "default": 0xFFFFFF},
    "speed": {"type": "float", "default": 0.5, "min": 0.0, "max": 1.0},
    "label": {"type": "str"},
}

_GLOW_DECLARES = ("color", "label", "level", "speed")


def _wrapper(fixed: dict[str, object]) -> str:
    return (
        "from engine.effects.builder import ComposedEffectBuilder\n"
        + f"BUILD = ComposedEffectBuilder('eo.glow', options={fixed!r})\n"
    )


def _catalog(pack_tree) -> PackCatalog:
    """Pack ``eo`` (``glow`` declares options, ``plain`` none); scene ``game`` likewise.

    Scene ``game``'s ``flash`` declares ``speed``; its ``spark`` declares none.
    Its ``glow_*`` items are wrappers over ``eo.glow``.
    """
    root = pack_tree.root("eo_card")
    pack_tree.effect_pack(
        root,
        "eo",
        items={"glow": _CAPTURING, "plain": _CAPTURING},
        effects={"glow": {"options": _GLOW_OPTIONS}},
    )
    pack_tree.scene(
        root,
        "game",
        effects={
            "flash": _CAPTURING,
            "spark": _CAPTURING,
            "glow_fixed": _wrapper({"label": "fixed", "speed": 0.75}),
            "glow_typo": _wrapper({"label": "fixed", "colour": 0xFF0000}),
            "glow_wrong_type": _wrapper({"label": 7}),
            "glow_too_fast": _wrapper({"label": "fixed", "speed": 2.0}),
            "glow_unlabelled": _wrapper({}),
            "glow_exposing": _wrapper({"label": "fixed"}),
        },
        effect_options={
            "flash": {"options": {"speed": _GLOW_OPTIONS["speed"]}},
            "glow_exposing": {"options": {"color": _GLOW_OPTIONS["color"]}},
        },
    )
    return pack_tree.scan_roots(root)


def _manager(catalog: PackCatalog, output: SpyEffectOutput) -> EffectManager:
    manager = EffectManager(ActiveSceneNamespace(catalog.effect_registry, {}), [output])
    scene = catalog.scene_registry.get("game")
    manager.enter_boot_scene(
        SceneView(scene.local_effect_registry, {}, frozenset(catalog.effect_registry.names()))
    )
    return manager


@pytest.fixture
def catalog(pack_tree) -> PackCatalog:
    return _catalog(pack_tree)


@pytest.fixture
def output() -> SpyEffectOutput:
    return SpyEffectOutput(min_resolution=4, scopes=[Scope.PERSONAL])


@pytest.fixture
def manager(catalog: PackCatalog, output: SpyEffectOutput) -> EffectManager:
    return _manager(catalog, output)


def _built_config(catalog: PackCatalog, item: str) -> EffectConfig:
    return _config_of(catalog.effect_registry.get("eo", item, EffectBuilder))


def _config_of(builder: object) -> EffectConfig:
    assert isinstance(builder, CapturingEffectBuilder)
    assert builder.last_config is not None
    return builder.last_config


_BAD_OPTIONS = [
    pytest.param({"label": "a", "colour": 0xFF0000}, "colour", id="unknown key"),
    pytest.param({"label": "a", "speed": "fast"}, "speed", id="wrong type"),
    pytest.param({"label": "a", "color": True}, "color", id="bool for an int"),
    pytest.param({"label": "a", "speed": float("nan")}, "speed", id="nan for a float"),
    pytest.param({"color": 0xFF0000}, "label", id="missing required option"),
    pytest.param({"label": "a", "level": 2.5}, "level", id="wrong type for level"),
]


@pytest.mark.parametrize(("options", "option"), _BAD_OPTIONS)
def test_bad_options_raise_effect_option_error_naming_the_effect_option_and_declared_options(
    manager: EffectManager, options: dict[str, object], option: str
) -> None:
    with pytest.raises(EffectOptionError) as excinfo:
        manager.set_effect(Scope.PERSONAL, "eo.glow", options)

    error = excinfo.value
    assert (error.effect_name, error.option, error.declared) == ("eo.glow", option, _GLOW_DECLARES)
    assert isinstance(error, ValueError)


@pytest.mark.parametrize("start", ["set_effect", "add_effect"])
@pytest.mark.parametrize(("options", "option"), _BAD_OPTIONS)
def test_bad_options_leave_the_effects_already_in_scope_running(
    manager: EffectManager,
    output: SpyEffectOutput,
    start: str,
    options: dict[str, object],
    option: str,
) -> None:
    running = manager.set_effect(Scope.PERSONAL, "eo.plain", {})

    with pytest.raises(EffectOptionError):
        getattr(manager, start)(Scope.PERSONAL, "eo.glow", options)
    manager.update(Timer())

    assert not running.is_stopped()
    assert [key for key, _ in output.update_pixels_calls] == ["personal"]
    assert output.clear_pixels_calls == []


def test_the_builder_receives_declared_defaults_for_options_not_passed(
    manager: EffectManager, catalog: PackCatalog
) -> None:
    manager.set_effect(Scope.PERSONAL, "eo.glow", {"label": "a"})

    config = _built_config(catalog, "glow")
    assert [config.get_option(name) for name in ("label", "color", "speed", "level")] == [
        "a",
        0xFFFFFF,
        0.5,
        1,
    ]


@pytest.mark.parametrize(("given", "built"), [(1.5, 1.0), (-0.25, 0.0), (1, 1.0)])
def test_an_out_of_range_value_is_clamped_and_coerced_at_build(
    manager: EffectManager, catalog: PackCatalog, given: object, built: float
) -> None:
    manager.set_effect(Scope.PERSONAL, "eo.glow", {"label": "a", "speed": given})

    speed = _built_config(catalog, "glow").get_option("speed")
    assert speed == built
    assert isinstance(speed, float)


@pytest.mark.parametrize(("given", "built"), [(None, 1), (7, 7), (0, 1), (11, 10)])
def test_every_effect_accepts_level_undeclared_clamped_to_one_through_ten(
    manager: EffectManager, catalog: PackCatalog, given: int | None, built: int
) -> None:
    options: dict[str, object] = {} if given is None else {"level": given}

    manager.add_effect(Scope.PERSONAL, "eo.plain", options)

    assert _built_config(catalog, "plain").get_option("level") == built


def test_an_item_with_no_declaration_rejects_any_option_but_level(manager: EffectManager) -> None:
    with pytest.raises(EffectOptionError) as excinfo:
        manager.set_effect(Scope.PERSONAL, "eo.plain", {"color": 0xFF0000})

    assert excinfo.value.declared == ("level",)


def test_brightness_and_loudness_pass_as_receipt_fields_not_options(
    manager: EffectManager,
) -> None:
    receipt = manager.set_effect(
        Scope.PERSONAL, "eo.glow", {"label": "a", "brightness": 0.5, "loudness": 0.25}
    )

    assert (receipt.brightness, receipt.loudness) == (0.5, 0.25)


def test_the_callers_options_dict_is_left_unchanged(manager: EffectManager) -> None:
    options: dict[str, object] = {"label": "a", "speed": 3}

    manager.set_effect(Scope.PERSONAL, "eo.glow", options)

    assert options == {"label": "a", "speed": 3}


def _local_config(catalog: PackCatalog, item: str) -> EffectConfig:
    local = catalog.scene_registry.get("game").local_effect_registry
    return _config_of(local.get(item, EffectBuilder))


def test_a_scene_local_effect_is_checked_against_its_scene_json_declaration(
    manager: EffectManager,
) -> None:
    with pytest.raises(EffectOptionError) as excinfo:
        manager.set_effect(Scope.PERSONAL, "scene.flash", {"anything": "goes"})

    assert (excinfo.value.effect_name, excinfo.value.option) == ("scene.flash", "anything")
    assert excinfo.value.declared == ("level", "speed")


@pytest.mark.parametrize(("given", "built"), [(None, 0.5), (3, 1.0), (-1.0, 0.0)])
def test_a_scene_local_option_is_clamped_and_filled_from_its_declaration(
    manager: EffectManager, catalog: PackCatalog, given: float | None, built: float
) -> None:
    options: dict[str, object] = {} if given is None else {"speed": given}

    manager.set_effect(Scope.PERSONAL, "scene.flash", options)

    assert _local_config(catalog, "flash").get_option("speed") == built


def test_a_scene_local_effect_with_no_declaration_rejects_any_option_but_level(
    manager: EffectManager, catalog: PackCatalog
) -> None:
    manager.set_effect(Scope.PERSONAL, "scene.spark", {"level": 4})

    with pytest.raises(EffectOptionError) as excinfo:
        manager.set_effect(Scope.PERSONAL, "scene.spark", {"color": 0xFF0000})

    assert excinfo.value.declared == ("level",)
    assert _local_config(catalog, "spark").get_option("level") == 4


def test_a_wrapper_builds_its_base_from_its_fixed_options_and_the_bases_defaults(
    manager: EffectManager, catalog: PackCatalog
) -> None:
    manager.set_effect(Scope.PERSONAL, "scene.glow_fixed", {"level": 3})

    config = _built_config(catalog, "glow")
    assert [config.get_option(name) for name in ("label", "speed", "color", "level")] == [
        "fixed",
        0.75,
        0xFFFFFF,
        3,
    ]


@pytest.mark.parametrize(
    ("wrapper", "option"),
    [
        pytest.param("glow_typo", "colour", id="unknown key"),
        pytest.param("glow_wrong_type", "label", id="wrong type"),
        pytest.param("glow_too_fast", "speed", id="out of range, not clamped"),
        pytest.param("glow_unlabelled", "label", id="required option not fixed"),
        pytest.param("glow_exposing", "color", id="the wrapper declares a base option"),
    ],
)
def test_a_wrapper_whose_options_clash_with_its_base_fails_its_first_set_effect_naming_both(
    manager: EffectManager, wrapper: str, option: str
) -> None:
    running = manager.set_effect(Scope.PERSONAL, "eo.plain", {})

    with pytest.raises(WrapperOptionError) as excinfo:
        manager.set_effect(Scope.PERSONAL, "scene." + wrapper, {})

    error = excinfo.value
    assert (error.wrapper, error.effect_name, error.option) == (
        "scene." + wrapper,
        "eo.glow",
        option,
    )
    assert "scene." + wrapper in str(error)
    assert not running.is_stopped()


def test_a_wrapper_rejects_an_option_of_its_base_it_does_not_expose(
    manager: EffectManager,
) -> None:
    with pytest.raises(EffectOptionError) as excinfo:
        manager.set_effect(Scope.PERSONAL, "scene.glow_fixed", {"speed": 0.5})

    assert excinfo.value.effect_name == "scene.glow_fixed"
