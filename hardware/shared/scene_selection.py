"""The flash side of scene selection: ``aura-boot.json``'s ``default_scene`` and Scene deploy token.

The card side, the Persisted scene record, is ``hardware.shared.persisted_scene``.
"""

from __future__ import annotations

TYPE_CHECKING = False

if TYPE_CHECKING:
    from typing import Final

__all__ = [
    "DEFAULT_SCENE_KEY",
    "SCENE_DEPLOY_TOKEN_KEY",
    "non_empty_string_or_none",
    "with_scene_deploy",
]

DEFAULT_SCENE_KEY: Final = "default_scene"
SCENE_DEPLOY_TOKEN_KEY: Final = "scene_deploy_token"


def non_empty_string_or_none(value: object) -> str | None:
    """Return *value* unchanged when it is a non-empty string, else None.

    A present-but-wrong-typed or empty-string value is treated the same as
    an absent one, never as its own error case.
    """
    return value if isinstance(value, str) and value else None


def with_scene_deploy(boot_values: dict, scene: str, token: str) -> dict:
    """Return a copy of *boot_values* deploying *scene* under the Scene deploy token *token*.

    Every other boot value is kept. The caller supplies *token*, fresh per
    deploy, so nothing on the device needs a random source.
    """
    written = dict(boot_values)
    written[DEFAULT_SCENE_KEY] = scene
    written[SCENE_DEPLOY_TOKEN_KEY] = token
    return written
