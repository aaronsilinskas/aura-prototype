"""Static guard: pack code never reaches a ``PixelBuffer``'s raw list (ADR-0019).

``PixelBuffer.raw`` is an internal seam for engine code: the merge and the pixel
outputs. Pack code keeps ``PixelBuffer``'s item methods, so the seam can change
without breaking a pack. This guard parses every pack module outside ``tests/``
directories and fails on any ``.raw`` attribute, naming each file and line.
"""

from __future__ import annotations

import ast
from pathlib import Path

_PACKS_ROOT = Path(__file__).resolve().parents[1]


def raw_attribute_lines(source: str) -> list[int]:
    """Line numbers of every ``.raw`` attribute access in *source*."""
    return sorted(
        node.lineno
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Attribute) and node.attr == "raw"
    )


def test_flags_a_raw_list_read_with_its_line() -> None:
    source = "def render(buffer):\n    pixels = buffer.raw\n"

    assert raw_attribute_lines(source) == [2]


def test_passes_item_access_through_the_public_methods() -> None:
    source = "def render(buffer):\n    buffer[0] = buffer[1]\n"

    assert raw_attribute_lines(source) == []


def test_no_pack_module_reaches_a_pixel_buffers_raw_list() -> None:
    offenders = []
    for path in sorted(_PACKS_ROOT.rglob("*.py")):
        if "tests" in path.relative_to(_PACKS_ROOT).parts:
            continue
        for line in raw_attribute_lines(path.read_text()):
            offenders.append(f"{path.relative_to(_PACKS_ROOT.parent)}:{line}")

    assert offenders == []
