"""Run a scene's rules against a real ``EffectManager``, reading frames from recorded strips.

The effect controls seam: rules issue and change effects as on a device, and a
test reads the running effects' receipts from the scene's state and the
pixels from ``RecordingPixels``.
"""

from __future__ import annotations

from engine.effects.admin import SceneView
from engine.effects.manager import EffectManager
from engine.namespace import ActiveSceneNamespace
from engine.state import GameState, SceneControls, SceneRun
from engine.tests.helpers import SpyNetworkControls
from hardware.simulated.simulated_parts import RecordingPixels
from packs.tests.frame_hashes import scan

TYPE_CHECKING = False

if TYPE_CHECKING:
    from collections.abc import Sequence

    from engine.engine import GameRule

STRIP_PIXELS = 10
"""Pixels on each recorded scope key."""


class SceneAtTheControls:
    """*scene*'s *rules* in a ``SceneRun``, drawing to one recorded strip per scope key."""

    def __init__(self, scene: str, rules: Sequence[GameRule], scope_keys: Sequence[str]) -> None:
        catalog = scan()
        scene_config = catalog.scene_registry.get(scene)
        self.strip = RecordingPixels({key: range(STRIP_PIXELS) for key in scope_keys})
        self.controls = EffectManager(
            ActiveSceneNamespace(catalog.effect_registry, catalog.pack_sounds), [self.strip]
        )
        self.controls.enter_boot_scene(
            SceneView(
                scene_config.local_effect_registry,
                scene_config.local_sound_map,
                frozenset(catalog.effect_registry.names()),
            )
        )
        self.state = GameState(
            self.controls,
            SceneControls(),
            network_controls=SpyNetworkControls(),
            settings=scene_config.settings,
        )
        self.run = SceneRun(self.state, rules)

    def frame(self, scope_key: str) -> list[int]:
        """The latest frame drawn on *scope_key*."""
        return self.strip.frames[scope_key]
