from effects.effect import PixelBuffer
from effects.layers.add_colors_renderer import AddColorsRenderer
from effects.layers.layer import Layer
from effects.palette import Palette, PaletteLUT256
from effects.tests.layers.frame_memory import steady_frame_peak_bytes

_BLACK_TO_WHITE = bytes([0, 0, 0, 0, 255, 255, 255, 255])


class _ConstantLayer(Layer):
    def __init__(self, value: float) -> None:
        self._value = value
        self.update_count = 0

    def update(self, elapsed: float) -> None:
        self.update_count += 1

    def fill(self, values: list[float], count: int) -> None:
        for i in range(count):
            values[i] = self._value


def test_add_colors_renderer_with_one_layer_matches_layer_renderer_output() -> None:
    palette = PaletteLUT256(_BLACK_TO_WHITE)
    layer = _ConstantLayer(0.5)
    renderer = AddColorsRenderer([(layer, palette)])

    output = PixelBuffer(4)
    renderer.render(output)

    expected = palette.lookup(0.5)
    for i in range(4):
        assert output[i] == expected


def test_add_colors_renderer_two_layers_are_brighter_than_one() -> None:
    palette = PaletteLUT256(_BLACK_TO_WHITE)
    renderer_two = AddColorsRenderer(
        [(_ConstantLayer(0.5), palette), (_ConstantLayer(0.5), palette)]
    )
    renderer_one = AddColorsRenderer([(_ConstantLayer(0.5), palette)])

    out_two = PixelBuffer(4)
    out_one = PixelBuffer(4)
    renderer_two.render(out_two)
    renderer_one.render(out_one)

    assert out_two[0] > out_one[0], "additive result not brighter than single layer"


def test_add_colors_renderer_blends_channels_additively_without_overflow() -> None:
    # Each layer maps to (100, 50, 25); two of them sum to (200, 100, 50).
    dim_red_palette = PaletteLUT256(bytes([0, 0, 0, 0, 255, 100, 50, 25]))
    renderer = AddColorsRenderer(
        [(_ConstantLayer(1.0), dim_red_palette), (_ConstantLayer(1.0), dim_red_palette)],
    )

    output = PixelBuffer(1)
    renderer.render(output)

    r = (output[0] >> 16) & 255
    g = (output[0] >> 8) & 255
    b = output[0] & 255
    assert r == 200
    assert g == 100
    assert b == 50


def test_add_colors_renderer_clamps_channels_at_255() -> None:
    # Palette maps 1.0 → (200, 200, 200); two layers → would be (400,400,400),
    # clamped to (255,255,255)
    bright_palette = PaletteLUT256(bytes([0, 0, 0, 0, 255, 200, 200, 200]))
    renderer = AddColorsRenderer(
        [(_ConstantLayer(1.0), bright_palette), (_ConstantLayer(1.0), bright_palette)],
    )

    output = PixelBuffer(1)
    renderer.render(output)

    assert output[0] == Palette.pack_rgb(255, 255, 255)


def test_add_colors_renderer_update_advances_all_layers() -> None:
    layer_a = _ConstantLayer(0.5)
    layer_b = _ConstantLayer(0.3)
    palette = PaletteLUT256(_BLACK_TO_WHITE)
    renderer = AddColorsRenderer([(layer_a, palette), (layer_b, palette)])

    renderer.update(0.1)

    assert layer_a.update_count == 1
    assert layer_b.update_count == 1


class _RampLayer(Layer):
    """Layer that fills a ramp from ``0.0`` at the first pixel to ``top`` at the last."""

    def __init__(self, top: float) -> None:
        self._top = top

    def update(self, elapsed: float) -> None:
        pass

    def fill(self, values: list[float], count: int) -> None:
        for i in range(count):
            values[i] = self._top * i / (count - 1)


def _added(c1: int, c2: int) -> int:
    return Palette.pack_rgb(
        min(255, ((c1 >> 16) & 255) + ((c2 >> 16) & 255)),
        min(255, ((c1 >> 8) & 255) + ((c2 >> 8) & 255)),
        min(255, (c1 & 255) + (c2 & 255)),
    )


def test_add_colors_renderer_adds_the_colors_of_each_layers_frame_pixel_by_pixel() -> None:
    red = PaletteLUT256(bytes([0, 0, 0, 0, 255, 255, 0, 0]))
    white = PaletteLUT256(_BLACK_TO_WHITE)
    renderer = AddColorsRenderer([(_RampLayer(1.0), red), (_RampLayer(0.5), white)])

    output = PixelBuffer(5)
    renderer.render(output)

    assert list(output) == [_added(red.lookup(i / 4), white.lookup(0.5 * i / 4)) for i in range(5)]


def test_add_colors_renderer_caps_values_above_one_at_the_palettes_last_color() -> None:
    palette = PaletteLUT256(_BLACK_TO_WHITE)
    renderer = AddColorsRenderer([(_ConstantLayer(0.0), palette), (_ConstantLayer(1.5), palette)])

    output = PixelBuffer(2)
    renderer.render(output)

    assert list(output) == [palette.lookup(1.0)] * 2


def test_add_colors_renderer_renders_two_counts_in_one_frame() -> None:
    palette = PaletteLUT256(_BLACK_TO_WHITE)
    renderer = AddColorsRenderer([(_RampLayer(1.0), palette), (_ConstantLayer(0.0), palette)])
    small = PixelBuffer(3)
    large = PixelBuffer(9)

    renderer.render(small)
    renderer.render(large)
    renderer.render(small)

    assert list(small) == [palette.lookup(i / 2) for i in range(3)]
    assert list(large) == [palette.lookup(i / 8) for i in range(9)]


def test_add_colors_renderer_steady_state_render_allocates_nothing_per_frame() -> None:
    # A per-frame list of 1000 floats would cost over 8 KB.
    palette = PaletteLUT256(_BLACK_TO_WHITE)
    renderer = AddColorsRenderer([(_RampLayer(0.5), palette), (_RampLayer(0.25), palette)])

    assert steady_frame_peak_bytes(renderer, PixelBuffer(1000)) < 1024
