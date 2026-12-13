"""Every Effect item renders the same frames as when ``frame_hashes.json`` was recorded.

A change that should change speed and not looks leaves every hash as it is.
Re-record with ``uv run python -m packs.tests.frame_hashes`` only for an
intended change in what an effect shows.
"""

from __future__ import annotations

import json

import pytest

from packs.tests.frame_hashes import (
    BASELINE,
    Case,
    all_cases,
    frame_hash,
    item_cases,
    merge_cases,
    scan,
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


@pytest.mark.parametrize("case", merge_cases(0.5), ids=_case_id)
def test_two_effects_merged_with_one_dimmed_render_their_recorded_frames(case):
    _assert_recorded_frames(case)
