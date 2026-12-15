"""Settings — the resolved, read-only start-up values a scene and its packs declare."""

from __future__ import annotations

TYPE_CHECKING = False

if TYPE_CHECKING:
    from typing import Final

__all__ = [
    "SCENE_NAMESPACE",
    "OptionDeclaration",
    "SettingDeclaration",
    "SettingValueError",
    "Settings",
    "UnknownSettingError",
    "parse_declarations",
    "parse_option_declaration",
    "resolve_settings",
]

SCENE_NAMESPACE: Final = "scene"
"""The namespace of a scene's own Settings; no pack may take the name."""


class UnknownSettingError(LookupError):
    def __init__(self, namespace: str, name: str) -> None:
        self.namespace = namespace
        self.name = name
        super().__init__(f"No Setting '{name}' is declared in namespace '{namespace}'")


class Settings:
    """One scene's resolved Settings, read by namespace and name.

    The namespace is ``scene`` for the scene's own Settings, or a pack's
    folder name for that pack's. Built once by the ``PackCatalog`` scan; there
    is no write path.
    """

    __slots__ = ("_values",)

    def __init__(self, values: dict[str, dict[str, object]] | None = None) -> None:
        self._values = {namespace: dict(names) for namespace, names in (values or {}).items()}

    def get(self, namespace: str, name: str) -> object:
        """Return Setting *name* of *namespace*.

        Raises:
            UnknownSettingError: *namespace* declares no Setting *name*.
        """
        names = self._values.get(namespace)
        if names is None or name not in names:
            raise UnknownSettingError(namespace, name)
        return _copy_value(names[name])

    # The typed reads below let a Scene Config take each Setting as its field
    # type, with no cast. A TypeError means the code asks for the wrong type.

    def get_int(self, namespace: str, name: str) -> int:
        """Return ``int`` Setting *name* of *namespace*.

        Raises:
            UnknownSettingError: *namespace* declares no Setting *name*.
            TypeError: the Setting is not an ``int``.
        """
        value = self.get(namespace, name)
        if isinstance(value, bool) or not isinstance(value, int):
            raise _wrong_type(namespace, name, value, "int")
        return value

    def get_float(self, namespace: str, name: str) -> float:
        """Return ``float`` Setting *name* of *namespace*; an ``int`` reads as a float.

        Raises:
            UnknownSettingError: *namespace* declares no Setting *name*.
            TypeError: the Setting is not a ``float``.
        """
        value = self.get(namespace, name)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise _wrong_type(namespace, name, value, "float")
        return float(value)

    def get_bool(self, namespace: str, name: str) -> bool:
        """Return ``bool`` Setting *name* of *namespace*.

        Raises:
            UnknownSettingError: *namespace* declares no Setting *name*.
            TypeError: the Setting is not a ``bool``.
        """
        value = self.get(namespace, name)
        if not isinstance(value, bool):
            raise _wrong_type(namespace, name, value, "bool")
        return value

    def get_str(self, namespace: str, name: str) -> str:
        """Return ``str`` Setting *name* of *namespace*.

        Raises:
            UnknownSettingError: *namespace* declares no Setting *name*.
            TypeError: the Setting is not a ``str``.
        """
        value = self.get(namespace, name)
        if not isinstance(value, str):
            raise _wrong_type(namespace, name, value, "str")
        return value

    def get_list(self, namespace: str, name: str) -> list[object]:
        """Return a copy of ``list`` Setting *name* of *namespace*.

        Raises:
            UnknownSettingError: *namespace* declares no Setting *name*.
            TypeError: the Setting is not a ``list``.
        """
        value = self.get(namespace, name)
        if not isinstance(value, list):
            raise _wrong_type(namespace, name, value, "list")
        return value


def _copy_value(value: object) -> object:
    """Return *value*, with any list or object in it copied, so a reader can't change a Setting."""
    if isinstance(value, list):
        return [_copy_value(item) for item in value]
    if isinstance(value, dict):
        return {key: _copy_value(item) for key, item in value.items()}
    return value


def _wrong_type(namespace: str, name: str, value: object, type_name: str) -> TypeError:
    return TypeError(f"Setting '{namespace}.{name}' is {value!r}, not a {type_name}")


# A ``list`` is checked at the top level only; its items are the pack's to check.
_TYPES = ("int", "float", "bool", "str", "list")

_DECLARATION_KEYS = ("type", "default", "description")

# An Effect option's declaration is a Setting's plus a range and the live flag (ADR-0018).
_OPTION_KEYS = _DECLARATION_KEYS + ("min", "max", "live")

_RANGED_TYPES = ("int", "float")


class SettingDeclaration:
    """One declared Setting: its type and its default, or none when *required*."""

    __slots__ = ("default", "required", "type_name")

    def __init__(self, type_name: str, default: object = None, required: bool = True) -> None:
        self.type_name = type_name
        self.default = default
        self.required = required

    def accepts(self, value: object) -> bool:
        """Whether *value* has the declared type; an ``int`` is a ``float``, a ``bool`` neither."""
        return _matches(self.type_name, value)

    def coerce(self, value: object) -> object:
        """Return accepted *value* as the declared type: an int as a float, a list copied."""
        return _coerce(self.type_name, value)


