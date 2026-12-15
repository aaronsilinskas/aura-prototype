"""Pack catalog — one scan of every pack root into the registries callers use."""

from __future__ import annotations

__all__ = [
    "DuplicateNameError",
    "EffectOptionDeclarationError",
    "IncompatiblePackError",
    "LobbyEntryError",
    "MalformedManifestError",
    "MalformedSceneError",
    "MalformedVersionError",
    "MissingRootError",
    "OverrideOfUndeclaredPackError",
    "PackCatalog",
    "PackScanError",
    "ReservedNameError",
    "ReservedOptionError",
    "SceneDeclarationError",
    "SettingOverrideError",
    "SettingOverrides",
    "UnknownDeclaredPackError",
    "read_manifest_declarations",
    "scan_pack_roots",
]

import json
import os
import sys

import engine._path as _path
from engine.capabilities import UnknownCapabilityError, unknown_capabilities
from engine.effect_options import LEVEL, EffectOptionError, check_options
from engine.packs import PackRegistry, _PackEntry, scan_item_names
from engine.scan_error import PackScanError
from engine.scene import PackReference, Scene, SceneLocalRegistry, SceneRegistry
from engine.settings import (
    SCENE_NAMESPACE,
    OptionDeclaration,
    SettingDeclaration,
    Settings,
    SettingValueError,
    parse_declarations,
    parse_option_declaration,
    resolve_settings,
)
from engine.version import Version

TYPE_CHECKING = False

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from typing import Any, TypeAlias

_REQUIRED_SCENE_KEYS = ("version", "effect_packs", "rule_packs")

_SCENE_KEYS = _REQUIRED_SCENE_KEYS + ("settings", "ir_codec", "requires", "effects")

# The keys a scene.json pack reference may hold; only a Rule pack's may hold "settings".
_PACK_REFERENCE_KEYS = ("name", "version", "settings")

# The attribute each kind's items export, in packs and scenes alike.
_EXPORT_ATTR = {"effects": "BUILD", "rules": "RULE"}

# The Rule pack whose Setting lists effects with options, checked at scan (ADR-0018).
_LOBBY_PACK = "lobby"
_LOBBY_ENTRIES = "entries"

# The keys an Effect pack's manifest may give one item under its ``effects`` section.
_EFFECT_ITEM_KEYS = ("options",)

# The Pack manifest each kind's packs carry; a folder without one is not a pack.
_MANIFEST_NAME = {"effects": "effects.json", "rules": "rules.json"}

_SOUND_EXTENSIONS = (".wav",)

SettingOverrides: TypeAlias = "dict[str, dict[str, dict]]"
"""Setting overrides given to the scan, per scene, shaped as ``scan_pack_roots`` describes."""

# What one scene's ``setting_overrides`` may hold, mirroring ``scene.json``.
_OVERRIDE_KEYS = ("settings", "rule_packs")


class MissingRootError(PackScanError):
    def __init__(self, root: str) -> None:
        self.root = root
        super().__init__(f"Pack root '{root}' does not exist")


class DuplicateNameError(PackScanError):
    """A pack, scene or root folder name was found at two paths.

    Two roots with one folder name would share an import prefix; a pack or
    scene under two roots would let one silently override the other.
    """

    def __init__(self, name: str, first_path: str, second_path: str) -> None:
        self.name = name
        self.first_path = first_path
        self.second_path = second_path
        super().__init__(f"Name '{name}' found at both '{first_path}' and '{second_path}'")


class ReservedNameError(PackScanError):
    def __init__(self, path: str) -> None:
        self.path = path
        super().__init__(
            f"'scene' is a reserved name and cannot be used as a pack name (found at '{path}')"
        )


class MalformedVersionError(PackScanError):
    def __init__(self, path: str, value: object) -> None:
        self.path = path
        self.value = value
        super().__init__(f"Malformed version {value!r} in '{path}'; expected 'MAJOR.MINOR'")


class MalformedManifestError(PackScanError):
    def __init__(self, path: str, reason: str) -> None:
        self.path = path
        self.reason = reason
        super().__init__(f"Malformed pack manifest '{path}': {reason}")


class EffectOptionDeclarationError(PackScanError):
    """An Effect pack's manifest declares an **Effect option** badly (ADR-0018).

    *effect* is the item's bare name, *option* the declared option's name.
    """

    def __init__(self, path: str, effect: str, option: str, reason: str) -> None:
        self.path = path
        self.effect = effect
        self.option = option
        self.reason = reason
        super().__init__(
            f"Effect '{effect}' in '{path}' declares option '{option}' badly: {reason}"
        )


