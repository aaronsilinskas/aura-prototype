import random

from effects.layers.flame_layer import FlameLayer


def test_flame_layer_sample_returns_value_in_unit_range_before_update() -> None:
    layer = FlameLayer(spark_count=3, heat_rate=2.0, extra_cool_rate=0.5, resolution=20, spread=0.3)

    for i in range(10):
        v = layer.sample(i / 10, 30)
        assert 0.0 <= v <= 1.0, f"sample({i / 10}) = {v} out of range"


def test_flame_layer_sample_returns_value_in_unit_range_after_updates() -> None:
    layer = FlameLayer(spark_count=3, heat_rate=2.0, extra_cool_rate=0.5, resolution=20, spread=0.3)
    for _ in range(30):
        layer.update(0.016)

    for i in range(10):
        v = layer.sample(i / 10, 30)
        assert 0.0 <= v <= 1.0, f"sample({i / 10}) = {v} out of range"


def test_flame_layer_samples_vary_across_positions_after_update() -> None:
    layer = FlameLayer(spark_count=3, heat_rate=2.0, extra_cool_rate=0.1, resolution=20, spread=0.3)
    for _ in range(60):
        layer.update(0.016)

    samples = [layer.sample(i / 20, 30) for i in range(20)]

    assert max(samples) > min(samples), "all samples identical — flame simulation not running"


def test_flame_layer_produces_nonzero_heat_after_sustained_updates() -> None:
    layer = FlameLayer(spark_count=3, heat_rate=5.0, extra_cool_rate=0.1, resolution=20, spread=0.3)
    for _ in range(60):
        layer.update(0.016)

    samples = [layer.sample(i / 20, 30) for i in range(20)]

    assert any(v > 0.0 for v in samples), "no heat after sustained updates"


def test_flame_layer_with_zero_spread_samples_in_unit_range() -> None:
    layer = FlameLayer(spark_count=2, heat_rate=2.0, extra_cool_rate=0.5, resolution=10, spread=0.0)
    for _ in range(10):
        layer.update(0.016)

    for i in range(10):
        v = layer.sample(i / 10, 10)
        assert 0.0 <= v <= 1.0


def _run_recorded_flame() -> FlameLayer:
    random.seed(1530)
    layer = FlameLayer(
        spark_count=10, heat_rate=1.4, extra_cool_rate=0.1, resolution=60, spread=0.3
    )
    for frame in range(300):
        layer.update(0.03 + 0.01 * (frame % 7))
    return layer


def test_flame_layer_output_matches_the_recorded_flame_for_a_seed() -> None:
    layer = _run_recorded_flame()

    samples = [round(layer.sample(i / 20, 20), 6) for i in range(20)]

    # Recorded from the FlameLayer that tested each cell against its spark set.
    assert samples == [
        0.762467, 1.0, 1.0, 0.248889, 0.149333, 0.087111, 0.087111, 0.634667, 0.481733,
        0.136889, 0.992956, 0.149333, 0.149333, 0.452911, 0.299889, 0.112, 0.149333,
        0.174222, 0.174222, 0.174222,
    ]  # fmt: skip


def test_flame_layer_consumes_the_same_random_draws_as_the_recorded_flame() -> None:
    _run_recorded_flame()

    assert random.random() == 0.9300778055490556