class OptionDeclaration(SettingDeclaration):
    """One declared **Effect option**: a Setting declaration plus a range and the live flag.

    *minimum* and *maximum* are ``None`` when unbounded; only an ``int`` or
    ``float`` option has them.
    """

    __slots__ = ("live", "maximum", "minimum")

    def __init__(
        self,
        type_name: str,
        default: object = None,
        required: bool = True,
        minimum: float | None = None,
        maximum: float | None = None,
        live: bool = False,
    ) -> None:
        super().__init__(type_name, default, required)
        self.minimum = minimum
        self.maximum = maximum
        self.live = live

    def clamp(self, value: object) -> object:
        """Return *value*, which ``accepts`` and is coerced, clamped to the declared range."""
        minimum = self.minimum
        maximum = self.maximum
        if minimum is not None and value < minimum:  # type: ignore[operator]  # ranged types only
            return minimum
        if maximum is not None and value > maximum:  # type: ignore[operator]  # ranged types only
            return maximum
        return value


class SettingValueError(ValueError):
    def __init__(self, setting: str, reason: str) -> None:
        self.setting = setting
        self.reason = reason
        super().__init__(f"Setting '{setting}': {reason}")


def parse_declarations(section: object) -> dict[str, SettingDeclaration]:
    """Parse a ``settings`` section, ``{name: {"type", "default"?, "description"?}}``.

    A declaration with no ``default`` is required.

    Raises:
        ValueError: the section, or a declaration in it, is malformed; the
            message is the reason, for the caller to wrap with its file.
    """
    if not isinstance(section, dict):
        raise ValueError("'settings' is not an object")
    declarations: dict[str, SettingDeclaration] = {}
    for name, raw in section.items():
        declarations[name] = _parse_declaration("Setting", name, raw, _DECLARATION_KEYS)
    return declarations


def parse_option_declaration(name: str, raw: object) -> OptionDeclaration:
    """Parse one **Effect option** declaration: a Setting's keys plus ``min``, ``max`` and ``live``.

    Raises:
        ValueError: the declaration is malformed: an unknown key or type, a
            range on a type that has none or upside down, a ``live`` that is
            not a bool, or a default of the wrong type or outside the range.
            The message is the reason, for the caller to wrap with its file.
    """
    if not isinstance(raw, dict):
        raise ValueError(f"Effect option '{name}' is not an object")
    base = _parse_declaration("Effect option", name, raw, _OPTION_KEYS)
    minimum = _parse_bound(name, raw, "min", base.type_name)
    maximum = _parse_bound(name, raw, "max", base.type_name)
    if minimum is not None and maximum is not None and minimum > maximum:
        raise ValueError(f"Effect option '{name}' has min {minimum!r} above max {maximum!r}")
    live = raw.get("live", False)
    if not isinstance(live, bool):
        raise ValueError(f"Effect option '{name}' has a live flag {live!r} that is not a bool")
    declaration = OptionDeclaration(
        base.type_name, base.default, base.required, minimum, maximum, live
    )
    if not base.required and declaration.clamp(base.default) != base.default:
        raise ValueError(f"Effect option '{name}' default {base.default!r} is outside its range")
    return declaration


def _parse_bound(name: str, raw: dict, key: str, type_name: str) -> float | None:
    if key not in raw:
        return None
    bound = raw[key]
    if type_name not in _RANGED_TYPES:
        raise ValueError(
            f"Effect option '{name}' has a {key} but its type {type_name!r} has no range"
        )
    if not _matches(type_name, bound):
        raise ValueError(f"Effect option '{name}' {key} {bound!r} is not a {type_name}")
    return _coerce(type_name, bound)  # type: ignore[return-value]  # an int or float, as matched


def _parse_declaration(
    noun: str, name: str, raw: object, keys: tuple[str, ...]
) -> SettingDeclaration:
    if not isinstance(raw, dict):
        raise ValueError(f"{noun} '{name}' is not an object")
    for key in raw:
        if key not in keys:
            raise ValueError(f"{noun} '{name}' has unknown key {key!r}")
    type_name = raw.get("type")
    if type_name not in _TYPES:
        raise ValueError(f"{noun} '{name}' has unknown type {type_name!r}")
    if "description" in raw and not isinstance(raw["description"], str):
        raise ValueError(f"{noun} '{name}' has a description that is not a string")
    if "default" not in raw:
        return SettingDeclaration(type_name)
    default = raw["default"]
    if not _matches(type_name, default):
        raise ValueError(f"{noun} '{name}' default {default!r} is not a {type_name}")
    return SettingDeclaration(type_name, _coerce(type_name, default), required=False)


def resolve_settings(
    declarations: dict[str, SettingDeclaration], overrides: list[dict[str, object]]
) -> dict[str, object]:
    """Resolve every declared Setting: its default, then each of *overrides* in order.

    Raises:
        SettingValueError: an override names an undeclared Setting or gives a
            value of the wrong type, or a required Setting is left unset.
    """
    resolved: dict[str, object] = {}
    for name, declaration in declarations.items():
        if not declaration.required:
            resolved[name] = declaration.default
    for layer in overrides:
        for name, value in layer.items():
            if name not in declarations:
                raise SettingValueError(name, "is not declared")
            declaration = declarations[name]
            if not declaration.accepts(value):
                raise SettingValueError(name, f"{value!r} is not a {declaration.type_name}")
            resolved[name] = declaration.coerce(value)
    for name in declarations:
        if name not in resolved:
            raise SettingValueError(name, "is required and was not set")
    return resolved


def _matches(type_name: str, value: object) -> bool:
    # bool is an int subclass in Python, but never a valid int or float Setting.
    if isinstance(value, bool):
        return type_name == "bool"
    if type_name == "int":
        return isinstance(value, int)
    if type_name == "float":
        return isinstance(value, (int, float))
    if type_name == "str":
        return isinstance(value, str)
    if type_name == "list":
        return isinstance(value, list)
    return False


def _coerce(type_name: str, value: object) -> object:
    if type_name == "float" and isinstance(value, (int, float)):
        return float(value)
    return _copy_value(value)