class ReservedOptionError(EffectOptionDeclarationError):
    """An Effect pack's manifest declares ``level``, which the engine reserves."""

    def __init__(self, path: str, effect: str, option: str) -> None:
        super().__init__(
            path, effect, option, "the engine reserves it, and every effect accepts it undeclared"
        )


class MalformedSceneError(PackScanError):
    def __init__(self, scene: str, path: str, reason: str) -> None:
        self.scene = scene
        self.path = path
        self.reason = reason
        super().__init__(f"Scene '{scene}' has a malformed '{path}': {reason}")


class SceneDeclarationError(PackScanError):
    def __init__(self, scene: str, pack: str, message: str) -> None:
        self.scene = scene
        self.pack = pack
        super().__init__(message)


class UnknownDeclaredPackError(SceneDeclarationError):
    def __init__(self, scene: str, pack: str, kind: str) -> None:
        self.kind = kind
        super().__init__(
            scene, pack, f"Scene '{scene}' declares {kind} pack '{pack}', which is not installed"
        )


class IncompatiblePackError(SceneDeclarationError):
    """A scene requires a pack version the installed one does not satisfy.

    Compatibility rule: ADR-0017.
    """

    def __init__(self, scene: str, pack: str, installed: Version, required: Version) -> None:
        self.installed = installed
        self.required = required
        super().__init__(
            scene,
            pack,
            f"Scene '{scene}' requires pack '{pack}' {required}, but {installed} is installed",
        )


class OverrideOfUndeclaredPackError(SceneDeclarationError):
    def __init__(self, scene: str, pack: str) -> None:
        super().__init__(
            scene,
            pack,
            f"Setting overrides for scene '{scene}' name Rule pack '{pack}', "
            + "which the scene does not declare",
        )


class SettingOverrideError(SceneDeclarationError):
    def __init__(self, scene: str, pack: str, setting: str, reason: str) -> None:
        self.setting = setting
        self.reason = reason
        super().__init__(
            scene, pack, f"Scene '{scene}' cannot resolve {pack} Setting '{setting}': {reason}"
        )


class LobbyEntryError(SceneDeclarationError):
    """An entry of the ``lobby`` Rule pack's ``entries`` Setting, as a scene resolves it, is bad.

    *index* is the entry's place in the list; *effect* the qualified effect
    it names, or ``None`` if it names none. Its options are checked against
    that effect's declared **Effect options** as ``set_effect`` would check
    them, so a bad entry fails at boot, not when the lobby shows it.
    """

    def __init__(self, scene: str, index: int, effect: str | None, reason: str) -> None:
        self.index = index
        self.effect = effect
        self.reason = reason
        super().__init__(
            scene, _LOBBY_PACK, f"Scene '{scene}' lobby entry {index} ({effect}): {reason}"
        )


class _SceneScan:
    """What the scan holds for one scene until it can build the ``Scene``.

    ``fields`` are the ``Scene`` keyword arguments read from ``scene.json``
    and the scene folder; the scan adds Settings and Required capabilities
    once Rule packs are known. ``source_path``, ``declarations`` and
    ``requires`` are scan-only and never reach the record.
    """

    __slots__ = ("declarations", "fields", "requires", "source_path")

    def __init__(
        self,
        fields: dict[str, Any],
        source_path: str,
        declarations: dict[str, SettingDeclaration],
        requires: frozenset[str],
    ) -> None:
        self.fields = fields
        self.source_path = source_path
        self.declarations = declarations
        self.requires = requires


class PackCatalog:
    """Everything installed under a device's pack roots, as found by ``scan_pack_roots``."""

    __slots__ = ("_effect_registry", "_pack_sounds", "_rule_registry", "_scene_registry")

    def __init__(
        self,
        effect_registry: PackRegistry,
        rule_registry: PackRegistry,
        scene_registry: SceneRegistry,
        pack_sounds: dict[str, str],
    ) -> None:
        self._effect_registry = effect_registry
        self._rule_registry = rule_registry
        self._scene_registry = scene_registry
        self._pack_sounds = pack_sounds

    @property
    def effect_registry(self) -> PackRegistry:
        """Effect packs; items export ``BUILD``."""
        return self._effect_registry

    @property
    def rule_registry(self) -> PackRegistry:
        """Rule packs; items export ``RULE``."""
        return self._rule_registry

    @property
    def scene_registry(self) -> SceneRegistry:
        """Scenes, each with its local effects, local rules and local sound map."""
        return self._scene_registry

    @property
    def pack_sounds(self) -> dict[str, str]:
        """A copy of the effect packs' sounds: ``<pack>.<stem>`` → WAV path."""
        return dict(self._pack_sounds)


