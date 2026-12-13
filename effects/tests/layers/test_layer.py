import pytest

from effects.layers.layer import Layer


def test_layer_update_raises_not_implemented() -> None:
    layer = Layer()

    with pytest.raises(NotImplementedError):
        layer.update(0.016)


def test_layer_fill_raises_not_implemented() -> None:
    layer = Layer()

    with pytest.raises(NotImplementedError):
        layer.fill([0.0] * 10, 10)


def test_layer_add_to_raises_not_implemented() -> None:
    layer = Layer()

    with pytest.raises(NotImplementedError):
        layer.add_to([0.0] * 10, 10)
