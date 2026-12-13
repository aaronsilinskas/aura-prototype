"""Every Effect item renders the same frames as when ``frame_hashes.json`` was recorded.

A change that should change speed and not looks leaves every hash as it is.
Re-record with ``uv run python -m packs.tests.frame_hashes`` only for an
intended change in what an effect shows.
"""

from __future__ import annotations

import json

import pytest

from engine.effects.merge import AdditiveMerge, SplitMerge
from packs.tests.frame_hashes import (
    BASELINE,
    Case,
    all_cases,
    frame_hash,
    frames,
    item_cases,
    merge_cases,
    scan,
    two_key_cases,
)

_CATALOG = scan()
_RECORDED: dict[str, str] = json.loads(BASELINE.read_text())


def _case_id(case: Case) -> str:
    return case.id


def _assert_recorded_frames(case: Case) -> None:
    assert frame_hash(_CATALOG, case) == _RECORDED.get(case.id), (
        f"{case.id}: the frames differ from the recorded ones"
    )


def test_every_case_has_a_recorded_hash_and_no_recorded_hash_is_stale():
    assert sorted(map(_case_id, all_cases(_CATALOG))) == sorted(_RECORDED)


@pytest.mark.parametrize("case", item_cases(_CATALOG), ids=_case_id)
def test_each_effect_item_alone_renders_its_recorded_frames(case):
    _assert_recorded_frames(case)


@pytest.mark.parametrize("case", merge_cases(1.0), ids=_case_id)
def test_two_effects_merged_at_full_brightness_render_their_recorded_frames(case):
    _assert_recorded_frames(case)


@pytest.mark.parametrize("case", two_key_cases(_CATALOG), ids=_case_id)
def test_each_elements_item_rendered_at_two_counts_in_one_frame_renders_its_recorded_frames(
    case,
):
    _assert_recorded_frames(case)


class _FloatSplit(SplitMerge):
    """The split merge as it scaled before the integer path: ``int(channel * brightness)``."""

    def merge(self, buffers, receipts):
        dest = buffers[0]
        offset = 0
        for buf, receipt in zip(buffers, receipts):
            for i in range(len(buf)):
                dest[offset + i] = _float_scaled(buf[i], receipt.brightness)
            offset += len(buf)
        dest.resize(dest.capacity)
        return dest


class _FloatAdditive(AdditiveMerge):
    """The additive merge as it scaled before the integer path."""

    def merge(self, buffers, receipts):
        dest = buffers[0]
        for i in range(len(dest)):
            dest[i] = _float_scaled(dest[i], receipts[0].brightness)
        for buf, receipt in zip(buffers[1:], receipts[1:]):
            for i in range(len(dest)):
                total = 0
                for shift in (16, 8, 0):
                    channel = ((dest[i] >> shift) & 255) + int(
                        ((buf[i] >> shift) & 255) * receipt.brightness
                    )
                    total |= min(255, channel) << shift
                dest[i] = total
        return dest


def _float_scaled(color: int, brightness: float) -> int:
    r = int(((color >> 16) & 255) * brightness)
    g = int(((color >> 8) & 255) * brightness)
    b = int((color & 255) * brightness)
    return (r << 16) | (g << 8) | b


_FLOAT_MERGES = {"split": _FloatSplit(), "additive": _FloatAdditive()}

_DIMMED = 0.3
"""A brightness the integer path can't scale exactly, unlike 0.5."""


@pytest.mark.parametrize("case", merge_cases(_DIMMED), ids=_case_id)
def test_two_effects_merged_with_one_dimmed_stay_within_one_step_per_channel_of_float_scaling(
    case,
):
    rendered = frames(_CATALOG, case)
    float_rendered = frames(_CATALOG, case, _FLOAT_MERGES[case.merge])

    for frame, float_frame in zip(rendered, float_rendered, strict=True):
        for color, float_color in zip(frame, float_frame, strict=True):
            for shift in (16, 8, 0):
                step = ((color >> shift) & 255) - ((float_color >> shift) & 255)
                assert abs(step) <= 1, f"{case.id}: a channel is {step} steps from float scaling"
