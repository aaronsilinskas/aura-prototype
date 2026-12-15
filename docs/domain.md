# Domain: aura-prototype

## What this project is

`aura-prototype` is the Python/CircuitPython/MicroPython animation and game-logic engine for the **Aura** live-action game platform. Aura is a physical magic game played with custom props (wands, targets, tokens) powered by microcontrollers.

This repo implements:
- A composable LED animation engine (`effects/`) that runs on both CPython and CircuitPython
- Game rules for a magic system built around elements
- An event-driven game engine (`engine/`)
- Spell and aura logic (`magic/`)

Full game and hardware design lives in the maintainer's private Obsidian vault (contributors won't have it). Key references for agents that do:
- `Overview/Magic System.md` — element definitions, buffs/debuffs, spell mechanics
- `Overview/Design Principles.md` — core game design goals
- `Reference/Props and Hardware.md` — physical device inventory

---

## Module layout

```
effects/          Animation engine (CircuitPython-safe)
  effect.py       Effect and its modalities, effect config and verbs, clip and haptic values
  palette.py      Palettes
  shape.py        Shape functions
  level.py        The **Effect Level**'s range and its one read
  value.py        Dynamic values and generators
  layers/         **Layer** base class, the layers and the **Renderers**

engine/           Event-driven game loop (CircuitPython/MicroPython-safe)
  engine.py       GameRule
  state.py        GameState, the rule-facing seams, scopes and merge-strategy base
  scene.py        Scene records, registries and SceneManager
  scene_runtime.py SceneRuntime, built from a PackCatalog
  phase.py        Phase keys, machine, slots and rules
  events.py       Events and event groups
  timer.py        Timer
  lerp.py         The one level interpolation, for Game and Effect Levels
  packs.py        Pack registries and the lookup-time error family
  pack_catalog.py The pack scan, PackCatalog and the scan-time error family
  scan_error.py   PackScanError base, kept apart so capabilities.py stays importable by hardware
  capabilities.py Capability vocabulary, the Capabilities view and the Capability errors
  settings.py     Settings view, Setting and Effect option declaration parsing, Setting resolution
  effect_options.py The check of a rule's **Effect options** at `set_effect`/`add_effect` and at `set_option` (`LiveOptions`), and `EffectOptionError`
  version.py      Pack MAJOR.MINOR parsing
  _path.py        Path helpers and the one stem rule for files on disk, for runtimes without `os.path`
  input.py        Input readings and input events
  namespace.py    The **Active scene namespace** and its name-resolution errors
  network.py      Network events and the IR emitter vocabulary
  log.py          Board-free, tag-prefixed line logger with an injectable sink
  effects/
    admin.py      EffectAdmin and SceneView (the scene-transition face; hardware can't reach it)
    builder.py    Effect builders
    manager.py    EffectManager
    output.py     EffectOutput, the abstract hardware output port
    merge.py      The two merge strategies

magic/            Spell and aura game logic (CircuitPython/MicroPython-safe)
  aura.py         Auras, spells and aura events
  caster.py       Casters and cast types
  values.py       Modifiable values, durations and counters
  spell/          Individual spell implementations

packs/            Game-specific packs loaded at runtime (CircuitPython/MicroPython-safe)
  effects/        Shared, versioned effect packs (basic, elements) — each with an effects.json manifest
  rules/          Shared, versioned rule packs, each with a rules.json manifest
  scenes/         Scene definitions; each has a scene.json and optional scene-local
                  effects/, rules/ and sounds/ subdirs

hardware/         Hardware abstraction layer
  circuitpython/  CircuitPython drivers and the device-only entry point that runs the
                  **Device assembly** (device_builder)
  shared/         Hardware-agnostic, board-free parts: the Device assembly, device config,
                  storage and state, IR and radio subsystems, SD-sync protocol
  simulated/      Test-only **Simulated device** and its `DeviceParts` adapter; never deployed

app/              Composition layer — the one place allowed to import both the engine's
                  runtime machinery and hardware.* together
  scene_composition.py  The **Scene boot**, board-free and CPython-testable; shared by
                        the device and the **Simulated device**
  run_scene.py          The device-only entry point: bring-up, then the boot's tick in a loop
                        with a periodic collection, all inside internal SRAM
  simulation/           Test-only **Simulation test harness**; never deployed

examples/         Runnable CircuitPython entry points; deploy-watch's flash targets

scripts/          Deploy and maintenance scripts (CPython-only)

typings/          Local type stubs for device-only driver libraries, read by mypy

electronics/      PCB design source (KiCad), not Python; outside the module layering below
```

