# Frame rate across pixel counts

How fast the device renders, measured with the `benchmark` scene, so a firmware upgrade or an engine change can be compared against the build before it.

## How it is measured

The `benchmark` scene (`packs/scenes/benchmark/rules/benchmark_rule.py`) plays the `elements` effects in `EFFECTS` in turn on `global.main`, each picked for a different render profile: a single flame layer, a sparkle layer, summed float samples looked up in a palette, and three summed color layers. The first starts `SETTLE_SECONDS` after boot. Each plays for `EFFECT_SECONDS`, of which the first `WARM_UP_SECONDS` aren't counted. A frame is one whole tick: rules, effects and every output.

The settle exists because of the SD card. For about 20 s after each boot, the host has the board's SD card mounted as a volume, and every tick runs about four times slower, whatever is playing. Every section before the `30 s settle` one started `fire` on the first tick and counted it from 3 s, inside that window, so their `fire` figures measure the host's reads more than the effect. The `30 s settle` section has the evidence. The margin is small: on the measuring host the window ended about 25 s after boot, so lengthen `SETTLE_SECONDS` if `fire`'s boots spread again on another host.

`scripts/frame_rate_sweep.py` boots the scene `BOOTS` times at each pixel count in `COUNTS`, and drops a count when a boot raises `MemoryError` or any effect runs below `MIN_FPS`. Its module docstring says how it resizes the strip and what it puts back afterwards.

With the board attached and mounted:

```sh
uv run python -m scripts.frame_rate_sweep
```

A full sweep takes about half an hour. Each table gives the mean frame rate across the boots, and their spread.

## Read-only data and `storage.map_file`: not adopted

