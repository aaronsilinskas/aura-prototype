"""The check of a rule's **Effect options** against an effect's declaration (ADR-0018)."""

from __future__ import annotations

__all__ = ["LEVEL", "RESERVED_FIELDS", "EffectOptionError", "LiveOptions", "check_options"]

from effects.level import EFFECT_TOP_LEVEL
from engine.settings import OptionDeclaration

TYPE_CHECKING = False

if TYPE_CHECKING:
    from typing import Final

    from effects.effect import EffectPixels

LEVEL: Final = "level"
"""The **Effect Level** option, which the engine reserves: every effect accepts it undeclared."""

_LEVEL_DECLARATION: Final = OptionDeclaration(
    "int", 1, required=False, minimum=1, maximum=EFFECT_TOP_LEVEL
)

RESERVED_FIELDS: Final = ("brightness", "loudness")
"""Keys an options dict may carry that set the receipt's fields, not Effect options."""


class EffectOptionError(ValueError):
    """An Effect option is undeclared, of the wrong type, required and missing, or not live.

    *effect_name* is qualified and *option* names the option. *declared* lists
    the options the effect accepts, ``level`` included; from ``set_option``,
    only its live ones.
    """

    def __init__(
        self,
        effect_name: str,
        option: str,
        problem: str,
        declared: tuple[str, ...],
        live: bool = False,
    ) -> None:
        self.effect_name = effect_name
        self.option = option
        self.declared = declared
        if not live:
            listed = "it declares " + ", ".join(declared)
        elif declared:
            listed = "its live options are " + ", ".join(declared)
        else:
            listed = "it has no live options"
        super().__init__(f"Effect '{effect_name}' option '{option}' {problem} ({listed})")


class LiveOptions:
    """A running effect's live **Effect options**, which its receipt's ``set_option`` sets.

    Checks a value against its declaration, as ``check_options`` does at
    build, then hands it to *target*, the effect's pixels.
    """

    __slots__ = ("_declarations", "_effect_name", "_live", "_target")

    def __init__(
        self,
        effect_name: str,
        declarations: dict[str, OptionDeclaration],
        target: EffectPixels | None,
    ) -> None:
        self._effect_name = effect_name
        self._declarations = declarations
        self._live = tuple(sorted(n for n, d in declarations.items() if d.live))
        self._target = target

    def check(self, name: str, value: object) -> object:
        """Return *value* for live option *name*, coerced and clamped to its range.

        Raises:
            EffectOptionError: *name* is not a live option, or *value* is of
                the wrong type; the error lists the live options.
        """
        declaration = self._declarations.get(name)
        if declaration is None or not declaration.live:
            problem = "is not declared" if declaration is None and name != LEVEL else "is not live"
            raise EffectOptionError(self._effect_name, name, problem, self._live, live=True)
        if not _accepts(declaration, value):
            raise EffectOptionError(
                self._effect_name,
                name,
                f"is {value!r}, not a {declaration.type_name}",
                self._live,
                live=True,
            )
        return declaration.clamp(declaration.coerce(value))

    def set(self, name: str, checked: object) -> None:
        """Set live option *name* on the running effect to *checked*, which ``check`` returned."""
        target = self._target
        if target is not None:
            target.set_option(name, checked)


def check_options(
    effect_name: str,
    declarations: dict[str, OptionDeclaration],
    options: dict[str, object],
) -> dict[str, object]:
    """Return a copy of *options* checked against *declarations*, clamped and with defaults filled.

    ``level`` is checked against the engine's own declaration, and the
    ``RESERVED_FIELDS`` pass through unchecked.

    Raises:
        EffectOptionError: an option is undeclared or of the wrong type, or a
            required one is missing.
    """
    checked = dict(options)
    _check_one(effect_name, LEVEL, _LEVEL_DECLARATION, checked, declarations)
    for name in options:
        if name == LEVEL or name in RESERVED_FIELDS:
            continue
        declaration = declarations.get(name)
        if declaration is None:
            raise EffectOptionError(effect_name, name, "is not declared", _names(declarations))
        _check_one(effect_name, name, declaration, checked, declarations)
    for name, declaration in declarations.items():
        if name not in checked:
            _check_one(effect_name, name, declaration, checked, declarations)
    return checked


def _check_one(
    effect_name: str,
    name: str,
    declaration: OptionDeclaration,
    checked: dict[str, object],
    declarations: dict[str, OptionDeclaration],
) -> None:
    """Check, coerce and clamp *checked*'s *name* in place, or fill its default."""
    if name not in checked:
        if declaration.required:
            raise EffectOptionError(
                effect_name, name, "is required and was not set", _names(declarations)
            )
        checked[name] = declaration.coerce(declaration.default)
        return
    value = checked[name]
    if not _accepts(declaration, value):
        raise EffectOptionError(
            effect_name,
            name,
            f"is {value!r}, not a {declaration.type_name}",
            _names(declarations),
        )
    checked[name] = declaration.clamp(declaration.coerce(value))


def _accepts(declaration: OptionDeclaration, value: object) -> bool:
    """Whether *value* has the declared type and, a float, is not NaN, which no range clamps."""
    return declaration.accepts(value) and value == value


def _names(declarations: dict[str, OptionDeclaration]) -> tuple[str, ...]:
    names = [LEVEL]
    names.extend(declarations)
    return tuple(sorted(names))