### Module layering

The `engine` ↔ `hardware` boundary is one-way and enforced by `import-linter`
(`[tool.importlinter]` in `pyproject.toml`, run via the `lint-imports`
pre-commit hook on every commit):

- `engine` must never import `hardware` or `app` (total, one-way).
- `hardware` must never import engine runtime machinery — `engine.engine`,
  `engine.scene`, `engine.scene_runtime`, `engine.packs`, `engine.namespace`,
  `engine.timer`, `engine.effects.admin`, `engine.effects.manager`. Hardware never resolves effect or clip names; it
  plays the path on each event's resolved clip (ADR-0002).
- `app/` is the sole sanctioned crossing point: the one place allowed to
  import both the engine's runtime machinery and `hardware.*` together (see
  **Composition layer (app/)** in `GLOSSARY.md`).
- No shipped module may import the test-only `app.simulation` or
  `hardware.simulated`; only `tests/` packages may. The **Ship list**
  (`scripts/ship_list.py`) leaves both directories out, so they never
  reach a device.
- The **Scene boot** (`app.scene_composition`) must not import
  `hardware.circuitpython` or the CircuitPython-only modules that package
  imports (`board`, `microcontroller`, the `adafruit_*` drivers and others),
  even indirectly: it also boots the **Simulated device** under CPython.
- No device package (`effects`, `engine`, `magic`, `packs`, `hardware`, `app`)
  may import `scripts`, which is CPython-only and never ships.

---

## Key types and relationships

A map of where the major types live. Authoritative term meanings are in [`GLOSSARY.md`](../GLOSSARY.md), not restated here.

