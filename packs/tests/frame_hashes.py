"""Hash the frames every Effect item renders, driven through the effect controls like a rule.

Each case starts one Effect item (or, for a merge case, two sharing a scope)
by name on an ``EffectManager`` over the real ``packs/`` tree, on one scope key
or, for a two-key case, on a small and a large one. It ticks the effects with
seeded ``random`` and a fixed run of mixed frame times, and hashes every frame
the Simulated device's ``RecordingPixels`` holds.

Run as a module to record the hashes into ``frame_hashes.json``::

    uv run python -m packs.tests.frame_hashes
"""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass
from pathlib import Path

from engine.effects.admin import SceneView
from engine.effects.manager import EffectManager
from engine.effects.merge import ADDITIVE, SPLIT
from engine.namespace import ActiveSceneNamespace
from engine.pack_catalog import PackCatalog, scan_pack_roots
from engine.state import MergeStrategy, Scope, ScopeValue
from engine.timer import Timer
from hardware.simulated.simulated_parts import RecordingPixels

PACKS_ROOT = Path(__file__).resolve().parents[1]
BASELINE = Path(__file__).with_name("frame_hashes.json")

COUNTS = (24, 60, 250)
LEVELS = (1, 5, 10)
FRAMES = 300

LEVELED_PACKS = frozenset({"elements"})
"""The Effect packs whose items read ``level``; every other item runs at one level only."""

ITEM_OPTIONS: dict[str, dict[str, object]] = {
    "basic.progress": {"progress": 0.6, "color": 0x3366CC},
    "scene.reload": {"duration": 3.0},
    "scene.warning_pulse": {"pulse_duration": 1.0},
    "scene.warning_sting": {"pulse_duration": 1.0},
}
"""Options for items whose defaults render nothing worth pinning, or that take a required one."""

MERGE_PAIRS = (("elements.fire", "elements.lightning"), ("elements.time", "elements.dark"))
MERGE_LEVEL = 5
MERGES: dict[str, MergeStrategy] = {"split": SPLIT, "additive": ADDITIVE}

TWO_KEY_COUNTS = (24, 250)
"""A small and a large scope key, so one renderer renders two counts in each frame."""
TWO_KEY_LEVEL = 5

_SCOPES = {
    1: Scope.PERSONAL,
    2: ScopeValue("two_keys", [Scope.PERSONAL, Scope.DIRECTIONAL]),
}
"""The scope a case starts its effects on, by how many scope keys it renders."""


def frame_time(frame: int) -> float:
    """The *frame*-th tick's elapsed seconds: mostly 60 fps, with a long frame every 7th."""
    return 0.05 if frame % 7 == 0 else 1 / 60


@dataclass(frozen=True)
class Started:
    """One effect a case starts: its qualified name, options, and runtime brightness."""

    name: str
    options: dict[str, object]
    brightness: float = 1.0


@dataclass(frozen=True)
class Case:
    """One frame sequence to hash: the effects that share the scope, and how they merge."""

    id: str
    scene: str | None
    """The scene whose local effects the case starts; ``None`` for Effect pack items."""
    counts: tuple[int, ...]
    """Each scope key's pixel count; the effects render to every key in each frame."""
    started: tuple[Started, ...]
    merge: str = "split"


def scan() -> PackCatalog:
    """The real ``packs/`` tree, scanned the way the device scans its flash root."""
    return scan_pack_roots([str(PACKS_ROOT)])


def _options(name: str, level: int | None) -> dict[str, object]:
    options = dict(ITEM_OPTIONS.get(name, {}))
    if level is not None:
        options["level"] = level
    return options


def _item_cases(name: str, scene: str | None, levels: tuple[int | None, ...]) -> list[Case]:
    cases = []
    for count in COUNTS:
        for level in levels:
            where = "" if scene is None else f" ({scene})"
            at_level = "" if level is None else f" L{level}"
            started = (Started(name, _options(name, level)),)
            cases.append(Case(f"{name}{where} {count}px{at_level} alone", scene, (count,), started))
    return cases


