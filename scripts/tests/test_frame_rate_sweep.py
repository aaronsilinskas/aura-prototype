"""The frame-rate sweep, run against a fake board that answers each boot from its config."""

import json
from pathlib import Path

import pytest

from scripts.frame_rate_sweep import SweepError, format_report, run_sweep

_CONFIG = """{
  "pixels": [
    {"type": "matrix", "cols": 13, "scope_rows": {"global.main": [0, 9]}},
    {
      "type": "neopixel",
      "pin": "GP16",
      "count": 75,
      "brightness": 0.2,
      "scope_pixels": {"global.buff": [0, 15], "global.main": [15, 75]}
    },
    {"type": "neopixel", "pin": "GP17", "count": 24, "scope_pixels": {"ambient": [0, 24]}}
  ]
}
"""


class FakeBoard:
    """A mounted board: every boot narrates the strip it built, then prints what *answer* gives.

    *answer* takes the strip's count and the boot's number (0 for the first at
    that count) and returns the device lines. A *stale* board builds the
    strip's original 75 pixels whatever the config says.
    """

    def __init__(self, mount: Path, answer, *, stale: bool = False) -> None:
        self.mount = mount
        self._answer = answer
        self._stale = stale
        self.narrates = True
        self.boots: list[int] = []
        self.configs: list[dict] = []
        (mount / "aura-device.json").write_text(_CONFIG)

    def __call__(self) -> list[str]:
        config = json.loads((self.mount / "aura-device.json").read_text())
        count = config["pixels"][1]["count"]
        self.configs.append(config)
        boot = self.boots.count(count)
        self.boots.append(count)
        if not self.narrates:
            return ["soft reboot", "Traceback (most recent call last):", "ValueError: over budget"]
        built = 75 if self._stale else count
        narration = f"[hw] pixels[1] neopixel pin=GP16 count={built} order=GRB ok"
        return ["soft reboot", narration, *self._answer(count, boot)]


def bench_lines(fire: float, dark: float = 30.0, lightning: float = 30.0, time: float = 30.0):
    return [
        f"BENCH fire fps={fire}",
        f"BENCH dark fps={dark}",
        f"BENCH lightning fps={lightning}",
        f"BENCH time fps={time}",
        "BENCH end",
    ]


def steady(count: int, boot: int) -> list[str]:
    return bench_lines(fire=40.0 + boot)


def test_reports_each_effects_mean_and_spread_across_three_boots_at_each_count(tmp_path):
    board = FakeBoard(tmp_path, steady)

    report = format_report(run_sweep(tmp_path, board, counts=(24, 60)))

    assert board.boots == [24, 24, 24, 60, 60, 60]
    assert report.splitlines()[:6] == [
        "| Effect | Pixels | Mean FPS | Spread (min-max) |",
        "|---|---:|---:|---:|",
        "| fire | 24 | 41.0 | 40.0-42.0 |",
        "| fire | 60 | 41.0 | 40.0-42.0 |",
        "| dark | 24 | 30.0 | 30.0-30.0 |",
        "| dark | 60 | 30.0 | 30.0-30.0 |",
    ]


def test_writes_each_count_into_the_first_neopixel_strip_as_one_global_main_segment(tmp_path):
    board = FakeBoard(tmp_path, steady)

    run_sweep(tmp_path, board, counts=(120,), boots=1)

    assert board.configs[0]["pixels"][1] == {
        "type": "neopixel",
        "pin": "GP16",
        "count": 120,
        "brightness": 0.125,
        "scope_pixels": {"global.main": [0, 120]},
    }


def test_a_strip_no_longer_than_the_original_keeps_its_brightness(tmp_path):
    board = FakeBoard(tmp_path, steady)

    run_sweep(tmp_path, board, counts=(24,), boots=1)

    assert board.configs[0]["pixels"][1]["brightness"] == 0.2


def test_names_the_device_error_when_a_boot_never_builds_its_strip(tmp_path):
    board = FakeBoard(tmp_path, steady, stale=True)
    board.narrates = False

    with pytest.raises(SweepError, match="ValueError: over budget"):
        run_sweep(tmp_path, board, counts=(24,))


