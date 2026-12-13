"""The check of a rule's **Effect options** against an effect's declaration (ADR-0018)."""

from __future__ import annotations

__all__ = ["LEVEL", "RESERVED_FIELDS", "EffectOptionError", "check_options"]

from effects.level import EFFECT_TOP_LEVEL
from engine.settings import OptionDeclaration

TYPE_CHECKING = False

if TYPE_CHECKING:
    from typing import Final

LEVEL: Final = "level"
"""The **Effect Level** option, which the engine reserves: every effect accepts it undeclared."""

_LEVEL_DECLARATION: Final = OptionDeclaration(
    "int", 1, required=False, minimum=1, maximum=EFFECT_TOP_LEVEL
)

RESERVED_FIELDS: Final = ("brightness", "loudness")
"""Keys an options dict may carry that set the receipt's fields, not Effect options."""


class EffectOptionError(ValueError):
    """An Effect option is undeclared, of the wrong type, or required and missing.

    *effect_name* is qualified, *option* names the option, and *declared*
    lists the options the effect accepts, ``level`` included.
    """

    def __init__(
        self, effect_name: str, option: str, problem: str, declared: tuple[str, ...]
    ) -> None:
        self.effect_name = effect_name
        self.option = option
        self.declared = declared
        super().__init__(
            f"Effect '{effect_name}' option '{option}' {problem} "
            + f"(it declares {', '.join(declared)})"
        )


def check_options(
    effect_name: str,
    declarations: dict[str, OptionDeclaration] | None,
    options: dict[str, object],
) -> dict[str, object]:
    """Return a copy of *options* checked against *declarations*, clamped and with defaults filled.

    ``level`` is checked against the engine's own declaration, and the
    ``RESERVED_FIELDS`` pass through unchecked. With no *declarations* (a
    Scene-local effect, until scenes declare theirs) only ``level`` is checked.

    Raises:
        EffectOptionError: an option is undeclared or of the wrong type, or a
            required one is missing.
    """
    checked = dict(options)
    _check_one(effect_name, LEVEL, _LEVEL_DECLARATION, checked, declarations)
    if declarations is None:
        return checked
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
    declarations: dict[str, OptionDeclaration] | None,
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
    if not declaration.accepts(value):
        raise EffectOptionError(
            effect_name,
            name,
            f"is {value!r}, not a {declaration.type_name}",
            _names(declarations),
        )
    checked[name] = declaration.clamp(declaration.coerce(value))


def _names(declarations: dict[str, OptionDeclaration] | None) -> tuple[str, ...]:
    names = [LEVEL]
    if declarations is not None:
        names.extend(declarations)
    return tuple(sorted(names))