| Type | Lives in | Role |
|------|----------|------|
| `EffectConfig` | `effects/effect.py` | Resolution, options, and listeners for one render pass |
| `PixelBuffer` | `effects/effect.py` | List-backed in-memory pixel buffer of packed RGB values; its `raw` list is the engine's internal pixel seam |
| `EffectVerb` | `effects/effect.py` | Key for an effect's clips and patterns; the engine owns `START`/`STOP`, and each effect declares its own custom verbs |
| `Effect` | `effects/effect.py` | The **Effect**; builders return plain instances |
| `Layer` | `effects/layers/layer.py` | Base class of every **Layer**: each layer implements `add_to`, which adds to a frame of values; the default `fill` zeroes the frame, then adds |
| `BoltLayer` / `BreezeLayer` | `effects/layers/bolt_layer.py`, `effects/layers/breeze_layer.py` | Lightning's bolt and air's breeze, generic layers kept in `effects.layers` so they compile native |
| `ScrollableLayer` | `effects/layers/layer.py` | A `Layer` that can also fill or add to a frame with its positions shifted, which `ScrollLayer` needs (`FlameLayer`, `ShapeLayer`); its default `add_to` adds with no shift |
| `Scroll` | `effects/layers/scroll.py` | Base class of the position scroll helpers; `ScrollLayer` reads its `offset` once a frame |
| `LayerRenderer` | `effects/layers/renderer.py` | Single-layer `Effect`: the layer fills the renderer's value list, which its palette maps to colors |
| `AddColorsRenderer` | `effects/layers/add_colors_renderer.py` | Composites layers by summing packed RGB colors: each layer fills the renderer's value list, which its own palette adds to the frame |
| `AddSamplesRenderer` | `effects/layers/add_samples_renderer.py` | Composites layers by adding each one's frame to the renderer's value list, then mapping it through a palette |
| `ProgressRenderer` | `effects/layers/progress_renderer.py` | Progress fill in one raw RGB color, no palette; `progress` and `color` are live |
| `Palette` / `PaletteLUT256` | `effects/palette.py` | Maps float [0,1] → packed RGB; `paint` maps a whole frame of values in one call, and `add_paint` adds their colors; the LUT variant is pre-computed |
| `Shape` | `effects/shape.py` | Factory for `EffectShapeFunc` callables (gradient, sine, checkers, …) |
| `EffectControls` | `engine/state.py` | Rule-facing effect seam |
| `EffectAdmin` | `engine/effects/admin.py` | Scene-transition seam, reserved for `SceneManager` |
| `SceneView` | `engine/effects/admin.py` | The **Scene view** each `EffectAdmin` step installs |
| `EffectManager` | `engine/effects/manager.py` | Concrete `EffectControls` + `EffectAdmin`; routes effects to outputs by scope |
| `EffectOutput` | `engine/effects/output.py` | Abstract hardware output port |
| `EffectBuilder` | `engine/effects/builder.py` | Builds one effect item's `Effect`; each effect item exports one as `BUILD` |
| `ComposedEffectBuilder` | `engine/effects/builder.py` | Wrapper `EffectBuilder`: a base effect, named by its qualified name and given fixed options (checked when the namespace first resolves it), plus declared audio and haptic |
| `EffectReceipt` | `engine/state.py` | Handle for a running effect; `stop`, clamped `brightness`/`loudness` controls, and `set_option` for a live **Effect option** |
| `LiveOptions` | `engine/effect_options.py` | A built effect's live options, held by its receipt: checks a `set_option` value against the declaration, then sets it on the effect's pixels |
| `ScopeValue` / `Scope` | `engine/state.py` | Output-agnostic routing keys (see glossary) |
| `NetworkControls` | `engine/state.py` | Rule-facing send-only network seam |
| `ActiveSceneNamespace` | `engine/namespace.py` | The **Active scene namespace** |
| `ResolvedClip` | `effects/effect.py` | A declared `AudioPlaybackConfig` plus its resolved path, carried on `EffectEvent` |
| `GameState` | `engine/state.py` | The **GameState** each rule handler receives |
| `SceneRun` | `engine/state.py` | One run of a scene: its `GameState` and rules; the only dispatcher of the scene's queued events |
| `Capabilities` | `engine/capabilities.py` | Read-only view of the device's **Capabilities** that rules ask |
| `Settings` | `engine/settings.py` | One scene's resolved **Settings**, built by the catalog scan |
| `SettingDeclaration` / `OptionDeclaration` | `engine/settings.py` | One declared **Setting**; an **Effect option**'s declaration adds `min`, `max` and `live` (ADR-0018) |
| `EffectOptionError` | `engine/effect_options.py` | The **EffectOptionError**: `set_effect`/`add_effect` found an undeclared, mistyped or missing required option, or `set_option` one that is not live or mistyped |
| `GameRule` | `engine/engine.py` | Base class of every rule |
| `Scene` | `engine/scene.py` | The **Scene** record, built once by the scan |
| `SceneControls` | `engine/state.py` | Rule-facing scene-transition seam (ADR-0005) |
| `SceneManager` | `engine/scene.py` | The live `SceneControls`: owns the scene stack and drives each transition |
| `SceneRuntime` | `engine/scene_runtime.py` | The **SceneRuntime**: the namespace, `EffectManager` and `SceneManager` as one matched set |
| `SceneReboot` | `engine/state.py` | Board-free port `SceneManager` reboots through; live adapter `DeviceSceneReboot` |
| `PhaseKey` / `PhaseMachine` | `engine/phase.py` | The **PhaseKey** and the **PhaseMachine** |
| `PhaseSlot` | `engine/phase.py` | The **PhaseSlot** |
| `PhaseRule` / `InPhaseRule` | `engine/phase.py` | The **PhaseRule** and the **InPhaseRule** |
| `MergeStrategy` | `engine/state.py` | Per-scope compositing policy; subclasses in `engine/effects/merge.py` |
| `PackRegistry` | `engine/packs.py` | Looks up the items of versioned effect or rule packs by pack and item name; filled only by the catalog |
| `PackCatalog` | `engine/pack_catalog.py` | The **PackCatalog**: the product of one scan of every **Pack root** |
| `SceneRegistry` | `engine/scene.py` | The **SceneRegistry** |
| `UnknownCapabilityError` / `MissingCapabilityError` | `engine/capabilities.py` | The **Capability errors** |
| `EffectOptionDeclarationError` / `ReservedOptionError` | `engine/pack_catalog.py` | **PackScanError**s for a bad Effect option declaration in `effects.json` or `scene.json`, and for one of the reserved `level` |
| `LobbyEntryError` | `engine/pack_catalog.py` | **PackScanError** for a lobby `entries` item that names no effect the scene can reach, or whose options fail its declaration |
| `Event` / `EventGroup` | `engine/events.py` | Named events grouped by category |
| `Timer` | `engine/timer.py` | The **Timer** |
| `Aura` | `magic/aura.py` | A player/object's magic pool + active `Spells` collection |
| `Spell` | `magic/aura.py` | Base class for spells |
| `Spells` | `magic/aura.py` | Collection with lookup by name, tag, or class |
| `AuraEvent` | `magic/aura.py` | Base event routed through active spells; can be canceled |
| `MinMaxValue` | `magic/values.py` | Clamped float with dynamic max (via `ValueWithModifiers`) |
| `ValueWithModifiers` | `magic/values.py` | Base value + temporary multiplier stack |
| `Duration` | `magic/values.py` | Expiry tracker |
| `DeviceConfig` | `hardware/shared/device_config.py` | The validated `aura-device.json`; every pin in it is a `PinRef` |
| `PinRef` | `hardware/shared/device_config.py` | The **Pin reference**; lives with the config so the parser can create it without importing `DeviceParts` |
| `NeoPixelCurrentBudgetConfig` | `hardware/shared/device_config.py` | The `neopixel_current_budget` policy; its math lives in `hardware/shared/neopixel_current_budget.py` |
| `DeviceHardware` | `hardware/shared/device_hardware.py` | Board-free bundle the **Device assembly** returns |
| `assemble_device` | `hardware/shared/device_assembly.py` | The **Device assembly**; reaches hardware only through `DeviceParts` |
| `DeviceParts` | `hardware/shared/device_parts.py` | Port the Device assembly builds each part through; adapters `CircuitPythonParts` (`hardware/circuitpython/circuitpython_parts.py`) and `SimulatedParts` (`hardware/simulated/simulated_parts.py`) |
| `VoicePool` | `hardware/shared/voice_pool.py` | Board-free owner of which **Voice** plays what; evicts the oldest when full |
| `VoiceSink` | `hardware/shared/voice_pool.py` | Port `VoicePool` drives audio hardware through |
| `AudioEffectOutput` | `hardware/circuitpython/audio_output.py` | Live I2S audio `EffectOutput` and `VoiceSink`; plays each event's **Resolved clip** |
| `Drv2605EffectOutput` | `hardware/circuitpython/drv2605_output.py` | Live haptic `EffectOutput` on every scope |
| `NeoPixelEffectOutput` | `hardware/circuitpython/neopixel_output.py` | Live `EffectOutput` for one NeoPixel strip, split into **Segments**; its strip driver is `PioNeoPixel` on RP2040/RP2350 (`pio_neopixel.py`: one PIO state machine per strip, fed double-buffered frames by DMA, so `show()` doesn't block), the stock `neopixel` driver elsewhere |
| `PolledSensor` | `hardware/shared/polled_sensor.py` | The **PolledSensor** |
| `HardwareNetworkControls` | `hardware/shared/network_controls.py` | Concrete, send-only `NetworkControls` adapter |
| `InfraredTransceiver` | `hardware/shared/ir_transceiver.py` | Board-free owner of a device's whole IR subsystem (transmitters, receiver, **IR transmit gate**), exposed as `DeviceHardware.ir` |
| `PulseReader` / `PulseWriter` | `hardware/shared/ir_transport.py` | Ports the **IR transport** reads and writes pulses through; live adapters in `hardware/circuitpython/`: PIO state machines on RP2040/RP2350 (`pio_pulse_reader.py`, `pio_pulse_writer.py`), `pulseio` elsewhere (`infrared_io.py`) |
| `IrTelemetrySnapshot` | `hardware/shared/ir_telemetry.py` | One reading of the **IR receive-path telemetry** |
| `RadioTransport` | `hardware/shared/radio_transport.py` | Board-free half-duplex **Radio** port, one for both directions; live adapter `Rfm69RadioTransport` |
| `Rfm69RadioTransport` | `hardware/circuitpython/rfm69_radio_transport.py` | Live `RadioTransport` over the RFM69 driver |
| `RadioTransceiver` | `hardware/shared/radio_transceiver.py` | Board-free owner of a device's whole **Radio** subsystem, exposed as `DeviceHardware.radio` |
| `build_scene_boot` | `app/scene_composition.py` | The **Scene boot**, the Composition layer's only entry point; shared by `run_scene` and the Simulated device |
| `SceneBoot` | `app/scene_composition.py` | What `build_scene_boot` returns, including the booted scene's `tick` |
| `DeviceSceneReboot` | `hardware/shared/device_reboot.py` | Live `SceneReboot` adapter, wired by `build_scene_boot` |
| `PersistedScene` | `hardware/shared/persisted_scene.py` | Board-free owner of the **Persisted scene** record; a client of the boot's one `DeviceStateStore` (ADR-0009) |
| `DeviceStorage` | `hardware/shared/device_storage.py` | Board-free storage port over a mounted **Card**; tests and the Simulated device run it over a temporary directory |
| `SdCardStorage` | `hardware/circuitpython/sdcard_storage.py` | Live `DeviceStorage` that mounts the SD card |
| `DeviceStateStore` | `hardware/shared/device_state.py` | Board-free, general key/value store over the card's `aura-state.json` (ADR-0009) |
| `SdSyncServer` | `hardware/shared/sd_sync_server.py` | Board-free device side of the SD-sync protocol (ADR-0011) |
| `SdSyncClient` | `scripts/sd_sync_client.py` | Board-free (CPython-only) host side of the SD-sync protocol (ADR-0011) |
| `Transport` (SD sync) | `hardware/shared/sd_sync_protocol.py` | Board-free port `SdSyncClient`/`SdSyncServer` exchange base64-framed lines through (ADR-0011); live adapters `UsbCdcTransport` (device) / `SerialTransport` (host) |
| `LineFramer` | `hardware/shared/sd_sync_protocol.py` | Splits a byte stream into SD-sync frame lines; both live transports frame through it |
| `UsbCdcTransport` | `hardware/circuitpython/usb_cdc_transport.py` | Live device-side `Transport` |
| `SerialTransport` | `scripts/sd_sync_transport.py` | Live host-side `Transport` over a host serial port |
| `find_port` / `SerialChannel` / `PortAutoDetectError` | `scripts/port_auto_detect.py` | **Port auto-detect** |
| `ship_list` / `ShipList` / `ShipEntry` / `governed_mount_files` | `scripts/ship_list.py` | The **Ship list**; `scripts/build.py` stages it and `scripts/deploy.py` syncs it |
| `plan_deploy` / `DeployPlan` / `CompiledBuild` / `SourceBuild` / `execute_plan` | `scripts/deploy.py` | The **Deploy plan** and its execution; `run_deploy_cli` is the command-line adapter shared by `main` and deploy-watch |
| `DeployError` | `scripts/deploy.py` | Raised when a deploy is refused or fails |
| `Toolchain` / `MpyCross` | `scripts/build.py` | Port (ADR-0012) for compiling device modules to `.mpy`; `MpyCross` is the real binary |
| `run_sweep` / `Sweep` | `scripts/frame_rate_sweep.py` | The frame-rate sweep over pixel counts; results go in `docs/perf/frame-rate.md` |

---

## Domain vocabulary

Code-facing terms are defined in [`GLOSSARY.md`](../GLOSSARY.md) — the single source for the project's vocabulary and the words to avoid. Magic-system vocabulary (elements, auras, spells) lives in the aura-docs vault (`Overview/Magic System.md`).

---

## Coding constraints (CircuitPython and MicroPython compatibility)

All code that ships to a device (`effects/`, `engine/`, `magic/`, `packs/`, `hardware/shared/`, `app/`; see the **Ship list**) must run on CPython, CircuitPython 11.x, and MicroPython; only `hardware/circuitpython/` and `app/run_scene.py` may import CircuitPython-only modules. The general CircuitPython/MicroPython rules (no `dataclasses`, `typing.Protocol` unavailable, guarded `typing` imports, no per-frame hot-path allocation) live in the **`embedded-python` skill** — follow it. If that skill isn't installed locally, look it up and copy its rules before working on device code. Project-specific deltas on top:

- **`typing.Protocol` substitute** — use plain base classes with `raise NotImplementedError`; subclass explicitly for type-checker compatibility (ADR-0012)
- **`PaletteLUT256` is pre-computed** — never construct inside a render loop
- **Line limit: 100 characters** — enforced by `ruff` pre-commit hook (also `ruff format`)

`scripts/` is CPython-only and does not carry these constraints.

---

## Design constraints

Rules an agent must not break, in every package, `scripts/` included.

- **Rules are Game-data-stateless** — a `GameRule` keeps all game data in `GameState`; construction-time config is its only instance state (`engine/engine.py`, `packs/`)
- **One clock** — only `SceneRuntime.advance_clock` advances the **Timer**, once per tick; rules read time through `GameState` (`engine/timer.py`, `engine/scene_runtime.py`)
- **The Tag protocol is immutable** — never change its timings or add a CRC; it is a compatibility contract with non-Aura hardware (`hardware/shared/ir_codecs/tag.py`)
- **Capabilities are checked for the scene about to run** — never for every installed scene at scan, and against what **Device assembly** built, never against `DeviceConfig` (`engine/capabilities.py`, `engine/scene.py`, ADR-0004)
- **A parsed `DeviceConfig` never changes** — narrow it with `isolate`, the one derivation, or parse a different mapping again; every config then satisfies its `NeoPixelCurrentBudgetConfig` (`hardware/shared/device_config.py`)
- **Settings are read-only after the scan** — rules read them through the `Settings` view, never through `GameState`'s `get`/`set` (`engine/settings.py`, ADR-0003)
- **Effect options are checked when an effect starts, never per frame** — an Effect pack declares each item's options under `effects` in `effects.json`, the scan rejects a bad declaration, and `set_effect`/`add_effect` check a rule's options, clamp them and fill the defaults before the builder runs, so a builder reads each option with no default of its own. `level` is reserved and accepted by every effect; `brightness` and `loudness` are receipt fields, not options. A scene declares its Scene-local effects' options the same way, under `effects` in `scene.json`; an item that declares none accepts only `level`. A wrapper effect (`ComposedEffectBuilder`) declares only the options it exposes, none of them its base's; the first time the namespace resolves it, it checks the base options the wrapper fixes against the base's declaration, without clamping, and fills the base's defaults once (`engine/effect_options.py`, `engine/pack_catalog.py`, `engine/namespace.py`, ADR-0018)
- **A live option changes the running effect, never rebuilds it** — when the engine builds an effect, its receipt gets the effect's `LiveOptions`, so `receipt.set_option(name, value)` reaches the effect wherever it runs, held under an Overlay too. It checks the name is declared `live` and the type, clamps to the range, then calls the pixels' `set_option`, which writes a plain field through the same setter the build used; the next frame reads it. On a stopped receipt it checks, then does nothing. Rules move a running bar this way instead of re-issuing `set_effect` (`engine/state.py`, `engine/effect_options.py`, ADR-0018)
- **The lobby's entries are checked at scan** — in a scene that runs the `lobby` Rule pack, each item of its resolved `entries` Setting must name an effect the scene can reach, with options that pass that effect's declaration, or the scan raises `LobbyEntryError`, so a bad entry fails at boot and not when the lobby shows it (`engine/pack_catalog.py`)
- **Polled parts are order-independent** — no **Polled part** reads another's state within the same poll (`hardware/shared/polled_part.py`, `hardware/shared/device_assembly.py`)
- **One Reboot path between scenes** — rules never load a scene in-process (`engine/scene.py`, ADR-0005)
- **SD sync has one wire format** — both ends frame lines through `hardware/shared/sd_sync_protocol.py`, so a change reaches the device and the host at once; one protocol test pins the bytes, and other SD-sync tests assert only what moved (ADR-0011)
- **Routine SD-sync failures are replies** — `SdSyncServer` answers "not found" and "no SD configured" in-band, never by raising; `SdSyncClient` surfaces them as typed errors (ADR-0011)
- **`usb_cdc` stays in device-only wiring** — only `hardware/circuitpython/boot.py` and `examples/sd_sync.py` import it, so `UsbCdcTransport` stays CPython-testable
- **Host SD sync reads only the Data channel** — `SerialTransport` frames bytes there; deploy-watch's UTF-8 line reader is for the **Console channel** (`scripts/sd_sync_transport.py`, `scripts/deploy_watch.py`)
- **Port auto-detect never guesses** — no match, or more than one, fails; it never falls back to the only serial device (`scripts/port_auto_detect.py`)
- **Hardware builds no game events** — IR and radio deliver bytes; only the **Scene boot**'s tick turns them into `NetworkEvents` (`app/scene_composition.py`, `hardware/shared/`)
- **Driver libraries load in their part** — each per-component driver library, and an adapter that imports one (`Rfm69RadioTransport`, `SdCardStorage`), is imported only inside the `CircuitPythonParts` part that builds it (`hardware/circuitpython/`, ADR-0013)
- **Hardware is built from config, never probed** — the **Device assembly** builds what `aura-device.json` declares and enables, and a declared part that can't be built fails the boot (`hardware/shared/device_assembly.py`, ADR-0014)
- **Storage stays under the card's mount root** — no path `DeviceStorage` reads, writes or resolves may escape it (`hardware/shared/device_storage.py`)
- **One owner per network subsystem** — `InfraredTransceiver` alone builds a device's IR transmitters, receiver and **IR transmit gate**, and `RadioTransceiver` owns its radio; `DeviceHardware` exposes none of the raw transmitters, the gate or the `RadioTransport` (`hardware/shared/ir_transceiver.py`, `hardware/shared/radio_transceiver.py`)
- **One codec per boot, one decoder per reader** — the **Scene boot** applies the booted scene's **Wire-frame codec** once, before the first tick, and an **Overlay** or pop never swaps it; codecs travel as classes, so no two IR readers share a decoder (`app/scene_composition.py`, `hardware/shared/ir_transceiver.py`)
- **One IR emitter set** — `IR_EMITTERS` in `engine/network.py` is the emitter set; derive from it, never restate it (`hardware/shared/device_config.py`, `hardware/shared/device_assembly.py`)
- **Scene transitions reach effects only through `EffectAdmin`** — a `GameRule` never calls one of its steps, and `SceneManager` never routes transition calls through `EffectControls` (`engine/effects/admin.py`, `engine/scene.py`)
- **Self-echo is gated in hardware** — the **IR transmit gate** suppresses a device's own IR pulses; no scene or rule does (`hardware/shared/ir_transceiver.py`)
- **Build and deploy follow the Ship list** — neither step excludes or places a file of its own (`scripts/ship_list.py`, `scripts/build.py`, `scripts/deploy.py`)
- **The device runs in internal SRAM** — `run_scene` imports the app, builds the hardware and runs the boot inside `microcontroller.internal_memory`, so its imports stay inside that block, never at module level; a full SRAM raises `MemoryError` there instead of spilling into PSRAM (`app/run_scene.py`, `docs/perf/frame-rate.md`)
- **One level interpolation** — **Game Level** and **Effect Level** values scale through `level_lerp` alone; never add a second (`engine/lerp.py`, `effects/level.py`)
- **One scan** — only the **PackCatalog** scans packs, scenes and sounds, and nothing re-checks a scene's declarations at load time (`engine/pack_catalog.py`)
- **One boot** — the **Scene boot** is the only boot, for the device, tests and examples; no call site sequences its steps (`app/scene_composition.py`)
- **Only engine code reaches a `PixelBuffer`'s raw list** — the merge (`engine/effects/merge.py`), the Renderers in `effects.layers` and the pixel outputs (`hardware/`) read and write `PixelBuffer.raw` to skip a call per pixel; pack code uses the item methods, which `packs/tests/test_raw_pixel_seam.py` enforces (`effects/effect.py`, ADR-0019)
- **A Layer renders a whole frame, into a list its Renderer owns** — a Renderer sizes its float list to the buffer's capacity once and reuses it every frame, so a frame allocates nothing; it may render once per scope key in a frame, at different counts, and the layer fills only the count it is given. Every layer implements `add_to`, so every layer works with every Renderer; a layer overrides the default `fill` only where that saves at least 2% of a frame at 250 pixels (`FlameLayer`, `DriftNoiseLayer`, `ShapeLayer`, `ScrollLayer`, `PulseLayer`; figures in ADR-0019). The default `fill` and `AddSamplesRenderer` zero a frame with `zero_values`, one slice assignment from a cached slice and list of zeros per count. No layer has a per-pixel `sample`, and the base `Layer` has no per-pixel fallback (`effects/layers/`, ADR-0019)
- **The frame-rate sweep restores `aura-device.json`** — it resizes the device's config per run and always puts the original back (`scripts/frame_rate_sweep.py`)
- **A Deploy plan is decided once** — carrying it out never re-checks a flag or re-decides what the plan holds (`scripts/deploy.py`)

---

## Tests

Tests live in `tests/` folders beside the code they cover. Run with `uv run pytest`, or the full check (hooks, then tests) with `bash scripts/check.sh`. All must pass before commit. `.pre-commit-config.yaml` lists the pre-commit hooks.