def test_disables_every_other_pixel_entry_that_shows_global_main(tmp_path):
    board = FakeBoard(tmp_path, steady)

    run_sweep(tmp_path, board, counts=(120,), boots=1)

    pixels = board.configs[0]["pixels"]
    assert (pixels[0].get("enabled"), pixels[2].get("enabled")) == (False, None)


def test_refuses_a_boot_that_built_a_different_pixel_count(tmp_path):
    board = FakeBoard(tmp_path, steady, stale=True)

    with pytest.raises(SweepError, match="built 75 pixels"):
        run_sweep(tmp_path, board, counts=(24,))


def memory_error_at_1000(count: int, boot: int) -> list[str]:
    if count == 1000:
        return ["Traceback (most recent call last):", "MemoryError: "]
    return steady(count, boot)


def test_a_count_whose_boot_raises_memory_error_is_dropped_and_recorded(tmp_path):
    board = FakeBoard(tmp_path, memory_error_at_1000)

    report = format_report(run_sweep(tmp_path, board, counts=(500, 1000)))

    assert report.splitlines()[-2:] == ["Dropped: 1000 px (MemoryError).", "Max: 500 px."]


def test_a_dropped_count_has_no_rows_in_the_table(tmp_path):
    board = FakeBoard(tmp_path, memory_error_at_1000)

    report = format_report(run_sweep(tmp_path, board, counts=(500, 1000)))

    assert "| 1000 |" not in report


def test_a_count_is_booted_no_more_once_it_is_dropped(tmp_path):
    board = FakeBoard(tmp_path, memory_error_at_1000)

    run_sweep(tmp_path, board, counts=(500, 1000))

    assert board.boots == [500, 500, 500, 1000]


def test_a_count_with_any_effect_below_2_fps_is_dropped_and_recorded(tmp_path):
    def answer(count: int, boot: int) -> list[str]:
        return bench_lines(fire=40.0, time=1.9 if count == 1000 else 30.0)

    board = FakeBoard(tmp_path, answer)

    report = format_report(run_sweep(tmp_path, board, counts=(500, 1000)))

    assert report.splitlines()[-2:] == ["Dropped: 1000 px (time at 1.9 FPS).", "Max: 500 px."]


def test_puts_back_the_original_aura_device_json_when_it_finishes(tmp_path):
    board = FakeBoard(tmp_path, steady)

    run_sweep(tmp_path, board, counts=(24, 60), boots=1)

    assert (tmp_path / "aura-device.json").read_text() == _CONFIG


def test_puts_back_the_original_aura_device_json_when_a_boot_ends_without_the_end_marker(
    tmp_path,
):
    board = FakeBoard(tmp_path, lambda count, boot: ["BENCH fire fps=40.0"])

    with pytest.raises(SweepError, match="24 px"):
        run_sweep(tmp_path, board, counts=(24,))

    assert (tmp_path / "aura-device.json").read_text() == _CONFIG


def test_a_failed_sweep_carries_what_it_measured_before_the_failure(tmp_path):
    def answer(count: int, boot: int) -> list[str]:
        return steady(count, boot) if count == 24 else []

    board = FakeBoard(tmp_path, answer)

    with pytest.raises(SweepError) as failure:
        run_sweep(tmp_path, board, counts=(24, 60))

    assert failure.value.partial is not None
    assert (
        format_report(failure.value.partial).splitlines()[2] == "| fire | 24 | 41.0 | 40.0-42.0 |"
    )


def test_puts_back_the_original_aura_device_json_when_the_capture_fails(tmp_path):
    def answer(count: int, boot: int) -> list[str]:
        raise SweepError("deploy-watch exited 3")

    board = FakeBoard(tmp_path, answer)

    with pytest.raises(SweepError):
        run_sweep(tmp_path, board, counts=(24,))

    assert (tmp_path / "aura-device.json").read_text() == _CONFIG


def test_refuses_a_config_with_no_neopixel_strip_and_leaves_it_untouched(tmp_path):
    config = '{"pixels": [{"type": "matrix", "cols": 13, "scope_rows": {"global.main": [0, 9]}}]}'
    (tmp_path / "aura-device.json").write_text(config)

    def capture() -> list[str]:
        raise AssertionError("no boot expected")

    with pytest.raises(SweepError, match="NeoPixel"):
        run_sweep(tmp_path, capture, counts=(24,))

    assert (tmp_path / "aura-device.json").read_text() == config
