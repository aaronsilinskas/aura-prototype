"""On-device microbenchmark of the fire effect's frame work.

Deploy it and read the ``MB`` lines it prints::

    uv run python -m scripts.deploy_watch examples/hardware/fire_microbench.py \
        --until "MB end" --seconds 300

It runs inside ``microcontroller.internal_memory``, with its imports, as
``app.run_scene`` runs a scene. Every figure is microseconds per call, the best
of ``_ROUNDS`` rounds.

- ``fire.update`` / ``fire.render``: the real fire effect's two frame calls at
  each pixel count. ``render`` samples the ``FlameLayer`` and looks each sample
  up in the palette.
- ``flame.sample``: the ``FlameLayer.sample`` calls of one frame on their own.
- ``seed``: ``fire.update`` at 60 pixels from several random seeds, to see
  whether a boot's sparks change its cost.
- ``op.*``: one pass of a 250-cell loop doing a single operation: an empty
  loop, set membership against fire's 10-spark set, a ``bytearray`` flag, a
  ``%`` index, the cooling step's list read and write, a ``lerp`` call and the
  same sum written inline. ``op.randint`` and ``op.gc_collect`` are per call.
"""

from __future__ import annotations

import gc
import random
import time

import microcontroller

TYPE_CHECKING = False

if TYPE_CHECKING:
    from collections.abc import Callable

    from effects.effect import EffectPixels

_COUNTS = (24, 60, 120, 250)
_ROUNDS = 5
_ELAPSED = 0.07
_CELLS = 250
_SPARKS = 10


def _report(name: str, count: int, micros: float) -> None:
    print("MB", name, "n=" + str(count), "us=" + str(round(micros, 1)))


def _best(run: Callable[[int], None], calls: int) -> float:
    best = -1.0
    for _ in range(_ROUNDS):
        start = time.monotonic_ns()
        run(calls)
        took = (time.monotonic_ns() - start) / 1000 / calls
        if best < 0.0 or took < best:
            best = took
    return best


def _bench_effect() -> None:
    from effects.effect import EffectConfig, PixelBuffer
    from effects.layers.flame_layer import FlameLayer
    from effects.level import EFFECT_TOP_LEVEL
    from engine.lerp import level_lerp
    from packs.effects.elements.fire import BUILD

    for count in _COUNTS:
        random.seed(1)
        pixels = BUILD("fire", EffectConfig(count, {"level": 10}, [])).pixels
        assert pixels is not None
        output = PixelBuffer(count)
        for _ in range(50):
            pixels.update(_ELAPSED)

        def update(calls: int, pixels: EffectPixels = pixels) -> None:
            for _ in range(calls):
                pixels.update(_ELAPSED)

        def render(calls: int, pixels: EffectPixels = pixels, output: PixelBuffer = output) -> None:
            for _ in range(calls):
                pixels.render(output)

        _report("fire.update", count, _best(update, 20))
        _report("fire.render", count, _best(render, 10))

        layer = FlameLayer(
            spark_count=10,
            resolution=count,
            heat_rate=level_lerp(10, 1.22, 1.4, EFFECT_TOP_LEVEL),
            extra_cool_rate=0.1,
            spread=0.3,
        )
        for _ in range(50):
            layer.update(_ELAPSED)
        inv_count = 1.0 / count

        def sample(
            calls: int, layer: FlameLayer = layer, count: int = count, inv_count: float = inv_count
        ) -> None:
            for _ in range(calls):
                for i in range(count):
                    layer.sample(i * inv_count, count)

        _report("flame.sample", count, _best(sample, 10))

    for seed in range(6):
        random.seed(seed)
        pixels = BUILD("fire", EffectConfig(60, {"level": 10}, [])).pixels
        assert pixels is not None
        for _ in range(50):
            pixels.update(_ELAPSED)

        def seeded(calls: int, pixels: EffectPixels = pixels) -> None:
            for _ in range(calls):
                pixels.update(_ELAPSED)

        _report("seed" + str(seed) + ".fire.update", 60, _best(seeded, 20))


def _spark_set() -> set[int]:
    sparks: set[int] = set()
    while len(sparks) < _SPARKS:
        sparks.add(random.randint(0, _CELLS - 1))
    return sparks


def _bench_ops() -> None:
    from effects.value import lerp

    sparks = _spark_set()
    flags = bytearray(_CELLS)
    for index in sparks:
        flags[index] = 1
    heat = [0.5] * _CELLS

    def empty(calls: int) -> None:
        for _ in range(calls):
            for _i in range(_CELLS):
                pass

    def set_member(calls: int, sparks: set[int] = sparks) -> None:
        for _ in range(calls):
            for i in range(_CELLS):
                if i not in sparks:
                    pass

    def flag_member(calls: int, flags: bytearray = flags) -> None:
        for _ in range(calls):
            for i in range(_CELLS):
                if not flags[i]:
                    pass

    def modulo(calls: int) -> None:
        count = _CELLS
        for _ in range(calls):
            for i in range(count):
                (i + 7) % count

    def plus(calls: int) -> None:
        for _ in range(calls):
            for i in range(_CELLS):
                i + 7

    def cool(calls: int, heat: list[float] = heat) -> None:
        for _ in range(calls):
            for i in range(_CELLS):
                v = heat[i] - 0.0
                heat[i] = v if v > 0.0 else 0.0

    def lerp_call(calls: int, heat: list[float] = heat) -> None:
        for _ in range(calls):
            for i in range(_CELLS):
                lerp(heat[i], heat[i], 0.5)

    def lerp_inline(calls: int, heat: list[float] = heat) -> None:
        for _ in range(calls):
            for i in range(_CELLS):
                a = heat[i]
                a + (heat[i] - a) * 0.5

    for name, run in (
        ("op.empty", empty),
        ("op.set_member", set_member),
        ("op.flag_member", flag_member),
        ("op.modulo", modulo),
        ("op.plus", plus),
        ("op.cool", cool),
        ("op.lerp_call", lerp_call),
        ("op.lerp_inline", lerp_inline),
    ):
        _report(name, _CELLS, _best(run, 20))

    def randint(calls: int) -> None:
        for _ in range(calls):
            random.randint(0, _CELLS - 1)

    def collect(calls: int) -> None:
        for _ in range(calls):
            gc.collect()

    _report("op.randint", 1, _best(randint, 1000))
    _report("op.gc_collect", 1, _best(collect, 5))


def _main() -> None:
    print("MB start")
    _bench_effect()
    _bench_ops()
    print("MB end")


internal_memory = microcontroller.internal_memory
if internal_memory is not None:
    # Entered for the rest of the run: the board reloads when it ends, so nothing exits.
    internal_memory.__enter__()
_main()