def scan_pack_roots(
    roots: list[str],
    setting_overrides: SettingOverrides | None = None,
) -> PackCatalog:
    """Scan the pack *roots*, in order, into one ``PackCatalog``.

    Every scene's ``effect_packs`` and ``rule_packs`` are checked against the
    scanned packs, and its Settings resolved, before the catalog is returned.
    A Setting resolves to its declared default, then the scene's override in
    its pack reference, then *setting_overrides*.

    *setting_overrides* mirrors ``scene.json`` per scene, keyed by pack name::

        {scene: {"settings": {name: value},
                 "rule_packs": {pack: {name: value}}}}

    Every key is optional. It is checked like the scene's own overrides; it is
    how the Simulated device and tests boot shortened scenes.

    Raises:
        PackScanError: the first problem found on disk or in
            *setting_overrides* (see its subclasses).
        ValueError: *setting_overrides* names a scene that was not scanned,
            or a scene's overrides are not shaped as above.
    """
    overrides = setting_overrides or {}
    effect_packs: list[_PackEntry] = []
    rule_packs: list[_PackEntry] = []
    scenes: dict[str, _SceneScan] = {}
    root_paths: dict[str, str] = {}
    for given_root in roots:
        root = _path.normpath(given_root).rstrip("/")
        if not _path.isdir(root):
            raise MissingRootError(given_root)
        root_name = root.split("/")[-1]
        if root_name in root_paths:
            raise DuplicateNameError(root_name, root_paths[root_name], root)
        root_paths[root_name] = root
        _scan_packs(root, root_name, "effects", effect_packs)
        _scan_packs(root, root_name, "rules", rule_packs)
        _scan_scenes(root, root_name, scenes)
    _check_override_scenes(overrides, scenes)
    _check_declarations(scenes, effect_packs, rule_packs)
    built = _build_scenes(scenes, rule_packs, overrides)
    _check_lobby_entries(built, effect_packs)
    for root_name, root in root_paths.items():
        _add_import_parent(root[: -len(root_name)])
    return PackCatalog(
        PackRegistry._from_packs(_EXPORT_ATTR["effects"], effect_packs),
        PackRegistry._from_packs(_EXPORT_ATTR["rules"], rule_packs),
        SceneRegistry(built),
        _pack_sounds(effect_packs),
    )


def _check_override_scenes(overrides: SettingOverrides, scenes: dict[str, _SceneScan]) -> None:
    for scene in overrides:
        if scene not in scenes:
            raise ValueError(
                f"setting override names unknown scene {scene!r}; "
                + f"known scenes: {', '.join(sorted(scenes))}"
            )


def _build_scenes(
    scenes: dict[str, _SceneScan],
    rule_packs: list[_PackEntry],
    setting_overrides: SettingOverrides,
) -> dict[str, Scene]:
    rule_declarations = {entry.name: entry.declarations for entry in rule_packs}
    pack_requires = {entry.name: entry.requires for entry in rule_packs}
    return {
        scene: Scene(
            **entry.fields,
            settings=_resolve_settings(scene, entry, rule_declarations, setting_overrides),
            required_capabilities=_combine_required_capabilities(entry, pack_requires),
        )
        for scene, entry in scenes.items()
    }


def _resolve_settings(
    scene: str,
    entry: _SceneScan,
    rule_declarations: dict[str, dict[str, SettingDeclaration]],
    setting_overrides: SettingOverrides,
) -> Settings:
    own, rules = _read_setting_overrides(scene, setting_overrides.get(scene, {}))
    values = {
        SCENE_NAMESPACE: _resolve_namespace(scene, SCENE_NAMESPACE, entry.declarations, [own])
    }
    values.update(_resolve_rule_packs(scene, entry.fields["rule_packs"], rule_declarations, rules))
    return Settings(values)


