"""Sweep the benchmark scene across pixel counts on the attached device and print the frame rates.

Usage
-----
    uv run python -m scripts.frame_rate_sweep [--mount /Volumes/CIRCUITPY]

For each count it writes the count into the first NeoPixel strip of the
device's ``aura-device.json``, as one ``global.main`` segment covering the
whole strip (the physical strip doesn't change; a longer strip is dimmed to
keep the current budget, and other pixel entries that show ``global.main`` are
disabled), then deploys and captures three boots with
deploy-watch (``--scene benchmark``), checking each built that many pixels. A count is dropped,
and the drop recorded, when a boot raises ``MemoryError`` or any effect runs
below ``MIN_FPS``. The original ``aura-device.json`` is put back at the end,
including on failure.

Prints a Markdown table of each effect's mean frame rate at each count across
the boots, and their spread, then the dropped counts and the largest count
that remains. Progress goes to stderr. If the sweep stops on an error, it
prints what it measured before it stopped.
"""

import argparse
import json
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Final

if not __package__:
    # Run as a file: put the repo root on the path so the package imports resolve.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from packs.scenes.benchmark.rules.benchmark_rule import (
    EFFECT_SECONDS,
    EFFECTS,
    END_MARKER,
    SCOPE,
    SETTLE_SECONDS,
    TAG,
)
from scripts.deploy import DEFAULT_MOUNT

COUNTS: Final = (24, 60, 120, 250, 500, 1000)
BOOTS: Final = 3
MIN_FPS: Final = 2.0

_SCENE: Final = "benchmark"
_REPO_ROOT: Final = Path(__file__).resolve().parent.parent
_EXAMPLE: Final = _REPO_ROOT / "examples" / "hardware" / "scene_demo.py"
_START_UP_SECONDS: Final = 70.0
_BOOT_SECONDS: Final = SETTLE_SECONDS + EFFECT_SECONDS * len(EFFECTS) + _START_UP_SECONDS

_CONFIG_NAME: Final = "aura-device.json"

Capture = Callable[[], list[str]]
"""Deploys and boots the benchmark once, returning the device's lines from that boot."""


class Sweep:
    """What a sweep measured: frame rates per effect and count, and the counts it dropped."""

    __slots__ = ("dropped", "kept", "rates")

    def __init__(self) -> None:
        self.rates: dict[tuple[str, int], list[float]] = {}
        self.kept: list[int] = []
        self.dropped: dict[int, str] = {}

    def keep(self, count: int, boots: list[dict[str, float]]) -> None:
        """Record *count* as measured, with each boot's frame rate per effect."""
        self.kept.append(count)
        for rates in boots:
            for effect in EFFECTS:
                self.rates.setdefault((effect, count), []).append(rates[effect])

    def drop(self, count: int, reason: str) -> None:
        self.dropped[count] = reason


class SweepError(Exception):
    """The sweep can't go on: a refused config, or a boot that failed other than by a drop.

    ``partial`` holds what the sweep measured before it stopped, if it started.
    """

    def __init__(self, message: str, partial: Sweep | None = None) -> None:
        super().__init__(message)
        self.partial = partial


def _first_strip(config: dict) -> dict:
    for entry in config.get("pixels", []):
        if entry.get("type") == "neopixel":
            return entry
    raise SweepError(f"{_CONFIG_NAME} has no NeoPixel strip to resize")


def resize_strip(config_text: str, count: int) -> str:
    """Return *config_text* with its first NeoPixel strip as one *count*-pixel ``SCOPE`` segment.

    Every other pixel entry that shows ``SCOPE`` is disabled, so only that strip
    renders the benchmark. A strip longer than the original is dimmed by the
    same ratio, so its worst-case draw stays the original's and the device's
    ``neopixel_current_budget`` still passes.

    Raises:
        SweepError: the config has no NeoPixel strip.
    """
    config = json.loads(config_text)
    strip = _first_strip(config)
    scope = SCOPE.keys[0]
    for entry in config["pixels"]:
        if entry is not strip and scope in {
            **entry.get("scope_pixels", {}),
            **entry.get("scope_rows", {}),
        }:
            entry["enabled"] = False
    if count > strip["count"]:
        strip["brightness"] = strip.get("brightness", 1.0) * strip["count"] / count
    strip["count"] = count
    strip["scope_pixels"] = {scope: [0, count]}
    return json.dumps(config, indent=2) + "\n"


class _Boot:
    """What one boot printed: the strip count it built, its frame rates, and how it ended."""

    __slots__ = ("ended", "last_line", "memory_error", "pixels", "rates")

    def __init__(self, lines: Iterable[str], pin: str) -> None:
        self.rates: dict[str, float] = {}
        self.pixels: int | None = None
        self.memory_error = False
        self.ended = False
        self.last_line = ""
        built = f" neopixel pin={pin} count="
        for line in lines:
            if line.strip():
                self.last_line = line.strip()
            if "MemoryError" in line:
                self.memory_error = True
            elif line.strip() == END_MARKER:
                self.ended = True
            elif built in line:
                self.pixels = int(line.partition(built)[2].split()[0])
            elif line.startswith(TAG + " ") and " fps=" in line:
                effect, _, value = line[len(TAG) + 1 :].partition(" fps=")
                self.rates[effect] = float(value)


