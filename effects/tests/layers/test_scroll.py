import pytest

from effects.layers.scroll import PhaseScroll, ScrollOffset


def test_scroll_offset_is_zero_before_first_update() -> None:
    scroll = ScrollOffset(speed=1.0)

    assert scroll.offset == 0.0


def test_scroll_offset_moves_by_speed_times_elapsed() -> None:
    scroll = ScrollOffset(speed=1.0)
    scroll.update(0.25)

    assert scroll.offset == pytest.approx(0.25)


def test_scroll_offset_accumulates_offset_across_multiple_updates() -> None:
    scroll = ScrollOffset(speed=1.0)
    scroll.update(0.1)
    scroll.update(0.1)
    scroll.update(0.1)

    assert scroll.offset == pytest.approx(0.3)


def test_scroll_offset_offset_wraps_when_it_exceeds_one() -> None:
    scroll = ScrollOffset(speed=1.0)
    scroll.update(1.5)  # offset = 1.5 % 1.0 = 0.5

    assert scroll.offset == pytest.approx(0.5)


def test_phase_scroll_offset_is_in_unit_range_before_update() -> None:
    scroll = PhaseScroll(speed=0.5, min_phase=0.1, max_phase=0.2)

    assert 0.0 <= scroll.offset < 1.0


def test_phase_scroll_offset_stays_in_unit_range_across_updates() -> None:
    scroll = PhaseScroll(speed=0.5, min_phase=0.05, max_phase=0.1)
    for _ in range(20):
        scroll.update(0.016)
        assert 0.0 <= scroll.offset < 1.0, f"offset {scroll.offset} out of range"