def _read_setting_overrides(scene: str, given: object) -> tuple[dict[str, object], dict[str, dict]]:
    if not isinstance(given, dict):
        raise ValueError(f"setting overrides for scene {scene!r} are not a dict")
    for key in given:
        if key not in _OVERRIDE_KEYS:
            raise ValueError(f"setting overrides for scene {scene!r} have unknown key {key!r}")
    own = given.get("settings", {})
    if not isinstance(own, dict):
        raise ValueError(f"setting overrides 'settings' for scene {scene!r} are not a dict")
    rules = given.get("rule_packs", {})
    if not isinstance(rules, dict):
        raise ValueError(f"setting overrides 'rule_packs' for scene {scene!r} are not a dict")
    for pack, values in rules.items():
        if not isinstance(values, dict):
            raise ValueError(
                f"setting overrides for rule_packs {pack!r} of scene {scene!r} are not a dict"
            )
    return own, rules


def _resolve_rule_packs(
    scene: str,
    references: Sequence[PackReference],
    declarations: dict[str, dict[str, SettingDeclaration]],
    given: dict[str, dict],
) -> dict[str, dict[str, object]]:
    declared = [reference.name for reference in references]
    for pack in given:
        if pack not in declared:
            raise OverrideOfUndeclaredPackError(scene, pack)
    return {
        reference.name: _resolve_namespace(
            scene,
            reference.name,
            declarations[reference.name],
            [reference.settings, given.get(reference.name, {})],
        )
        for reference in references
    }


def _resolve_namespace(
    scene: str,
    namespace: str,
    declarations: dict[str, SettingDeclaration],
    layers: list[dict[str, object]],
) -> dict[str, object]:
    try:
        return resolve_settings(declarations, layers)
    except SettingValueError as exc:
        raise SettingOverrideError(scene, namespace, exc.setting, exc.reason) from exc


def _check_declarations(
    scenes: dict[str, _SceneScan],
    effect_packs: list[_PackEntry],
    rule_packs: list[_PackEntry],
) -> None:
    installed_effects = {entry.name: entry.version for entry in effect_packs}
    installed_rules = {entry.name: entry.version for entry in rule_packs}
    for scene, entry in scenes.items():
        _check_kind(scene, "effect", entry.fields["effect_packs"], installed_effects)
        _check_kind(scene, "rule", entry.fields["rule_packs"], installed_rules)


def _check_kind(
    scene: str,
    kind: str,
    references: Sequence[PackReference],
    installed: dict[str, Version],
) -> None:
    for reference in references:
        pack = reference.name
        if pack not in installed:
            raise UnknownDeclaredPackError(scene, pack, kind)
        if not _is_compatible(installed[pack], reference.version):
            raise IncompatiblePackError(scene, pack, installed[pack], reference.version)


def _check_lobby_entries(built: dict[str, Scene], effect_packs: list[_PackEntry]) -> None:
    """Check the options of every entry in each scene's resolved lobby ``entries`` Setting.

    Raises:
        LobbyEntryError: an entry is not an object naming an effect the
            scene can reach, its options are not an object, or they fail
            that effect's declaration.
    """
    pack_options = {entry.name: entry for entry in effect_packs}
    for scene_name, scene in built.items():
        if not any(reference.name == _LOBBY_PACK for reference in scene.rule_packs):
            continue
        entries = scene.settings.get(_LOBBY_PACK, _LOBBY_ENTRIES)
        if not isinstance(entries, list):
            continue
        for index, entry in enumerate(entries):
            _check_lobby_entry(scene_name, scene, pack_options, index, entry)


def _check_lobby_entry(
    scene_name: str,
    scene: Scene,
    packs: dict[str, _PackEntry],
    index: int,
    entry: object,
) -> None:
    if not isinstance(entry, dict):
        raise LobbyEntryError(scene_name, index, None, f"{entry!r} is not an object")
    effect = entry.get("effect")
    if not isinstance(effect, str):
        raise LobbyEntryError(scene_name, index, None, "names no effect")
    options = entry.get("options", {})
    if not isinstance(options, dict):
        raise LobbyEntryError(scene_name, index, effect, "'options' is not an object")
    declarations = _entry_declarations(scene_name, scene, packs, index, effect)
    try:
        check_options(effect, declarations, options)
    except EffectOptionError as exc:
        raise LobbyEntryError(scene_name, index, effect, str(exc)) from exc