def _measure(
    count: int,
    pin: str,
    boots: int,
    capture: Capture,
    sweep: Sweep,
    progress: Callable[[str], None],
) -> None:
    measured: list[dict[str, float]] = []
    for number in range(1, boots + 1):
        progress(f"{count} px: boot {number} of {boots}")
        boot = _Boot(capture(), pin)
        if boot.memory_error:
            sweep.drop(count, "MemoryError")
            return
        if boot.pixels is None:
            raise SweepError(
                f"the boot at {count} px never built its strip; the device's last line: "
                + boot.last_line
            )
        if boot.pixels != count:
            raise SweepError(f"the boot at {count} px built {boot.pixels} pixels on {pin}")
        if not boot.ended:
            raise SweepError(f"the boot at {count} px ended without '{END_MARKER}'")
        for effect in EFFECTS:
            if effect not in boot.rates:
                raise SweepError(f"the boot at {count} px printed no frame rate for {effect}")
            if boot.rates[effect] < MIN_FPS:
                sweep.drop(count, f"{effect} at {boot.rates[effect]} FPS")
                return
        measured.append(boot.rates)
    sweep.keep(count, measured)


def run_sweep(
    mount: Path,
    capture: Capture,
    *,
    counts: Sequence[int] = COUNTS,
    boots: int = BOOTS,
    progress: Callable[[str], None] = lambda message: print(message, file=sys.stderr),
) -> Sweep:
    """Measure *boots* boots of the benchmark at each of *counts*, restoring the config after.

    Raises:
        SweepError: the config has no NeoPixel strip (nothing is written), or
            a boot failed other than by a drop, or built the wrong pixel count.
            The config is restored first, and the error carries what was measured.
    """
    config_path = mount / _CONFIG_NAME
    original = config_path.read_bytes()
    pin = _first_strip(json.loads(original))["pin"]
    resized = {count: resize_strip(original.decode(), count) for count in counts}
    sweep = Sweep()
    try:
        for count in counts:
            config_path.write_text(resized[count])
            _measure(count, pin, boots, capture, sweep, progress)
    except SweepError as exc:
        exc.partial = sweep
        raise
    finally:
        config_path.write_bytes(original)
    return sweep


def format_report(sweep: Sweep) -> str:
    """Return the sweep as a Markdown table, then its dropped counts and its max."""
    lines = [
        "| Effect | Pixels | Mean FPS | Spread (min-max) |",
        "|---|---:|---:|---:|",
    ]
    for effect in EFFECTS:
        for count in sweep.kept:
            rates = sweep.rates[(effect, count)]
            mean = sum(rates) / len(rates)
            lines.append(f"| {effect} | {count} | {mean:.1f} | {min(rates):.1f}-{max(rates):.1f} |")
    lines.append("")
    for count, reason in sweep.dropped.items():
        lines.append(f"Dropped: {count} px ({reason}).")
    lines.append(f"Max: {max(sweep.kept)} px." if sweep.kept else "Max: none; every count dropped.")
    return "\n".join(lines)


def deploy_watch_capture(mount: Path) -> Capture:
    """Return a ``Capture`` that runs deploy-watch on *mount* until the benchmark's end marker."""

    def capture() -> list[str]:
        with tempfile.TemporaryDirectory() as scratch:
            output = Path(scratch) / "boot.txt"
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "scripts.deploy_watch",
                    str(_EXAMPLE),
                    "--mount",
                    str(mount),
                    "--scene",
                    _SCENE,
                    "--until",
                    END_MARKER,
                    "--seconds",
                    str(_BOOT_SECONDS),
                    "--output",
                    str(output),
                ],
                cwd=_REPO_ROOT,
                stdout=sys.stderr,
                check=False,
            )
            if result.returncode not in (0, 2):
                raise SweepError(f"deploy-watch exited {result.returncode}")
            return output.read_text().splitlines()

    return capture


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Sweep the benchmark scene across pixel counts and print its frame rates."
    )
    parser.add_argument(
        "--mount",
        type=Path,
        default=Path(DEFAULT_MOUNT),
        help=f"Path to the mounted CIRCUITPY volume (default: {DEFAULT_MOUNT}).",
    )
    args = parser.parse_args(argv)
    try:
        sweep = run_sweep(args.mount, deploy_watch_capture(args.mount))
    except SweepError as exc:
        if exc.partial is not None and (exc.partial.kept or exc.partial.dropped):
            print(format_report(exc.partial))
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
    print(format_report(sweep))


if __name__ == "__main__":
    main()