def item_cases(catalog: PackCatalog) -> list[Case]:
    """One case per Effect item, pixel count and, for items that read ``level``, Effect Level."""
    cases = []
    registry = catalog.effect_registry
    for pack in sorted(registry.names()):
        levels: tuple[int | None, ...] = LEVELS if pack in LEVELED_PACKS else (None,)
        for item in sorted(registry.items(pack)):
            cases += _item_cases(f"{pack}.{item}", None, levels)
    scenes = catalog.scene_registry
    for scene in sorted(scenes.names()):
        for item in sorted(scenes.get(scene).local_effect_registry.items()):
            cases += _item_cases(f"scene.{item}", scene, (None,))
    return cases


def merge_cases(second_brightness: float) -> list[Case]:
    """Two effects sharing a scope under each merge, the second at *second_brightness*."""
    dim = "" if second_brightness == 1.0 else f" second at {second_brightness}"
    cases = []
    for merge in MERGES:
        for first, second in MERGE_PAIRS:
            for count in COUNTS:
                cases.append(
                    Case(
                        f"{first} + {second} {count}px L{MERGE_LEVEL} {merge}{dim}",
                        None,
                        (count,),
                        (
                            Started(first, _options(first, MERGE_LEVEL)),
                            Started(second, _options(second, MERGE_LEVEL), second_brightness),
                        ),
                        merge,
                    )
                )
    return cases


def two_key_cases(catalog: PackCatalog) -> list[Case]:
    """One case per ``elements`` item, rendered to a small and a large scope key in each frame."""
    small, large = TWO_KEY_COUNTS
    cases = []
    for item in sorted(catalog.effect_registry.items("elements")):
        name = f"elements.{item}"
        started = (Started(name, _options(name, TWO_KEY_LEVEL)),)
        case_id = f"{name} {small}px and {large}px L{TWO_KEY_LEVEL} two keys"
        cases.append(Case(case_id, None, TWO_KEY_COUNTS, started))
    return cases


def _scene_view(catalog: PackCatalog, scene: str | None) -> SceneView:
    effect_packs = frozenset(catalog.effect_registry.names())
    if scene is None:
        return SceneView(None, {}, effect_packs)
    found = catalog.scene_registry.get(scene)
    return SceneView(found.local_effect_registry, found.local_sound_map, effect_packs)


def frames(catalog: PackCatalog, case: Case, merge: MergeStrategy | None = None) -> list[list[int]]:
    """Every frame *case* renders, in order, merged by *merge* in place of the case's own."""
    scope = _SCOPES[len(case.counts)]
    segments = {key: range(count) for key, count in zip(scope.keys, case.counts, strict=True)}
    strip = RecordingPixels(segments)
    controls = EffectManager(
        namespace=ActiveSceneNamespace(catalog.effect_registry, catalog.pack_sounds),
        outputs=[strip],
    )
    controls.enter_boot_scene(_scene_view(catalog, case.scene))
    controls.set_merge_strategy(scope, merge or MERGES[case.merge])
    random.seed(case.id)
    for started in case.started:
        receipt = controls.add_effect(scope, started.name, started.options)
        receipt.brightness = started.brightness
    timer = Timer()
    rendered = []
    for frame in range(FRAMES):
        timer.elapsed = frame_time(frame)
        timer.total += timer.elapsed
        controls.update(timer)
        rendered.append([color for key in segments for color in strip.frames[key]])
    return rendered


def frame_hash(catalog: PackCatalog, case: Case) -> str:
    """The SHA-256 of every frame *case* renders, in order."""
    digest = hashlib.sha256()
    for frame in frames(catalog, case):
        digest.update(repr(frame).encode())
    return digest.hexdigest()


def all_cases(catalog: PackCatalog) -> list[Case]:
    return item_cases(catalog) + merge_cases(1.0) + two_key_cases(catalog)


def record() -> None:
    """Write every case's hash to ``frame_hashes.json``."""
    catalog = scan()
    hashes = {case.id: frame_hash(catalog, case) for case in all_cases(catalog)}
    BASELINE.write_text(json.dumps(hashes, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    record()