def _entry_declarations(
    scene_name: str, scene: Scene, packs: dict[str, _PackEntry], index: int, effect: str
) -> dict[str, OptionDeclaration]:
    """Return the declarations of *effect*, which the lobby *scene* must be able to reach."""
    pack, _, item = effect.partition(".")
    if pack == SCENE_NAMESPACE:
        local = scene.local_effect_registry
        if item in local.items():
            return local.option_declarations(item)
    elif (
        any(reference.name == pack for reference in scene.effect_packs)
        and item in packs[pack].item_names
    ):
        return packs[pack].effect_options.get(item, {})
    raise LobbyEntryError(scene_name, index, effect, "names an effect the scene cannot reach")


def _combine_required_capabilities(
    entry: _SceneScan, pack_requires: dict[str, frozenset[str]]
) -> frozenset[str]:
    required = set(entry.requires)
    for reference in entry.fields["rule_packs"]:
        required.update(pack_requires[reference.name])
    return frozenset(required)


def _is_compatible(installed: Version, required: Version) -> bool:
    return installed.major == required.major and installed.minor >= required.minor


def _add_import_parent(parent: str) -> None:
    # A root's parent directory is what makes ``<root name>.<kind>...`` importable.
    # A bare relative root ("packs") has parent "", the current directory.
    if parent != "/":
        parent = parent.rstrip("/")
    if parent not in sys.path:
        sys.path.append(parent)


def _pack_sounds(effect_packs: list[_PackEntry]) -> dict[str, str]:
    sounds: dict[str, str] = {}
    for entry in effect_packs:
        for stem, path in _scan_sounds(_path.join(entry.source_path, "sounds")).items():
            sounds[entry.name + "." + stem] = path
    return sounds


def _scan_sounds(sound_dir: str) -> dict[str, str]:
    return _path.scan_stems(sound_dir, _SOUND_EXTENSIONS)


def _scan_packs(root: str, root_name: str, kind: str, packs: list[_PackEntry]) -> None:
    kind_dir = _path.join(root, kind)
    if not _path.isdir(kind_dir):
        return
    for name in os.listdir(kind_dir):
        pack_dir = _path.join(kind_dir, name)
        manifest_path = _path.join(pack_dir, _MANIFEST_NAME[kind])
        if not _path.isfile(manifest_path):
            continue
        if name == SCENE_NAMESPACE:
            raise ReservedNameError(pack_dir)
        for entry in packs:
            if entry.name == name:
                raise DuplicateNameError(name, entry.source_path, pack_dir)
        manifest = _read_manifest(manifest_path)
        item_names = scan_item_names(pack_dir)
        if kind == "effects":
            _reject_effect_manifest_keys(manifest, manifest_path)
            declarations: dict[str, SettingDeclaration] = {}
            requires: frozenset[str] = frozenset()
            effect_options = _read_effect_options(
                manifest, manifest_path, item_names, MalformedManifestError
            )
        else:
            declarations = read_manifest_declarations(manifest, manifest_path)
            requires = _read_requires(manifest, manifest_path, MalformedManifestError)
            effect_options = {}
        version = _parse_version(manifest.get("version"), manifest_path)
        packs.append(
            _PackEntry(
                name=name,
                version=version,
                module_prefix=root_name + "." + kind + "." + name,
                item_names=item_names,
                source_path=pack_dir,
                declarations=declarations,
                requires=requires,
                effect_options=effect_options,
            )
        )


def _reject_effect_manifest_keys(manifest: dict, path: str) -> None:
    """Raise if the effect pack *manifest* read from *path* has a key only Rule packs may have.

    An effect pack is tuned per use through ``options``, so it declares no
    Settings and lists no Capabilities.
    """
    if "requires" in manifest:
        raise MalformedManifestError(path, "an effect pack cannot list 'requires'")
    if "settings" in manifest:
        raise MalformedManifestError(path, "an effect pack cannot declare 'settings'")


