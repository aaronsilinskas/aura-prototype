from effects.layers.drift_noise_layer import DriftNoiseLayer


def _filled(layer: DriftNoiseLayer, count: int) -> list[float]:
    values = [0.0] * count
    layer.fill(values, count)
    return values


def test_drift_noise_layer_fills_values_between_zero_and_the_amplitude() -> None:
    amplitude = 0.7
    layer = DriftNoiseLayer(resolution=10, drift_speed=0.1, amplitude=amplitude)

    for v in _filled(layer, 20):
        assert 0.0 <= v <= amplitude + 1e-9


def test_drift_noise_layer_fills_zero_when_amplitude_is_zero() -> None:
    layer = DriftNoiseLayer(resolution=10, drift_speed=0.1, amplitude=0.0)

    assert _filled(layer, 10) == [0.0] * 10


def test_drift_noise_layer_frame_changes_after_update() -> None:
    layer = DriftNoiseLayer(resolution=10, drift_speed=1.0, amplitude=1.0)
    before = _filled(layer, 10)

    layer.update(0.05)  # shifts offset by 0.5 buffer slots — interpolation changes

    assert _filled(layer, 10) != before, "frame unchanged after update — drift not working"
