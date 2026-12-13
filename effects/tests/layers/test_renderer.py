from effects.effect import PixelBuffer
from effects.layers.layer import Layer
from effects.layers.renderer import LayerRenderer
from effects.palette import PaletteLUT256
from effects.tests.layers.frame_memory import steady_frame_peak_bytes

_BLACK_TO_WHITE = bytes([0, 0, 0, 0, 255, 255, 255, 255])


class _ConstantLayer(Layer):
    """Layer that always returns a fixed value."""

    def __init__(self, value: float) -> None:
        self._value = value
        self.update_count = 0
        self.last_elapsed: float = 0.0

    def update(self, elapsed: float) -> None:
        self.update_count += 1
        self.last_elapsed = elapsed

    def sample(self, position: float, pixel_count: int) -> float:
        return self._value


def test_layer_renderer_maps_layer_sample_through_palette_for_each_pixel() -> None:
    palette = PaletteLUT256(_BLACK_TO_WHITE)
    layer = _ConstantLayer(0.5)
    renderer = LayerRenderer(layer, palette)

    output = PixelBuffer(5)
    renderer.render(output)

    expected = palette.lookup(0.5)
    for i in range(5):
        assert output[i] == expected


def test_layer_renderer_passes_normalized_position_per_pixel_to_layer() -> None:
    # gradient layer: sample(pos, count) = pos
    class _GradientLayer(Layer):
        def update(self, elapsed: float) -> None:
            pass

        def sample(self, position: float, pixel_count: int) -> float:
            return position

    palette = PaletteLUT256(_BLACK_TO_WHITE)
    renderer = LayerRenderer(_GradientLayer(), palette)

    count = 4
    output = PixelBuffer(count)
    renderer.render(output)

    for i in range(count):
        pos = i / count
        assert output[i] == palette.lookup(pos)


def test_layer_renderer_update_passes_elapsed_to_layer() -> None:
    layer = _ConstantLayer(0.5)
    renderer = LayerRenderer(layer, PaletteLUT256(_BLACK_TO_WHITE))

    renderer.update(0.25)

    assert layer.update_count == 1
    assert abs(layer.last_elapsed - 0.25) < 1e-9


class _FrameLayer(Layer):
    """Layer that fills a whole frame with a ramp, and has no per-pixel ``sample``."""

    def update(self, elapsed: float) -> None:
        pass

    def fill(self, values: list[float], count: int) -> None:
        for i in range(count):
            values[i] = i / (count - 1)


def test_layer_renderer_maps_the_frame_its_layer_fills_through_the_palette() -> None:
    palette = PaletteLUT256(_BLACK_TO_WHITE)
    renderer = LayerRenderer(_FrameLayer(), palette)

    output = PixelBuffer(5)
    renderer.render(output)

    assert list(output) == [palette.lookup(i / 4) for i in range(5)]


def test_layer_renderer_renders_two_counts_in_one_frame() -> None:
    palette = PaletteLUT256(_BLACK_TO_WHITE)
    renderer = LayerRenderer(_FrameLayer(), palette)
    small = PixelBuffer(3)
    large = PixelBuffer(9)

    renderer.render(small)
    renderer.render(large)
    renderer.render(small)

    assert list(small) == [palette.lookup(i / 2) for i in range(3)]
    assert list(large) == [palette.lookup(i / 8) for i in range(9)]


def test_layer_renderer_steady_state_render_allocates_nothing_per_frame() -> None:
    # A per-frame list of 1000 floats would cost over 8 KB.
    renderer = LayerRenderer(_FrameLayer(), PaletteLUT256(_BLACK_TO_WHITE))

    assert steady_frame_peak_bytes(renderer, PixelBuffer(1000)) < 1024
