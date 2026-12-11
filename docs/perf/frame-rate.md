# Frame rate across pixel counts

How fast the device renders, measured with the `benchmark` scene, so a firmware upgrade or an engine change can be compared against the build before it.

## How it is measured

The `benchmark` scene (`packs/scenes/benchmark/rules/benchmark_rule.py`) plays the `elements` effects in `EFFECTS` in turn on `global.main`, each picked for a different render profile: a single flame layer, a sparkle layer, summed float samples looked up in a palette, and three summed color layers. Each plays for `EFFECT_SECONDS`, of which the first `WARM_UP_SECONDS` aren't counted. A frame is one whole tick: rules, effects and every output.

`scripts/frame_rate_sweep.py` boots the scene `BOOTS` times at each pixel count in `COUNTS`, and drops a count when a boot raises `MemoryError` or any effect runs below `MIN_FPS`. Its module docstring says how it resizes the strip and what it puts back afterwards.

With the board attached and mounted:

```sh
uv run python -m scripts.frame_rate_sweep
```

A full sweep takes about half an hour. Each table gives the mean frame rate across the boots, and their spread.

## Results

Each measured build adds a section, newest first, headed with the board, firmware version, commit and build mode.

## Pimoroni Pico Plus 2 (RP2350B), CircuitPython 11.0.0, ba947027, native .mpy for the per-pixel path, internal SRAM

Measured 2026-12-11 on the same board, `aura-device.json` and libraries as the internal-SRAM section below. The one change: the layers, their renderers, the palette and `engine/effects` ship as `foo.armv7emsp.mpy`, which `mpy-cross -march=armv7emsp -X emit=native` compiles (`NATIVE_PATHS` in `scripts/ship_list.py`). Every other module stays bytecode. Verdict: keep it.

CircuitPython 11.0.0 imports `foo.armv7emsp.mpy` before `foo.mpy`. Bytecode in a CIRCUITPY `.mpy` runs in place from flash, but the loader copies native code onto the heap (`MP_PLAT_ALLOC_EXEC`, which the RP2350 port leaves as a heap allocation). Inside `internal_memory`, that heap is SRAM. The native files total 57 KB, against 18 KB of bytecode for the same modules.

`fire` gains most, 23-59%, and more as the strip grows. `dark` gains 6-28%. `lightning` and `time` gain 6-13% from 120 pixels up, but at 24 and 60 pixels they are within about 3% of the bytecode build, where the rules and outputs, still bytecode, dominate a tick. No boot raised `MemoryError`. The max rises from 250 to 500 pixels, where `fire` now holds 2.5 FPS. At 1000 pixels it still drops below `MIN_FPS`, not on memory.

Before the sweep, a two-boot check at 60 and 250 pixels compared four builds on the same commit:

| Build | fire 60 / 250 | dark 60 / 250 | lightning 60 / 250 | time 60 / 250 |
|---|---:|---:|---:|---:|
| Bytecode, the control | 9.4 / 2.8 | 22.1 / 8.0 | 16.2 / 6.2 | 17.1 / 6.7 |
| Native layers, renderers and palette | 11.7 / 4.0 | 25.7 / 9.8 | 16.9 / 6.5 | 18.6 / 7.7 |
| The same, plus `engine/effects` (this build) | 12.6 / 4.3 | 26.5 / 10.2 | 17.1 / 6.7 | 18.8 / 7.7 |
| Every module that compiles native | did not boot | | | |

The control matched the internal-SRAM sweep below to within its spread. The all-native build doesn't boot. The pack loader finds items by file stem, so it read `packs/scenes/benchmark/rules/__init__.armv7emsp.mpy` as a module named `__init__.armv7emsp`, and the import failed. Ten modules can't be compiled native at all: mpy-cross stops with `NotImplementedError: native raise` on `raise ... from ...`. Native code for every module that does compile comes to about 500 KB, more SRAM than the heap had free, so that build was not pursued.

