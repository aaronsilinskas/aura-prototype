from effects.effect import PixelBuffer
from effects.layers.add_samples_renderer import AddSamplesRenderer
from effects.layers.layer import Layer
from effects.palette import PaletteLUT256
from effects.tests.layers.frame_memory import steady_frame_peak_bytes

_BLACK_TO_WHITE = bytes([0, 0, 0, 0, 255, 255, 255, 255])


class _ConstantLayer(Layer):
    def __init__(self, value: float) -> None:
        self._value = value
        self.update_count = 0

    def update(self, elapsed: float) -> None:
        self.update_count += 1

    def add_to(self, values: list[float], count: int) -> None:
        for i in range(count):
            values[i] += self._value


def test_add_samples_renderer_single_layer_maps_sample_through_palette() -> None:
    palette = PaletteLUT256(_BLACK_TO_WHITE)
    renderer = AddSamplesRenderer([_ConstantLayer(0.5)], palette)

    output = PixelBuffer(4)
    renderer.render(output)

    expected = palette.lookup(0.5)
    for i in range(4):
        assert output[i] == expected


def test_add_samples_renderer_sums_layer_samples_before_palette_lookup() -> None:
    palette = PaletteLUT256(_BLACK_TO_WHITE)
    # two layers at 0.3 each → sum = 0.6
    renderer = AddSamplesRenderer([_ConstantLayer(0.3), _ConstantLayer(0.3)], palette)

    output = PixelBuffer(1)
    renderer.render(output)

    assert output[0] == palette.lookup(0.6)


def test_add_samples_renderer_clamps_sum_to_one_before_palette_lookup() -> None:
    palette = PaletteLUT256(_BLACK_TO_WHITE)
    # two layers at 0.8 each → sum = 1.6, clamped to 1.0
    renderer = AddSamplesRenderer([_ConstantLayer(0.8), _ConstantLayer(0.8)], palette)

    output = PixelBuffer(1)
    renderer.render(output)

    assert output[0] == palette.lookup(1.0)


def test_add_samples_renderer_two_layers_produce_brighter_output_than_one() -> None:
    palette = PaletteLUT256(_BLACK_TO_WHITE)
    renderer_two = AddSamplesRenderer([_ConstantLayer(0.3), _ConstantLayer(0.3)], palette)
    renderer_one = AddSamplesRenderer([_ConstantLayer(0.3)], palette)

    out_two = PixelBuffer(4)
    out_one = PixelBuffer(4)
    renderer_two.render(out_two)
    renderer_one.render(out_one)

    assert out_two[0] > out_one[0]


def test_add_samples_renderer_update_advances_all_layers() -> None:
    layer_a = _ConstantLayer(0.3)
    layer_b = _ConstantLayer(0.3)
    renderer = AddSamplesRenderer([layer_a, layer_b], PaletteLUT256(_BLACK_TO_WHITE))

    renderer.update(0.1)

    assert layer_a.update_count == 1
    assert layer_b.update_count == 1


class _FrameLayer(Layer):
    """Layer that adds ``step`` times each pixel's index."""

    def __init__(self, step: float) -> None:
        self._step = step

    def update(self, elapsed: float) -> None:
        pass

    def add_to(self, values: list[float], count: int) -> None:
        for i in range(count):
            values[i] += self._step * i


def test_add_samples_renderer_sums_the_frames_its_layers_add_then_clamps() -> None:
    palette = PaletteLUT256(_BLACK_TO_WHITE)
    renderer = AddSamplesRenderer([_FrameLayer(0.1), _FrameLayer(0.2)], palette)

    output = PixelBuffer(5)
    renderer.render(output)

    assert list(output) == [palette.lookup(min(1.0, 0.1 * i + 0.2 * i)) for i in range(5)]


def test_add_samples_renderer_starts_each_frame_from_zero() -> None:
    palette = PaletteLUT256(_BLACK_TO_WHITE)
    renderer = AddSamplesRenderer([_FrameLayer(0.1)], palette)
    output = PixelBuffer(4)

    renderer.render(output)
    renderer.render(output)

    assert list(output) == [palette.lookup(0.1 * i) for i in range(4)]


def test_add_samples_renderer_renders_two_counts_in_one_frame() -> None:
    palette = PaletteLUT256(_BLACK_TO_WHITE)
    renderer = AddSamplesRenderer([_FrameLayer(0.1)], palette)
    small = PixelBuffer(3)
    large = PixelBuffer(8)

    renderer.render(small)
    renderer.render(large)

    assert list(small) == [palette.lookup(0.1 * i) for i in range(3)]
    assert list(large) == [palette.lookup(0.1 * i) for i in range(8)]


def test_add_samples_renderer_steady_state_render_allocates_nothing_per_frame() -> None:
    # A per-frame list of 1000 floats would cost over 8 KB.
    renderer = AddSamplesRenderer(
        [_FrameLayer(0.001), _FrameLayer(0.0005)], PaletteLUT256(_BLACK_TO_WHITE)
    )

    assert steady_frame_peak_bytes(renderer, PixelBuffer(1000)) < 1024