Evaluated 2026-12-11 for CircuitPython 11.0.0 (#1528). `storage.map_file` hands back read-only `memoryview`s over the runs of a file on flash, the board's own CIRCUITPY drive. The device reads no data that mapping would keep off the heap, so nothing uses it. The verdict needed no board run: no candidate saves more than an estimated 1-2 KB of heap, against the 146 KB the internal-SRAM section below reports after the benchmark boot, and none sits on a path the benchmark's frames take.

| Read-only data | Where | Size | Heap it costs now | What mapping would save |
|---|---|---:|---|---|
| Pack manifests and `scene.json` | Flash `packs/`, read once at boot | 7.3 KB in 13 files, the largest 2.3 KB | Only the parsed records; `json.load` reads a native stream one byte at a time, so the file's text never sits on the heap | Nothing: the parsed records stay on the heap either way |
| `aura-device.json`, `aura-boot.json` | Flash root, read once at boot | 1.7 KB and 39 B | As above | Nothing, and a mapped file can't be rewritten from the device until the next reload |
| WAV clips | Flash `packs/` | 559 KB in 18 clips, 16-bit mono at 11025 Hz | Per playing voice, two 256-byte buffers and an open file: 1 KB of buffers at the board's 2 voices, plus the file objects (estimated from the `audiocore` docs, not measured) | At most those 1-2 KB, by playing a `RawSample` over the mapped clip; see below |
| `.mpy` modules | Flash | | 11.0.0 already loads a `.mpy` on flash through its flash runs, so the bytecode can stay in flash | Nothing more to gain |
| Palette LUTs | Built in code | | Not read from any file | Not applicable |

The `json.load` and `.mpy` rows come from the 11.0.0 source (`extmod/modjson.c`, `py/persistentcode.c`), not from a board run.

Swapping `audiocore.WaveFile` for a `RawSample` over a mapped clip saves too little to pay for what it costs:

- The views are bytes, while the mixer plays 16-bit signed samples.
- A clip stored in more than one flash run comes back as several views.
- Clips from a card pack must still stream through `WaveFile`, so the device would need two audio paths.
- The `benchmark` scene plays no sound, so audio refills don't affect its frame time.

Data on the SD **Card** can't be mapped: the card's `aura_packs` (JSON, WAV and modules) and `aura-state.json`, which the device rewrites anyway. That rules out none of the candidates above, because none of them was worth mapping from flash either.

Reopen this if the device comes to hold a large read-only table loaded from a file, such as a baked palette or a lookup table bigger than a few KB.

## Results

Each measured build adds a section, newest first, headed with the board, firmware version, commit and build mode.

## Pimoroni Pico Plus 2 (RP2350B), CircuitPython 11.0.0, 6962a6fa, compiled .mpy, internal SRAM, 30 s settle

Measured 2026-12-11 on the same board, `aura-device.json` and libraries as the internal-SRAM section below, with bytecode only: this build predates native `effects/`, the section below. It has two changes. The benchmark now waits `SETTLE_SECONDS` (30 s) after boot before its first effect. `FlameLayer` asks a `bytearray` flag rather than its spark set whether a cell holds a spark, and `sample` inlines its `lerp`. Verdict: keep both.

**Why `fire` varied, and why it looked slow.** `fire` is the benchmark's first effect, and before this build it started 3 s after boot. For about the first 20 s after each boot, the host had the board's SD card mounted as a volume (`DATA 1`), and the device ran every tick about four times slower, whatever was playing. So the slowdown was the first effect's slot, not `fire`:

- In a profiled boot, a fixed 200-iteration empty loop timed inside each tick took 2.0-2.3 ms while `fire` played, against 0.41-0.53 ms during every other effect. `SplitMerge` and the NeoPixel output, which do the same work for every effect, took four times as long during `fire`.
- With `dark` moved to the first slot, `dark` ran at 13.6-14.7 FPS instead of 33-34, and `fire`, played later in the same boot, ran at normal speed.
- With the SD card disabled in `aura-device.json`, `fire` ran at 35.1 FPS in the first slot, against 14.1-14.5 with it enabled. Disabling the radio, audio or IR instead left it slow, at 14.5-19.4 FPS. IR off sped up every effect, by 20-64%.
- The slowdown stayed with `FlameLayer.update` replaced by a bare `return`, with `sample` returning `0.0`, with its `random.randint` calls removed, and with `fire` built from `dark`'s `SparkleLayer`.
- Recording `ls /Volumes` once a second during two boots showed `DATA 1` mounted for 20-22 s, starting a few seconds into the boot. The card carries the host's `.Trashes` and `.Spotlight-V100` folders.

How much of each boot's first slot the host's reads cover depends on the host, which likely explains the twofold split between boots on 10.3.2. It also bears on `fire`'s large gain from native code in the section below, which still measured `fire` in the first slot. Read `fire` in every older bytecode section as mostly a measurement of the host's reads, and in the native section as a comparison between builds under the same reads, not as `fire`'s settled rate.

**What `fire` itself costs.** Timed alone on the device, inside `internal_memory`, with a throwaway microbenchmark during #1530 (PR #1537 history), the fire effect's `update` and `render` take 1.0 and 1.7 ms at 24 pixels and 9.1 and 17.9 ms at 250, a small part of a tick. Its own loops are interpreter-bound: an empty loop pass costs 1.8 µs per cell, and `i not in` the 10-spark set costs 7.8 µs, where a `bytearray` flag costs 1.8 µs. CircuitPython keeps that set's 10 entries in a 10-slot table, so a cell that isn't a spark probes all 10. A `lerp` call costs 5.2 µs more than the same sum written inline in a bare loop; inside `sample`, which needs an extra local for it, inlining saves about 2.2 µs per pixel. `%` costs 0.7 µs and `random.randint` 7 µs per call. The spark positions don't change the cost: `update` at 60 pixels took 2.31-2.35 ms across six seeds.

| Microbenchmark, µs per call | 24 px | 60 px | 120 px | 250 px |
|---|---:|---:|---:|---:|
| `update`, spark set (before) | 1009 | 2594 | 5136 | 10423 |
| `update`, `bytearray` flag (this build) | 977 | 2332 | 4527 | 9056 |
| `render`, `lerp` call (before) | 1791 | 4425 | 8783 | 18469 |
| `render`, inline (this build) | 1740 | 4294 | 8539 | 17905 |
| `sample` alone, `lerp` call (before) | 989 | 2472 | 4941 | 10294 |
| `sample` alone, inline (this build) | 900 | 2240 | 4471 | 9311 |

As bytecode, the `FlameLayer` change saves 3-13% of `fire`'s own work, under 2% of a tick. Compiled native it pays far more. In a two-boot check of native `effects/` (#1536's build) with and without the change, `fire` went from 17.5 to 29.5 FPS at 60 pixels (+69%) and from 8.5 to 13.1 at 250 (+54%), while the other effects stayed within 2%. Both builds played `fire` in the first slot, as #1536's sweep did, so this compares the two under the same host reads. Native code likely loses less to those reads than bytecode does, so `fire`'s own work is a larger share of its tick there; that wasn't measured.

**This sweep.** With the settle, `fire`'s boots agree to within 1.1 FPS (3%) at every count, against at most 0.5 FPS (2%) for the other effects. It is 2.5-3.3 times as fast as the internal-SRAM section's `fire` and beats 10.3.2 at every count. `dark`, `lightning` and `time` are within 4% of the internal-SRAM section: the change doesn't touch them. 500 pixels now holds `MIN_FPS` for every effect, so the max rises to 500. The change from 10.3.2 compares with its bimodal `fire` means.

