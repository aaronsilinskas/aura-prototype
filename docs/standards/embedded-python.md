# Embedded Python: aura rules

aura's additions to the `embedded-python` skill, installed as `AGENTS.md` describes ("Working on aura with an agent"). Apply both; where they differ, this file wins. The skill already covers checker-only imports, long strings, generics, stub defects and hardware handles; this file holds only what is particular to aura.

## Native Code

Source never uses `@micropython.native` or `@micropython.viper`: CircuitPython can't compile either on the RP2350, and CPython has no `micropython` module. Native code comes from the build instead. The Ship list (`scripts/ship_list.py`) names the modules under `NATIVE_PATHS` as `foo.armv7emsp.mpy`, which `mpy-cross -march=armv7emsp -X emit=native` compiles whole. CircuitPython 11 imports `foo.<arch>.mpy` before `foo.mpy`, and `armv7emsp` is what the board's `microcontroller.cpu.architecture` reports.

`NATIVE_PATHS` holds `effects/` and `engine/effects/`. On 11.0.0 with the internal-SRAM heap, that made `fire` 43-197% faster (measured while the host read the SD card, see `docs/perf/frame-rate.md`), `dark` 8-31%, and `lightning` and `time` 10-20% from 120 pixels up, with no `MemoryError`. Making every module but the packs native slowed three of the four benchmark effects (`docs/perf/frame-rate.md`). Before adding a path, know its costs:

- **SRAM.** Bytecode in a CIRCUITPY `.mpy` runs in place from flash, but the loader copies native code onto the heap (`load_raw_code` in CircuitPython's `py/persistentcode.c`), and the heap is internal SRAM. A native `.mpy` is about three times the size of its bytecode, and every byte of it imported is SRAM.
- **Unsupported constructs.** The native emitter can't compile `raise ... from ...` (mpy-cross stops with `NotImplementedError: native raise`), so a module that uses it fails the build.
- **Pack items stay bytecode.** The pack loader finds items by file stem, so it would read `foo.armv7emsp.mpy` as an item named `foo.armv7emsp` and fail to import it. Keep `packs/` out of `NATIVE_PATHS`.
- **One architecture.** A board with another architecture refuses these files instead of falling back to bytecode. Supporting a second board means a build per architecture.

Spec #1235 measured native code on CircuitPython 10, where the heap was PSRAM: no single per-pixel function gained more than ~3 % FPS, and compiling every module native made frames 24–30 % slower.

## Checker-only imports

Declare the bare `TYPE_CHECKING = False` at module level after the runtime imports, since ruff's E402 rejects imports below an assignment. ADR-0007 records why the device uses this idiom.

`engine/tests/test_checker_only_imports.py` fails on a `typing` or `collections.abc` import inside a `try:` block in any module outside a `tests/` directory, and names the file and line.

## Generics and ports

Generics follow the skill's checker-only subclass pattern, as ADR-0007 decides (`StateSlot` is the first example). Ports are plain base classes (ADR-0012); `DeviceParts` passes its handles through with a checker-only `Any` alias, which each adapter narrows.

## Long Strings

ruff's ISC002 enforces the skill's long-string rule in device code (`allow-multiline = false` in `pyproject.toml`).