def _read_effect_options(
    data: dict,
    path: str,
    item_names: set[str],
    malformed: Callable[[str, str], PackScanError],
) -> dict[str, dict[str, OptionDeclaration]]:
    """Return each item's Effect option declarations from the ``effects`` section of *data*.

    *data* is an Effect pack's manifest or a scene's ``scene.json``, read from
    *path*, and *item_names* its effects. An item the section leaves out
    declares no options. ``malformed(path, reason)`` builds the error for a
    badly shaped section.

    Raises:
        PackScanError: from *malformed*: the section, or an item's entry in
            it, is not shaped ``{item: {"options": {name: declaration}}}``, or
            names no item.
        EffectOptionDeclarationError: a declaration is malformed.
        ReservedOptionError: an item declares ``level``.
    """
    section = data.get("effects", {})
    if not isinstance(section, dict):
        raise malformed(path, "'effects' is not an object")
    effect_options: dict[str, dict[str, OptionDeclaration]] = {}
    for effect, entry in section.items():
        if effect not in item_names:
            raise malformed(path, f"'effects' names {effect!r}, which is not one of its effects")
        if not isinstance(entry, dict):
            raise malformed(path, f"'effects' entry {effect!r} is not an object")
        for key in entry:
            if key not in _EFFECT_ITEM_KEYS:
                raise malformed(path, f"'effects' entry {effect!r} has unknown key {key!r}")
        options = entry.get("options", {})
        if not isinstance(options, dict):
            raise malformed(path, f"'effects' entry {effect!r} 'options' is not an object")
        effect_options[effect] = _read_option_declarations(path, effect, options)
    return effect_options


def _read_option_declarations(
    path: str, effect: str, options: dict
) -> dict[str, OptionDeclaration]:
    declarations: dict[str, OptionDeclaration] = {}
    for option, raw in options.items():
        if option == LEVEL:
            raise ReservedOptionError(path, effect, option)
        try:
            declarations[option] = parse_option_declaration(option, raw)
        except ValueError as exc:
            raise EffectOptionDeclarationError(path, effect, option, str(exc)) from exc
    return declarations


def _scan_scenes(
    root: str,
    root_name: str,
    scenes: dict[str, _SceneScan],
) -> None:
    kind_dir = _path.join(root, "scenes")
    if not _path.isdir(kind_dir):
        return
    for name in os.listdir(kind_dir):
        scene_dir = _path.join(kind_dir, name)
        scene_json = _path.join(scene_dir, "scene.json")
        if not _path.isfile(scene_json):
            continue
        if name in scenes:
            raise DuplicateNameError(name, scenes[name].source_path, scene_dir)
        data = _read_scene_json(name, scene_json)
        scene_prefix = root_name + ".scenes." + name
        scenes[name] = _SceneScan(
            fields={
                "version": _parse_version(data["version"], scene_json),
                "effect_packs": _read_pack_references(name, scene_json, data, "effect_packs"),
                "rule_packs": _read_pack_references(name, scene_json, data, "rule_packs"),
                "ir_codec": _read_ir_codec(name, scene_json, data),
                "local_rule_registry": _scan_local_items(scene_dir, scene_prefix, "rules"),
                "local_effect_registry": _scan_local_effects(
                    name, scene_json, data, scene_dir, scene_prefix
                ),
                "local_sound_map": _scan_sounds(_path.join(scene_dir, "sounds")),
            },
            source_path=scene_dir,
            declarations=_read_scene_declarations(name, scene_json, data),
            requires=_read_scene_requires(name, scene_json, data),
        )


def _read_manifest(path: str) -> dict:
    with open(path) as fh:
        try:
            data = json.load(fh)
        except ValueError as exc:
            raise MalformedManifestError(path, f"invalid JSON ({exc})") from exc
    if not isinstance(data, dict):
        raise MalformedManifestError(path, "top level is not a JSON object")
    return data


def read_manifest_declarations(manifest: dict, path: str) -> dict[str, SettingDeclaration]:
    """Return the Setting declarations in the Pack *manifest* read from *path*.

    Raises:
        MalformedManifestError: its ``settings`` section is malformed.
    """
    try:
        return parse_declarations(manifest.get("settings", {}))
    except ValueError as exc:
        raise MalformedManifestError(path, str(exc)) from exc


def _read_requires(
    data: dict, path: str, malformed: Callable[[str, str], PackScanError]
) -> frozenset[str]:
    """Return the Capabilities in *data*'s optional ``requires`` list, read from *path*.

    ``malformed(path, reason)`` builds the error for a ``requires`` that is not a list.
    """
    names = data.get("requires", [])
    if not isinstance(names, list):
        raise malformed(path, "'requires' is not a list")
    unknown = unknown_capabilities(names)
    if unknown:
        raise UnknownCapabilityError(path, unknown[0])
    return frozenset(names)


