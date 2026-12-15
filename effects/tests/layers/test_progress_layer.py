from effects.layers.progress_layer import ProgressLayer


def _filled(layer: ProgressLayer, count: int = 10) -> list[float]:
    values = [-1.0] * count
    layer.fill(values, count)
    return values


def test_progress_zero_fills_zero_for_every_pixel() -> None:
    assert _filled(ProgressLayer(0.0)) == [0.0] * 10


def test_progress_full_fills_one_for_every_pixel() -> None:
    assert _filled(ProgressLayer(1.0)) == [1.0] * 10


def test_progress_half_lights_first_half_only() -> None:
    # 10 pixels, progress 0.5 → first 5 fully lit, last 5 dark
    assert _filled(ProgressLayer(0.5)) == [1.0] * 5 + [0.0] * 5


def test_progress_mid_pixel_boundary_fills_a_partial_fraction() -> None:
    # 10 pixels, progress 0.55 → 5.5 lit pixels.
    values = _filled(ProgressLayer(0.55))

    assert values[:5] == [1.0] * 5
    assert abs(values[5] - 0.5) < 1e-9
    assert values[6:] == [0.0] * 4


def test_progress_below_zero_clamped_to_empty() -> None:
    assert _filled(ProgressLayer(-0.5)) == [0.0] * 10


def test_progress_above_one_clamped_to_full() -> None:
    assert _filled(ProgressLayer(1.5)) == [1.0] * 10


def test_set_progress_clamps_like_the_constructor() -> None:
    layer = ProgressLayer(0.5)

    layer.set_progress(1.5)

    assert _filled(layer) == [1.0] * 10


def test_fill_writes_only_the_first_count_values() -> None:
    values = [-1.0] * 10

    ProgressLayer(1.0).fill(values, 4)

    assert values == [1.0] * 4 + [-1.0] * 6


def test_progress_update_does_not_change_the_fill() -> None:
    layer = ProgressLayer(0.55)
    before = _filled(layer)

    layer.update(1.0)

    assert _filled(layer) == before
