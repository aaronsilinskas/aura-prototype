# Embedded Python: aura rules

aura's additions to the `embedded-python` skill, installed as `AGENTS.md` describes ("Working on aura with an agent"). Apply both; where they differ, this file wins. The skill already covers checker-only imports, long strings, generics, stub defects and hardware handles; this file holds only what is particular to aura.

## Native Code (`@micropython.native`)

Production code compiles to bytecode only: `@micropython.native` and `-X emit=native` are unsupported while the project targets the RP2350. Spec #1235 measured both on an RP2350 board with 8 MB PSRAM: no single function on the per-pixel path (merge strategies, palette lookup, layer renderers, `EffectManager.update`) gained more than ~3 % FPS, and compiling every module native made frames 24–30 % slower.

## Checker-only imports

Declare the bare `TYPE_CHECKING = False` at module level after the runtime imports, since ruff's E402 rejects imports below an assignment. ADR-0007 records why the device uses this idiom.

`engine/tests/test_checker_only_imports.py` fails on a `typing` or `collections.abc` import inside a `try:` block in any module outside a `tests/` directory, and names the file and line.

## Generics and ports

Generics follow the skill's checker-only subclass pattern, as ADR-0007 decides (`StateSlot` is the first example). Ports are plain base classes (ADR-0012); `DeviceParts` passes its handles through with a checker-only `Any` alias, which each adapter narrows.

## Long Strings

ruff's ISC002 enforces the skill's long-string rule in device code (`allow-multiline = false` in `pyproject.toml`).
