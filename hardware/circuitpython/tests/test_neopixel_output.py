"""Tests for NeoPixelEffectOutput — scope-segment NeoPixel strip routing.

Covers the degenerate single-segment-covering-[0, count] shape plus offset
routing, where a segment starting past 0 lands at strip[start + j] and one
scope's write leaves another scope's segment on the same strip untouched.
Uses in-memory fake strips to verify routing; no neopixel hardware import needed.
"""

from __future__ import annotations

import pytest

from effects.effect import PixelBuffer
from hardware.circuitpython.tests.conftest import fake_strip


def _make_output(scope_key: str = "personal", count: int = 5):
    """Build a NeoPixelEffectOutput with a mock strip (single full-strip segment)."""
    from hardware.circuitpython.neopixel_output import NeoPixelEffectOutput

    strip = fake_strip(count)
    scope_pixels = {scope_key: range(0, count)}
    output = NeoPixelEffectOutput(strip, scope_pixels)
    return output, strip


def test_scopes_contains_the_configured_scope_key() -> None:
    output, _ = _make_output(scope_key="personal")
    assert len(output.scopes) == 1
    assert output.scopes[0].keys[0] == "personal"


def test_scope_is_a_leaf_with_one_routing_key() -> None:
    output, _ = _make_output()
    assert len(output.scopes[0].keys) == 1


def test_an_empty_scope_pixels_mapping_is_rejected_with_an_error_naming_it() -> None:
    from hardware.circuitpython.neopixel_output import NeoPixelEffectOutput

    with pytest.raises(ValueError, match="scope_pixels"):
        NeoPixelEffectOutput(fake_strip(5), {})


def test_min_resolution_equals_strip_count() -> None:
    output, _ = _make_output(count=10)
    assert output.min_resolution == 10


def test_create_buffer_returns_pixel_buffer_sized_to_strip_count() -> None:
    output, _ = _make_output(count=8)
    buf = output.create_buffer("personal")
    assert len(buf) == 8


def test_update_pixels_writes_the_single_buffer_verbatim() -> None:
    output, strip = _make_output(count=2)

    buf = PixelBuffer(2)
    buf[0] = 0xAAAAAA
    buf[1] = 0xBBBBBB

    output.update_pixels("personal", buf)

    assert strip == [0xAAAAAA, 0xBBBBBB]


def test_update_pixels_routes_a_non_zero_start_segment_to_offset_indices() -> None:
    from hardware.circuitpython.neopixel_output import NeoPixelEffectOutput

    strip = fake_strip(5, fill=0x777777)
    output = NeoPixelEffectOutput(strip, {"personal": range(2, 5)})

    buf = PixelBuffer(3)
    buf[0] = 0xFF0000
    buf[1] = 0x00FF00
    buf[2] = 0x0000FF

    output.update_pixels("personal", buf)

    assert strip == [0x777777, 0x777777, 0xFF0000, 0x00FF00, 0x0000FF]


def test_update_pixels_on_one_scope_leaves_another_scope_segment_untouched() -> None:
    from hardware.circuitpython.neopixel_output import NeoPixelEffectOutput

    strip = fake_strip(5, fill=0x777777)
    output = NeoPixelEffectOutput(strip, {"personal": range(0, 2), "directional": range(2, 5)})

    buf = PixelBuffer(2)
    buf[0] = 0xAAAAAA
    buf[1] = 0xBBBBBB

    output.update_pixels("personal", buf)

    assert strip[2:] == [0x777777] * 3


def test_clear_pixels_writes_zeros_to_strip() -> None:
    output, strip = _make_output(count=3)
    strip[:] = [0x777777] * 3

    output.clear_pixels("personal")

    assert strip == [0, 0, 0]


def test_flush_calls_show_on_its_strip() -> None:
    output, strip = _make_output()

    output.flush()

    assert strip.shows == 1