def _read_scene_requires(scene: str, path: str, data: dict) -> frozenset[str]:
    return _read_requires(data, path, lambda path, reason: MalformedSceneError(scene, path, reason))


def _read_scene_json(scene: str, path: str) -> dict:
    with open(path) as fh:
        try:
            data = json.load(fh)
        except ValueError as exc:
            raise MalformedSceneError(scene, path, f"invalid JSON ({exc})") from exc
    if not isinstance(data, dict):
        raise MalformedSceneError(scene, path, "top level is not a JSON object")
    for key in _REQUIRED_SCENE_KEYS:
        if key not in data:
            raise MalformedSceneError(scene, path, f"missing required key '{key}'")
    for key in data:
        if key not in _SCENE_KEYS:
            raise MalformedSceneError(scene, path, f"unknown key {key!r}")
    return data


def _read_scene_declarations(scene: str, path: str, data: dict) -> dict[str, SettingDeclaration]:
    try:
        return parse_declarations(data.get("settings", {}))
    except ValueError as exc:
        raise MalformedSceneError(scene, path, str(exc)) from exc


def _read_pack_references(scene: str, path: str, data: dict, key: str) -> list[PackReference]:
    entries = data[key]
    if not isinstance(entries, list):
        raise MalformedSceneError(scene, path, f"'{key}' is not a list")
    references: list[PackReference] = []
    for entry in entries:
        reference = _read_pack_reference(scene, path, key, entry)
        for earlier in references:
            if earlier.name == reference.name:
                raise MalformedSceneError(
                    scene, path, f"'{key}' declares pack '{reference.name}' twice"
                )
        references.append(reference)
    return references


def _read_pack_reference(scene: str, path: str, key: str, entry: object) -> PackReference:
    if not isinstance(entry, dict):
        raise MalformedSceneError(scene, path, f"'{key}' entry {entry!r} is not an object")
    name = entry.get("name")
    if not isinstance(name, str):
        raise MalformedSceneError(scene, path, f"'{key}' entry {entry!r} has no string 'name'")
    if key == "effect_packs" and "settings" in entry:
        raise MalformedSceneError(
            scene, path, f"effect pack '{name}' cannot be given Setting overrides"
        )
    for field in entry:
        if field not in _PACK_REFERENCE_KEYS:
            raise MalformedSceneError(scene, path, f"'{key}' entry has unknown key {field!r}")
    if "version" not in entry:
        raise MalformedSceneError(scene, path, f"'{key}' entry for '{name}' has no 'version'")
    settings = entry.get("settings", {})
    if not isinstance(settings, dict):
        raise MalformedSceneError(
            scene, path, f"'{key}' entry for '{name}' has 'settings' that is not an object"
        )
    return PackReference(name, _parse_version(entry["version"], path), settings)


def _read_ir_codec(scene: str, path: str, data: dict) -> str:
    if "ir_codec" not in data:
        return "aura"
    ir_codec = data["ir_codec"]
    if not isinstance(ir_codec, str) or not ir_codec.strip():
        raise MalformedSceneError(scene, path, f"ir_codec {ir_codec!r} is not a non-empty string")
    return ir_codec


def _parse_version(value: object, path: str) -> Version:
    try:
        return Version.parse(value)
    except ValueError as exc:
        raise MalformedVersionError(path, value) from exc


def _scan_local_items(scene_dir: str, scene_prefix: str, kind: str) -> SceneLocalRegistry:
    item_dir = _path.join(scene_dir, kind)
    if not _path.isdir(item_dir):
        return SceneLocalRegistry()
    return SceneLocalRegistry._from_items(
        _EXPORT_ATTR[kind], scan_item_names(item_dir), scene_prefix + "." + kind
    )


def _scan_local_effects(
    scene: str, path: str, data: dict, scene_dir: str, scene_prefix: str
) -> SceneLocalRegistry:
    """Return the scene's local effects, with the Effect options its ``scene.json`` declares."""
    item_dir = _path.join(scene_dir, "effects")
    item_names = scan_item_names(item_dir) if _path.isdir(item_dir) else set()
    effect_options = _read_effect_options(
        data, path, item_names, lambda path, reason: MalformedSceneError(scene, path, reason)
    )
    if not item_names:
        return SceneLocalRegistry()
    return SceneLocalRegistry._from_items(
        _EXPORT_ATTR["effects"], item_names, scene_prefix + ".effects", effect_options
    )