| Effect | Pixels | Mean FPS | Spread (min-max) | Change from internal SRAM | Change from 10.3.2 |
|---|---:|---:|---:|---:|---:|
| fire | 24 | 36.1 | 35.4-36.5 | +149% | +86% |
| fire | 60 | 24.5 | 24.2-24.8 | +166% | +121% |
| fire | 120 | 16.5 | 16.4-16.5 | +217% | +170% |
| fire | 250 | 9.6 | 9.3-9.9 | +231% | +66% |
| fire | 500 | 5.5 | 5.4-5.5 | new | +10% |
| dark | 24 | 33.1 | 33.0-33.1 | -2% | +79% |
| dark | 60 | 22.0 | 21.7-22.2 | -3% | +48% |
| dark | 120 | 14.2 | 14.0-14.3 | +1% | +21% |
| dark | 250 | 7.8 | 7.6-7.9 | -4% | -3% |
| dark | 500 | 4.4 | 4.4-4.5 | new | -14% |
| lightning | 24 | 23.6 | 23.5-23.6 | -2% | +36% |
| lightning | 60 | 16.1 | 16.0-16.2 | -4% | +18% |
| lightning | 120 | 10.6 | 10.5-10.7 | -2% | +1% |
| lightning | 250 | 6.2 | 6.1-6.4 | -2% | -9% |
| lightning | 500 | 3.4 | 3.3-3.4 | new | -17% |
| time | 24 | 24.4 | 24.4-24.4 | -2% | +36% |
| time | 60 | 17.3 | 17.3-17.3 | -3% | +18% |
| time | 120 | 11.7 | 11.7-11.7 | +0% | +2% |
| time | 250 | 6.9 | 6.7-7.1 | +0% | -12% |
| time | 500 | 3.9 | 3.8-3.9 | new | -20% |

Dropped: 1000 px (`lightning` at 1.9 FPS).
Max: 500 px, up from 250 px.

## Pimoroni Pico Plus 2 (RP2350B), CircuitPython 11.0.0, 2f7fb2ab, native .mpy for effects, internal SRAM

Measured 2026-12-11 on the same board, `aura-device.json` and libraries as the internal-SRAM section below. The one change: every module under `effects/` and `engine/effects/` ships as `foo.armv7emsp.mpy`, which `mpy-cross -march=armv7emsp -X emit=native` compiles (`NATIVE_PATHS` in `scripts/ship_list.py`). Every other module stays bytecode. Verdict: keep it.

CircuitPython 11.0.0 imports `foo.armv7emsp.mpy` before `foo.mpy`. Bytecode in a CIRCUITPY `.mpy` runs in place from flash, but native code is copied onto the heap: `load_raw_code` in `py/persistentcode.c` allocates it with `MP_PLAT_ALLOC_EXEC`, which the RP2350 port leaves as a plain heap allocation. Inside `internal_memory`, that heap is SRAM. The native files total 72 KB, against 23 KB of bytecode for the same modules.

`fire` gains most, 43-197%, and more as the strip grows. It is now faster than on 10.3.2 at every count it ran then. `dark` gains 8-31%. `lightning` and `time` gain 10-20% from 120 pixels up, and at 24 and 60 pixels they are within the spread of the bytecode build or a few percent ahead. There the rules and outputs, still bytecode, take most of a tick. No boot raised `MemoryError`. Every effect now holds `MIN_FPS` at 1000 pixels, so the max rises from 250 to 1000.

Before the sweep, a two-boot check at 60 and 250 pixels compared these builds of the same code:

| Native modules | fire 60 / 250 | dark 60 / 250 | lightning 60 / 250 | time 60 / 250 |
|---|---:|---:|---:|---:|
| None (bytecode, the control) | 9.4 / 2.8 | 22.1 / 8.0 | 16.2 / 6.2 | 17.1 / 6.7 |
| `effects/layers`, `effects/palette.py` | 11.7 / 4.0 | 25.7 / 9.8 | 16.9 / 6.5 | 18.6 / 7.7 |
| The same, plus `engine/effects` | 12.6 / 4.3 | 26.5 / 10.2 | 17.1 / 6.7 | 18.8 / 7.7 |
| `effects`, `engine/effects` (this build) | 18.0 / 8.6 | 27.0 / 10.6 | 18.0 / 7.2 | 19.7 / 8.3 |
| Every module but `packs/` that compiles native | 19.3 / 10.4 | 23.0 / 10.2 | 15.2 / 7.0 | 15.8 / 7.5 |
| Every module that compiles native | did not boot | | | |

The control's 60-pixel rates for `lightning` and `time` ran 3-4% below the internal-SRAM sweep's, as that section's own two-boot check did, so compare the rows with each other, not with the sweeps.