| Effect | Pixels | Mean FPS | Spread (min-max) | Change from internal SRAM | Change from 10.3.2 |
|---|---:|---:|---:|---:|---:|
| fire | 24 | 17.8 | 17.2-18.9 | +23% | -8% |
| fire | 60 | 12.3 | 11.8-13.2 | +34% | +11% |
| fire | 120 | 7.9 | 7.5-8.6 | +52% | +30% |
| fire | 250 | 4.6 | 4.3-5.0 | +59% | -21% |
| fire | 500 | 2.5 | 2.4-2.5 | new | -50% |
| dark | 24 | 35.8 | 35.6-35.9 | +6% | +94% |
| dark | 60 | 25.7 | 25.3-25.9 | +13% | +72% |
| dark | 120 | 17.5 | 17.3-17.9 | +24% | +50% |
| dark | 250 | 10.4 | 10.3-10.6 | +28% | +30% |
| dark | 500 | 5.9 | 5.7-6.0 | new | +16% |
| lightning | 24 | 23.4 | 23.3-23.5 | -3% | +34% |
| lightning | 60 | 16.6 | 16.6-16.7 | -1% | +21% |
| lightning | 120 | 11.4 | 11.3-11.5 | +6% | +9% |
| lightning | 250 | 6.7 | 6.6-6.8 | +6% | -1% |
| lightning | 500 | 3.8 | 3.7-3.9 | new | -7% |
| time | 24 | 24.3 | 24.3-24.4 | -3% | +35% |
| time | 60 | 18.2 | 18.2-18.2 | +2% | +25% |
| time | 120 | 12.8 | 12.6-12.9 | +9% | +11% |
| time | 250 | 7.8 | 7.7-7.9 | +13% | 0% |
| time | 500 | 4.5 | 4.4-4.6 | new | -8% |

Dropped: 1000 px (fire at 1.3 FPS).
Max: 500 px, up from 250 px.

## Pimoroni Pico Plus 2 (RP2350B), CircuitPython 11.0.0, 1e37be15, compiled .mpy, internal SRAM

Measured 2026-12-11 on the same board, `aura-device.json` and libraries as the 11.0.0 section below. The one change: `app/run_scene.py` imports the app, builds the hardware and runs the scene inside `microcontroller.internal_memory`, so the heap the device uses sits in internal SRAM rather than PSRAM. Verdict: keep it.

Every effect is faster than on plain 11.0.0 at every pixel count, by more than the spread of either build: 16-48% for `fire` and 27-94% for the others. `dark`, `lightning` and `time` now beat 10.3.2 up to 120 pixels, and come within 12% of it at 250. No boot raised `MemoryError`, including at 500 and 1000 pixels. After the boot at the board's own 75 pixels, the heap held 146 KB, and the largest `bytearray` that internal SRAM could still take was 234 KB. That is the benchmark scene's margin only: inside the block a full SRAM raises `MemoryError` rather than spilling into PSRAM, so a much larger scene, or a driver that needs a large SRAM buffer, can run out.

Placing only the scene's ticks in internal SRAM, after the imports and the hardware, was a smaller win in a two-boot check against the same build without the block: 2-8% at 60 pixels and 8-15% at 250, where opening the block in `code.py`, around every import, gained 27-42% at 60. That check's 60-pixel rates ran below the full sweep's, so take the two-boot figures as a comparison between placements only. The modules' code is as hot as the frame state, so the imports go inside the block too.

`fire` gains least and stays 15-50% below 10.3.2. Its boots spread wider than the other effects' at 24 and 60 pixels (13.6-16.0 and 8.7-10.1 FPS), though not by the twofold split seen on 10.3.2. Where its state lives explains part of its 11.0.0 slowdown, not all of it.

| Effect | Pixels | Mean FPS | Spread (min-max) | Change from 11.0.0 | Change from 10.3.2 |
|---|---:|---:|---:|---:|---:|
| fire | 24 | 14.5 | 13.6-16.0 | +48% | -25% |
| fire | 60 | 9.2 | 8.7-10.1 | +46% | -17% |
| fire | 120 | 5.2 | 5.1-5.3 | +16% | -15% |
| fire | 250 | 2.9 | 2.8-3.1 | +26% | -50% |
| dark | 24 | 33.8 | 33.0-34.4 | +94% | +83% |
| dark | 60 | 22.7 | 22.1-23.3 | +77% | +52% |
| dark | 120 | 14.1 | 14.0-14.2 | +44% | +21% |
| dark | 250 | 8.1 | 7.8-8.4 | +47% | +1% |
| lightning | 24 | 24.0 | 23.4-24.7 | +48% | +38% |
| lightning | 60 | 16.8 | 16.6-17.0 | +46% | +23% |
| lightning | 120 | 10.8 | 10.7-10.9 | +27% | +3% |
| lightning | 250 | 6.3 | 6.1-6.6 | +31% | -7% |
| time | 24 | 25.0 | 24.4-25.6 | +55% | +39% |
| time | 60 | 17.8 | 17.6-17.9 | +55% | +22% |
| time | 120 | 11.7 | 11.5-11.8 | +39% | +2% |
| time | 250 | 6.9 | 6.7-7.2 | +47% | -12% |

