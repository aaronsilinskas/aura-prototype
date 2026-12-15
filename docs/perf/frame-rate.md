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

## Pimoroni Pico Plus 2 (RP2350B), CircuitPython 11.0.0, 61adc29c, per-frame effects API (#1547)

Measured 2026-12-13 on the same board, `aura-device.json` and libraries as the sections below, IR on. This is the spike's per-frame design, built for real across tickets #1549-#1557. A layer writes or adds a whole frame (`fill`, `add_to`), and the per-pixel `sample` method is gone, with no fallback. The merge scales a color by integer multiply-shift where `_scale_color` used to, and skips the scale at brightness 1.0. Every ticket that changes frames keeps the frame hashes that #1549 recorded.

Each ticket ran its build between two controls in the same session: the spec branch before the ticket, run before and after the build. Every run is 2 boots, at 24, 60 and 250 pixels. The two controls agree within 2.9% on every row, except `lightning` at 250 pixels, which drifts up to 5.6% (#1551) and 5.2% (#1555).

**Gain from each ticket**, against the mean of its two controls, at 24 / 60 / 250 pixels:

| Ticket | Change | fire | dark | lightning | time |
|---|---|---:|---:|---:|---:|
| #1550 | Raw pixel list, merge fast path, integer brightness, slice copy | +18 / +29 / +49% | +14 / +22 / +34% | +14 / +20 / +26% | +16 / +23 / +32% |
| #1550, brightness 0.5 | The same, with the benchmark's effects at brightness 0.5 | +15 / +23 / +37% | +14 / +20 / +28% | +12 / +15 / +23% | +13 / +18 / +25% |
| #1553 | Effect pack option declarations | +1 / +0 / +1% | -3 / -2 / -2% | +1 / +3 / +2% | +2 / +2 / +3% |
| #1554 | Scene-local option declarations, wrapper and lobby checks | +0 / +0 / -0% | -0 / -1 / -5% | -0 / -0 / +0% | +0 / +0 / +1% |
| #1551 | Per-frame fire and lightning, bolt layer native | +6 / +12 / +25% | +2 / +5 / +3% | +40 / +81 / +178% | -0 / -1 / -1% |
| #1552 | Sparkle scatter for dark, per-frame pulse | +0 / +0 / -0% | +35 / +84 / +299% | +0 / +1 / -1% | +0 / -0 / +0% |
| #1555 | `EffectReceipt.set_option` for live options | +0 / +0 / +0% | +0 / -3 / -1% | +0 / -0 / -0% | -1 / -1 / -1% |
| #1556 | Per-frame time, shapes and scroll; `sample` removed | +0 / -0 / +0% | +0 / +0 / +0% | -0 / -0 / -2% | +23 / +46 / +87% |
| #1557 | Progress bars move through `set_option` | -0 / -0 / +0% | +0 / -0 / -0% | -0 / +0 / +1% | +0 / +0 / +0% |

- The tickets are in the order they joined the spec branch.
- **The integer brightness path's baseline** is the brightness 0.5 row: +12% to +37%. Its control is one run at brightness 0.5, not two. At brightness 0.5 every frame takes the integer scale, so this row measures that path and not the skip at 1.0.
- **No declaration or update ticket regresses by more than 5%.** The worst row is `dark` at 250 pixels in #1554, at -5% (18.3 against a control mean of 19.2). That is noise: `dark` is the random sparkle effect, and its controls in the same session spread from 18.8 to 19.6.
- **#1556 has one control at 60 and 250 pixels.** Its second control finished 24 pixels only (within 0.5% of the first), and its 60-pixel boot ended without a result when the host slept.

**End state.** The spec's base is `main` (4b072abe), measured as #1550's first control. That control ran 22279fd6, which adds only the frame-hash tests to `main`. No single run measured the spec branch's tip. #1557's build lacks #1556, so `time` comes from #1556's build; the other three effects come from #1557's build, which #1556 doesn't change by more than 2%. The spike's build with all four changes is in the section below.

| Effect | Pixels | Spec base | End state | Change | Spike, all four |
|---|---:|---:|---:|---:|---:|
| fire | 24 | 101.9 | 127.3 | +25% | 127.7 |
| fire | 60 | 68.4 | 98.8 | +45% | 99.1 |
| fire | 250 | 25.3 | 46.8 | +85% | 47.0 |
| dark | 24 | 89.1 | 135.6 | +52% | 142.2 |
| dark | 60 | 55.1 | 129.7 | +135% | 135.9 |
| dark | 250 | 19.1 | 107.1 | +460% | 112.2 |
| lightning | 24 | 74.2 | 117.2 | +58% | 118.2 |
| lightning | 60 | 44.0 | 94.4 | +115% | 95.7 |
| lightning | 250 | 13.9 | 47.8 | +245% | 49.2 |
| time | 24 | 83.2 | 116.8 | +40% | 95.5 |
| time | 60 | 51.5 | 90.1 | +75% | 62.6 |
| time | 250 | 17.0 | 40.9 | +141% | 22.2 |

`fire`, `dark` and `lightning` end within 5% of the spike's frame rates. `time` ends well ahead of the spike, which left its renderer and layers per pixel. Only 24, 60 and 250 pixels were run, so the max isn't remeasured.

## Pimoroni Pico Plus 2 (RP2350B), CircuitPython 11.0.0, spike on 700616d7, per-frame layers, merge fast path, slice copy, sparkle scatter

Measured 2026-12-13 on the same board, `aura-device.json` and libraries as the section below, IR on. This is a throwaway spike for #1518, not a merged build: it measures which parts of a per-frame effects API pay, before the API is designed. Four changes were measured one at a time, each on top of the one before:

1. **Per-frame layers.** A layer writes or adds a whole frame of intensities into a float list that the renderer owns (`fill`, `add_to`). The renderer then maps that list through the palette's table in one loop. By default these methods call `sample` once a pixel. `FlameLayer` and lightning's bolt override them. A second build moved the bolt out of the pack, so it compiles native.
2. **Merge fast path.** At brightness 1.0, `SplitMerge` leaves the first part where it is and copies list to list, rather than scaling every pixel by 1.0.
3. **Slice copy.** `NeoPixelEffectOutput` writes each segment to the strip with one slice assignment.
4. **Sparkle scatter.** `SparkleLayer` adds each lit sparkle to the pixels within one pixel of it, rather than every pixel scanning every sparkle.

The builds are commits on a throwaway local spike branch: `bbfc1524`, `0175eb8e` (bolt native), `ffe1375e`, `317dd519` and `958bc577`. The timed builds below are `0ee4e785` (control) and `64b65c4d` (all four).

Each change renders the same frames as `main`, bit for bit. A host script rendered every benchmark effect for 300 frames at three levels and three counts, and compared the hashes. The control is `main` (700616d7), run before and after the steps in the same session. Its two runs agree within 1.9% on every row. Every run is 2 boots, at 24, 60 and 250 pixels.

| Effect | Pixels | Control | Per-frame layers | Bolt native | Merge fast path | Slice copy | Sparkle scatter | Change, all four |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| fire | 24 | 102.2 | 107.7 | 107.3 | 119.9 | 127.8 | 127.7 | +25% |
| fire | 60 | 68.5 | 75.0 | 75.0 | 90.5 | 99.1 | 99.1 | +45% |
| fire | 250 | 25.2 | 29.1 | 29.1 | 40.3 | 47.0 | 47.0 | +86% |
| dark | 24 | 88.7 | 90.3 | 89.8 | 99.2 | 105.0 | 142.2 | +60% |
| dark | 60 | 56.4 | 57.0 | 57.6 | 67.0 | 73.0 | 135.9 | +141% |
| dark | 250 | 18.7 | 19.9 | 19.7 | 23.6 | 27.9 | 112.2 | +500% |
| lightning | 24 | 73.7 | 97.1 | 100.6 | 112.0 | 119.1 | 118.2 | +60% |
| lightning | 60 | 43.7 | 67.8 | 72.7 | 87.1 | 95.7 | 95.7 | +119% |
| lightning | 250 | 13.6 | 26.5 | 29.1 | 41.5 | 48.2 | 49.2 | +262% |
| time | 24 | 83.2 | 83.6 | 83.3 | 90.7 | 95.5 | 95.5 | +15% |
| time | 60 | 51.6 | 52.0 | 51.7 | 58.7 | 62.5 | 62.6 | +21% |
| time | 250 | 17.0 | 17.2 | 17.0 | 20.4 | 22.2 | 22.2 | +31% |

**Where the time went.** A throwaway build timed each stage of `EffectManager.update` at 60 pixels:

| Stage, µs per tick | fire, control | fire, all four | dark, control | dark, all four |
|---|---:|---:|---:|---:|
| Effect `update` | 1914 | 1930 | 226 | 224 |
| Render | 3336 | 1979 | 8355 | 954 |
| Merge | 2420 | 137 | 2427 | 123 |
| Copy to the strips | 1308 | 337 | 1306 | 331 |
| Show, both strips | 441 | 435 | 435 | 429 |

- **The merge cost more than fire's render did after the change.** Scaling every pixel by 1.0, through `PixelBuffer`'s special methods and `_scale_color`, took about 40 µs a pixel in native code. No shipped effect sets a brightness below 1.0.
- **Most of the per-frame gain is in the layer's own loop.** With only the renderer converted, `dark` gained 1-6%. With `SparkleLayer`'s scatter, `dark`'s cost per pixel fell from 188 to 8 µs.
- **The fixed cost doesn't move.** It stays at about 6.3-7.4 ms a frame. Every change cut the cost per pixel. At 60 pixels, that is now 30-35% of a `fire` or `lightning` frame, against 55-70% before.
- `time` gained only from the merge and the copy. Its renderer and layers stayed per pixel, so it is now the slowest of the four.

The timed build adds about 4% to a tick, and ran 1 boot. Only 24, 60 and 250 pixels were run, so the max isn't remeasured. Not measured: a third boot, the real layout (75 + 24 px), a merge at brightness below 1.0, and the SRAM that the extra float lists take.

## Pimoroni Pico Plus 2 (RP2350B), CircuitPython 11.0.0, ad570a75, native .mpy for effects, internal SRAM, 30 s settle, PIO IR reader, collect every 30 ticks, DMA NeoPixel output

Measured 2026-12-12 on the same board, `aura-device.json` and libraries as the section below, IR on. The one change (#1519): on RP2040/RP2350 each NeoPixel strip is driven by `PioNeoPixel` (`hardware/circuitpython/pio_neopixel.py`), whose `show()` copies the frame into one of two buffers, queues it to the strip's own PIO state machine with `background_write`, and returns. Other boards keep the stock `neopixel` driver. Verdict: keep it.

The control is `main` before this change (78869807, the section below's build), run again in the same session. Every run is 2 boots. The **real layout** is the board's own `aura-device.json`: 75 pixels on `GP16` and 24 on `GP17`, so the benchmark plays on 15 pixels of the first strip while both strips are shown every tick. The sweep rows resize the first strip; the 24-pixel `GP17` strip stays, so they show that many pixels plus 24.

**Measured first: what `show()` cost.** A throwaway build, not committed, timed every strip's `show()` in the control build:

| Layout | `show()` per tick, both strips | Share of the tick |
|---|---:|---:|
| Real layout (75 + 24 px) | 4.2-4.5 ms | 26-31% |
| 24 + 24 px | 2.4-2.7 ms | 16-20% |
| 60 + 24 px | 3.8-4.0 ms | 14-21% |
| 250 + 24 px | 9.5 ms | 11-19% |

That is well over the 5% of a frame on the real layout that #1519 set as the bar for building, so it was built. The stock driver costs more than the 30 µs a pixel its data takes: CircuitPython's RP2 `neopixel_write` builds a state machine for each write, waits for the TX FIFO to drain, and holds the next write back until two of its 1/1024 s ticks have passed (1-2 ms), so the second strip of a tick waits out that gap.

**After.** Both strips' `show()` together take 190-260 µs on the real layout when the previous frame has finished, and allocate nothing; a tick waits only if it asks for a frame before the strip has taken the one before last. Two shows called back to back take 2.6 ms, the 75-pixel strip's frame plus its reset gap. The board booted with its three IR receivers, three emitters, I2S audio and both strips each holding a state machine, with no error.

| Effect | Pixels | Control | This build | Spread, this build (min-max) | Change |
|---|---:|---:|---:|---:|---:|
| fire | real layout | 71.4 | 104.9 | 104.9-104.9 | +47% |
| fire | 24 | 82.9 | 102.7 | 102.7-102.7 | +24% |
| fire | 60 | 55.6 | 68.0 | 68.0-68.0 | +22% |
| fire | 250 | 20.4 | 25.2 | 25.2-25.2 | +24% |
| dark | real layout | 69.7 | 97.7 | 97.2-98.2 | +40% |
| dark | 24 | 72.2 | 88.8 | 87.8-89.9 | +23% |
| dark | 60 | 46.0 | 55.8 | 55.4-56.1 | +21% |
| dark | 250 | 16.0 | 18.9 | 18.6-19.1 | +18% |
| lightning | real layout | 63.2 | 83.8 | 83.6-83.9 | +33% |
| lightning | 24 | 62.6 | 74.1 | 73.4-74.8 | +18% |
| lightning | 60 | 37.9 | 42.7 | 42.6-42.7 | +13% |
| lightning | 250 | 12.4 | 13.7 | 13.7-13.7 | +10% |
| time | real layout | 67.4 | 92.6 | 92.5-92.6 | +37% |
| time | 24 | 69.5 | 83.8 | 83.8-83.9 | +21% |
| time | 60 | 43.4 | 51.2 | 51.2-51.2 | +18% |
| time | 250 | 14.9 | 17.0 | 17.0-17.0 | +14% |

The control's spread was at most 1.0 FPS on any row. Only 24, 60 and 250 pixels and the real layout were run, so the max isn't remeasured.

**Not measured on the board: the waveform.** There is no logic analyser on the measuring host. A PIO emulator ran the program on two frames queued back to back and decoded both bit for bit, with highs of 250 ns for a 0 and 875 ns for a 1, a 1.25 µs bit and a 386 µs low gap between the frames. A visual check stood in for one (2026-12-13): each strip's first quarter black, the rest one colour, rewritten about 175 times a second under a stress read and a `gc.collect()` every 30 loops. A frame that latched early would flash in the black section. Slow-motion video at 60 fps showed no flashes, and `show()` stayed at 261-264 µs for 5 minutes. The single-purpose script was removed before merge.

## Pimoroni Pico Plus 2 (RP2350B), CircuitPython 11.0.0, 000812fd, native .mpy for effects, internal SRAM, 30 s settle, PIO IR reader, collect every 30 ticks

Measured 2026-12-12 on the same board, `aura-device.json` and libraries as the section below. The one change: `app/run_scene.py` calls `gc.collect()` once every 30 ticks instead of after every tick. Verdict: keep it.

Every column ran with the 30 s settle, at 24, 60 and 250 pixels, 2 boots each. The control is `main` before this change (bee7de78, the section below's build), run again in the same session. "IR off" sets `ir.enabled` to `false`.

**Why `lightning` slowed whenever IR was on (#1541).** The time went to the collector, not to IR or to `lightning`'s own work:

- **The collection doubled, nothing else changed.** A throwaway build, not committed, timed each part of the tick at 60 pixels. With IR off and on, `lightning`'s render took the same 12 ms a tick, and the rest of the tick was within 0.3 ms. The per-tick `gc.collect()` took 8.9 ms with IR off and 18.3 ms with IR on. During `dark` it took 8.6-9.0 ms either way. So the gap isn't in what IR declares to the scene (its capabilities), in where its PIO and DMA run, or in `lightning`'s rendering.
- **What doubles it.** CircuitPython's collector marks with a 64-entry stack (`MICROPY_ALLOC_GC_STACK_SIZE`, in `py/gc.c`). When the blocks it still has to visit outgrow that stack, it sets an overflow flag, and `gc_deal_with_stack_overflow` then rescans every marked block in the heap: a second mark pass, about as long as the first.
- **Forcing an overflow reproduces it.** During `dark` with IR on, keeping one list of 200 new empty lists alive took the collection from 9.0 to 18.6 ms; a list of 40 left it at 9.0. During `lightning`, already at 18.3 ms, the same 200-list added only 0.9 ms. So an overflow costs one extra pass, whatever overflows.
- **Which block overflows wasn't pinned down.** Whether the stack overflows depends on the order the marker reaches blocks. A declared `ir` section adds objects, whether it has emitters only or receivers only, and that tips `lightning`'s object graph over the limit. It isn't particular to `lightning` or to IR: any scene whose graph overflows pays the second pass, so a real scene that strikes `lightning` pays it only if its own graph overflows. That wasn't measured.
- **Not allocation.** Floats on this port are not heap objects (`MICROPY_OBJ_REPR_C`), so `lightning`'s float math doesn't feed the collector, and the heap left after each collection grew by the same 7 KB from `dark` to `lightning` with IR off and on.

**The change.** A collection costs the same as before, about 9 ms, or 18 ms when the graph overflows, but a tick pays it once in 30 instead of every time. 30 is about once a second at 30 FPS; no other interval was measured. The longest tick doesn't shrink: one tick in 30 still carries the collection. Between collections, CircuitPython's own collector runs if an allocation finds internal SRAM full. No benchmark boot raised `MemoryError`; a scene left running for many minutes wasn't tried.

**This sweep.** With IR on, every effect gains 16-133% over the control, most on short strips, where the collection was a larger share of the tick. `lightning`'s cost from IR falls from 11-29% to 2-3%, in line with the other effects, which lose 0-5% to IR in both builds.

| Effect | Pixels | Control, IR off | Control, IR on | This build, IR off | This build, IR on | Spread, IR on (min-max) | Change from control, IR on | IR's cost, control | IR's cost, this build |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| fire | 24 | 48.7 | 46.5 | 83.1 | 82.8 | 82.8-82.9 | +78% | 5% | 0% |
| fire | 60 | 37.1 | 36.5 | 55.8 | 54.8 | 54.8-54.9 | +50% | 2% | 2% |
| fire | 250 | 17.5 | 17.2 | 20.6 | 20.4 | 20.4-20.4 | +19% | 2% | 1% |
| dark | 24 | 44.3 | 42.9 | 75.1 | 72.0 | 71.8-72.3 | +68% | 3% | 4% |
| dark | 60 | 32.9 | 32.4 | 47.4 | 46.7 | 46.5-46.9 | +44% | 2% | 1% |
| dark | 250 | 14.2 | 13.9 | 16.2 | 16.1 | 15.8-16.4 | +16% | 2% | 1% |
| lightning | 24 | 41.0 | 29.2 | 63.9 | 61.8 | 61.6-61.9 | +112% | 29% | 3% |
| lightning | 60 | 28.9 | 22.6 | 37.7 | 36.9 | 36.8-37.0 | +63% | 22% | 2% |
| lightning | 250 | 11.6 | 10.3 | 12.1 | 11.9 | 11.9-12.0 | +16% | 11% | 2% |
| time | 24 | 31.0 | 29.8 | 70.0 | 69.5 | 69.5-69.5 | +133% | 4% | 1% |
| time | 60 | 24.4 | 23.8 | 45.1 | 43.2 | 43.2-43.2 | +82% | 2% | 4% |
| time | 250 | 11.8 | 11.6 | 14.9 | 14.9 | 14.9-14.9 | +28% | 2% | 0% |

Only 24, 60 and 250 pixels were run, so the max isn't remeasured.

## Pimoroni Pico Plus 2 (RP2350B), CircuitPython 11.0.0, 91422af3, native .mpy for effects, internal SRAM, 30 s settle, PIO IR reader

Measured 2026-12-11 on the same board, `aura-device.json` and libraries as the sections below, with its three IR receivers (`GP9`, `GP10`, `GP28`) and three emitters. Two changes, both in the IR receive path (#1539). On RP2040/RP2350, `PioPulseReader` times each IR pulse in a PIO state machine and DMA writes one word per edge into a ring, in place of `pulseio.PulseIn`. An idle transmitter's per-tick poll makes one busy check instead of three calls. Verdict: keep both.

Every column ran with the 30 s settle, at 24, 60 and 250 pixels, 2 boots each. The control is `main` before this change (43318a26), which also has native `effects/` and the `FlameLayer` change, so compare with its columns here, not with the section below. "IR off" sets `ir.enabled` to `false`.

**Where IR's time went.** A throwaway on-device microbenchmark (in this change's history) timed each part:

- **Reading pulses: most of it, and in the firmware.** On the RP2350, `PulseIn` samples its pin at 1 MHz and interrupts the CPU every 32 samples to count run lengths in C (`ports/raspberrypi/common-hal/pulseio/PulseIn.c`), whether or not anything is sent. A fixed empty loop took 1.818 µs a pass with no reader open, 1.898 with one `PulseIn`, 1.990 with two and 2.095 with three: each receiver takes about 5% of the CPU, 15% for the board's three. With three `PioPulseReader`s open it took 1.816-1.819 µs, the same as none.
- **The Python per tick: about 1.5% of a 30 ms tick before this change, 0.7% after.** Microseconds per call, best of 5 rounds, with no pulses waiting. The `PulseIn` columns also pay the 15%. The PIO column is faster than that explains even on parts the reader doesn't touch, such as the transmitter poll, so read the columns as one run each, not as exact costs.

| Part of the IR tick | `PulseIn`, before | `PulseIn`, idle poll trimmed | PIO reader, idle poll trimmed |
|---|---:|---:|---:|
| `InfraredTransceiver.update` (3 transmitter polls, then receive) | 482 | 319 | 206 |
| One transmitter poll (`busy`) | 88 | 58 | 38 |
| **IR multi-receiver** `receive` (3 readers, nothing waiting) | 144 | 135 | 100 |
| One `read_pulse`, nothing waiting | 23 | 23 | 19 |
| **IR transmit gate** `should_discard` | 20 | 19 | 13 |
| **Drain-but-discard**, nothing waiting | 493 | 484 | 382 |
| `update` drain-discarding one 67-pulse frame | 1282 | 1160 | 885 |
| **IR receive-path telemetry** `telemetry_line`, unchanged | 1084 | 1119 | 900 |

- Drain-but-discard runs only while the device transmits, and the telemetry line once a second, so neither is a per-frame cost.
- **Decoding is costly but rare.** One 67-pulse Aura frame reaching all three readers' decoders in one `receive` takes 25.9 ms, about 130 µs a pulse per reader. It is paid only on the tick a shot arrives, so it stays.
- No reader caught any pulse in 5 s with nothing sending, and none caught the board's own line emitter, so these figures carry no noise or self-echo.

A demodulated Aura frame played into a `PioPulseReader` by a second state machine came back with every duration 1-3 µs long, about what the generating state machine's own instructions add, against the decoder's 250 µs tolerance, and decoded to its payload. The **Tag protocol** and every decoder are unchanged.

**This sweep.** The PIO reader recovers 77-100% of IR's cost for `fire`, `dark` and `time`, and every effect gains 17-33% over the control. `lightning` gains as much, but stays well below IR off: 26-55% recovered. Its gap isn't in the receive path. With the receivers removed and the emitters kept, `lightning` ran at 22.4 FPS at 60 pixels. With the emitters removed and the receivers kept, it ran at 21.6, and with audio off and IR on at 22.2, against 28.9 with IR off. So any `ir` section costs `lightning` about 11 ms a frame at 60 pixels, while the other effects lose under 2% with the receivers gone. The `collect every 30 ticks` section explains why (#1541).

| Effect | Pixels | IR off | IR on, `PulseIn` (control) | IR on, PIO reader (this build) | Spread (min-max) | Change from control | Share of IR's cost recovered |
|---|---:|---:|---:|---:|---:|---:|---:|
| fire | 24 | 48.7 | 39.2 | 46.5 | 46.5-46.5 | +19% | 77% |
| fire | 60 | 37.0 | 29.8 | 36.5 | 36.5-36.5 | +22% | 93% |
| fire | 250 | 17.5 | 13.4 | 17.2 | 17.2-17.3 | +28% | 93% |
| dark | 24 | 44.1 | 36.5 | 42.8 | 42.8-42.9 | +17% | 83% |
| dark | 60 | 33.1 | 26.7 | 32.5 | 32.4-32.5 | +22% | 91% |
| dark | 250 | 13.9 | 10.8 | 13.8 | 13.5-14.0 | +28% | 97% |
| lightning | 24 | 41.2 | 24.1 | 28.5 | 28.5-28.5 | +18% | 26% |
| lightning | 60 | 28.9 | 17.9 | 21.8 | 21.7-21.8 | +22% | 35% |
| lightning | 250 | 11.4 | 7.6 | 9.7 | 9.7-9.7 | +28% | 55% |
| time | 24 | 31.0 | 24.9 | 29.9 | 29.8-30.0 | +20% | 82% |
| time | 60 | 24.4 | 19.3 | 23.8 | 23.8-23.8 | +23% | 88% |
| time | 250 | 11.6 | 8.7 | 11.6 | 11.6-11.6 | +33% | 100% |

Only 24, 60 and 250 pixels were run, so the max isn't remeasured.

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