The modules outside `effects/layers` matter to `fire`: native `effects/value.py`, `effects/level.py` and the rest of `effects/` doubled its rate at 250 pixels. Going further, to every module but the packs, helped `fire` a little more but slowed the other three effects by 15-20% at 60 pixels. That build's native code totals 352 KB, though a boot imports only part of it, and it raised no `MemoryError`.

Compiling every module doesn't work:

- **The all-native build doesn't boot.** The pack loader finds items by file stem, so it read `packs/scenes/benchmark/rules/__init__.armv7emsp.mpy` as a module named `__init__.armv7emsp`, and the import failed.
- **Ten modules can't be compiled native at all.** mpy-cross stops on `raise ... from ...` with `NotImplementedError: native raise`.

| Effect | Pixels | Mean FPS | Spread (min-max) | Change from internal SRAM | Change from 10.3.2 |
|---|---:|---:|---:|---:|---:|
| fire | 24 | 20.8 | 20.3-21.7 | +43% | +7% |
| fire | 60 | 18.0 | 17.4-18.4 | +96% | +62% |
| fire | 120 | 12.8 | 12.7-13.0 | +146% | +110% |
| fire | 250 | 8.6 | 8.5-8.8 | +197% | +48% |
| fire | 500 | 5.3 | 5.2-5.4 | new | +6% |
| fire | 1000 | 3.0 | 3.0-3.1 | new | new |
| dark | 24 | 36.4 | 36.1-37.0 | +8% | +97% |
| dark | 60 | 26.1 | 25.5-26.5 | +15% | +75% |
| dark | 120 | 18.0 | 17.7-18.2 | +28% | +54% |
| dark | 250 | 10.6 | 10.4-10.8 | +31% | +32% |
| dark | 500 | 6.2 | 6.1-6.2 | new | +22% |
| dark | 1000 | 3.3 | 3.2-3.4 | new | new |
| lightning | 24 | 23.8 | 23.5-24.4 | -1% | +37% |
| lightning | 60 | 17.3 | 17.1-17.4 | +3% | +26% |
| lightning | 120 | 11.9 | 11.9-12.0 | +10% | +13% |
| lightning | 250 | 7.2 | 7.1-7.3 | +14% | +6% |
| lightning | 500 | 4.0 | 4.0-4.1 | new | -2% |
| lightning | 1000 | 2.3 | 2.2-2.4 | new | new |
| time | 24 | 24.8 | 24.4-25.6 | -1% | +38% |
| time | 60 | 18.8 | 18.6-18.9 | +6% | +29% |
| time | 120 | 13.4 | 13.3-13.5 | +15% | +17% |
| time | 250 | 8.3 | 8.2-8.4 | +20% | +6% |
| time | 500 | 4.8 | 4.8-4.8 | new | -2% |
| time | 1000 | 2.7 | 2.6-2.8 | new | new |

Max: 1000 px, up from 250 px, and from 500 px on 10.3.2.

## Pimoroni Pico Plus 2 (RP2350B), CircuitPython 11.0.0, 1e37be15, compiled .mpy, internal SRAM

Measured 2026-12-11 on the same board, `aura-device.json` and libraries as the 11.0.0 section below. The one change: `app/run_scene.py` imports the app, builds the hardware and runs the scene inside `microcontroller.internal_memory`, so the heap the device uses sits in internal SRAM rather than PSRAM. Verdict: keep it.

Every effect is faster than on plain 11.0.0 at every pixel count, by more than the spread of either build: 16-48% for `fire` and 27-94% for the others. `dark`, `lightning` and `time` now beat 10.3.2 up to 120 pixels, and come within 12% of it at 250. No boot raised `MemoryError`, including at 500 and 1000 pixels. After the boot at the board's own 75 pixels, the heap held 146 KB, and the largest `bytearray` that internal SRAM could still take was 234 KB. That is the benchmark scene's margin only: inside the block a full SRAM raises `MemoryError` rather than spilling into PSRAM, so a much larger scene, or a driver that needs a large SRAM buffer, can run out.

Placing only the scene's ticks in internal SRAM, after the imports and the hardware, was a smaller win in a two-boot check against the same build without the block: 2-8% at 60 pixels and 8-15% at 250, where opening the block in `code.py`, around every import, gained 27-42% at 60. That check's 60-pixel rates ran below the full sweep's, so take the two-boot figures as a comparison between placements only. 11.0.0 runs imported bytecode in place from flash, so the bytecode itself does not move. What the imports create does: function objects, class and module dicts, and constant tables. The likely explanation is that the tick reads these as often as the frame state, so the imports go inside the block too.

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