Dropped: 500 px (fire at 1.9 FPS), 1000 px (fire at 0.9 FPS).
Max: 250 px, as on plain 11.0.0.

## Pimoroni Pico Plus 2 (RP2350B), CircuitPython 11.0.0, cfaa26a3, compiled .mpy

Measured 2026-12-11 on the same board and `aura-device.json` as the 10.3.2 baseline below. The `.mpy` files were built with `mpy-cross` 11.0.0. The board's `lib/` libraries are the ones installed under 10.x; `circup` found none to update.

Every effect is slower than on 10.3.2. `dark`, `lightning` and `time` lose 6-11% at 24 pixels and 29-40% at 250. `fire` loses 26-60%, measured against its bimodal 10.3.2 means, and is no longer bimodal itself: its boots agree to within 0.7 FPS. 11.0.0 allocates from PSRAM before internal SRAM on this board, where 10.3.x did the reverse. The internal-SRAM section above tests that as the cause.

| Effect | Pixels | Mean FPS | Spread (min-max) | Change from 10.3.2 |
|---|---:|---:|---:|---:|
| fire | 24 | 9.8 | 9.4-10.1 | -49% |
| fire | 60 | 6.3 | 6.2-6.3 | -43% |
| fire | 120 | 4.5 | 4.3-4.8 | -26% |
| fire | 250 | 2.3 | 2.3-2.3 | -60% |
| dark | 24 | 17.4 | 17.1-17.9 | -6% |
| dark | 60 | 12.8 | 12.5-13.0 | -14% |
| dark | 120 | 9.8 | 9.6-10.0 | -16% |
| dark | 250 | 5.5 | 5.5-5.6 | -31% |
| lightning | 24 | 16.2 | 15.9-16.5 | -7% |
| lightning | 60 | 11.5 | 11.5-11.6 | -16% |
| lightning | 120 | 8.5 | 8.4-8.6 | -19% |
| lightning | 250 | 4.8 | 4.8-4.9 | -29% |
| time | 24 | 16.1 | 15.7-16.5 | -11% |
| time | 60 | 11.5 | 11.3-11.6 | -21% |
| time | 120 | 8.4 | 8.3-8.5 | -27% |
| time | 250 | 4.7 | 4.7-4.8 | -40% |

Dropped: 500 px (fire at 1.6 FPS), 1000 px (fire at 0.8 FPS).
Max: 250 px, down from 500 px on 10.3.2.

## Pimoroni Pico Plus 2 (RP2350B), CircuitPython 10.3.2, aa81c5e0, compiled .mpy

Measured 2026-12-11 on the device's own `aura-device.json`: a 75-pixel strip at brightness 0.1, with audio, haptics, IR, radio and the SD card all enabled. The `.mpy` files were built with `mpy-cross` 10.3.1. The issue planned a 10.3.1 baseline, but the board ran 10.3.2 and was not reflashed.

`fire` is bimodal between boots: at 60, 250 and 500 pixels one boot ran at about twice or half the others' rate. The other three effects agree across boots to within 0.7 FPS. Compare `fire` across builds by its spread, not only its mean.

| Effect | Pixels | Mean FPS | Spread (min-max) |
|---|---:|---:|---:|
| fire | 24 | 19.4 | 18.9-19.6 |
| fire | 60 | 11.1 | 8.4-16.3 |
| fire | 120 | 6.1 | 6.1-6.1 |
| fire | 250 | 5.8 | 3.8-9.7 |
| fire | 500 | 5.0 | 2.3-6.3 |
| dark | 24 | 18.5 | 18.1-18.7 |
| dark | 60 | 14.9 | 14.9-14.9 |
| dark | 120 | 11.7 | 11.5-11.9 |
| dark | 250 | 8.0 | 7.9-8.1 |
| dark | 500 | 5.1 | 5.0-5.1 |
| lightning | 24 | 17.4 | 17.0-17.6 |
| lightning | 60 | 13.7 | 13.7-13.7 |
| lightning | 120 | 10.5 | 10.4-10.5 |
| lightning | 250 | 6.8 | 6.8-6.9 |
| lightning | 500 | 4.1 | 4.1-4.2 |
| time | 24 | 18.0 | 17.6-18.3 |
| time | 60 | 14.6 | 14.6-14.6 |
| time | 120 | 11.5 | 11.5-11.5 |
| time | 250 | 7.8 | 7.8-7.8 |
| time | 500 | 4.9 | 4.8-4.9 |

Dropped: 1000 px (fire at 1.3 FPS).
Max: 500 px.
