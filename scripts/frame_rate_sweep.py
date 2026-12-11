"""Sweep the benchmark scene across pixel counts on the attached device and print the frame rates.

Usage
-----
    uv run python -m scripts.frame_rate_sweep [--mount /Volumes/CIRCUITPY]

For each count it writes the count into the first NeoPixel strip of the
device's ``aura-device.json``, as one ``global.main`` segment covering the
whole strip (the physical strip doesn't change), then deploys and captures
three boots with deploy-watch (``--scene benchmark``). A count is dropped,
and the drop recorded, when a boot raises ``MemoryError`` or any effect runs
below ``MIN_FPS``. The original ``aura-device.json`` is put back at the end,
including on failure.

Prints a Markdown table of each effect's mean frame rate at each count across
the boots, and their spread, then the dropped counts and the largest count
that remains. Progress goes to stderr.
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

from packs.scenes.benchmark.rules.benchmark_rule import EFFECTS, END_MARKER, SCOPE, TAG
from scripts.deploy import DEFAULT_MOUNT

COUNTS: Final = (24, 60, 120, 250, 500, 1000)
BOOTS: Final = 3
MIN_FPS: Final = 2.0

_SCENE: Final = "benchmark"
_REPO_ROOT: Final = Path(__file__).resolve().parent.parent
_EXAMPLE: Final = _REPO_ROOT / "examples" / "hardware" / "scene_demo.py"
_BOOT_SECONDS: Final = 150.0
"""deploy-watch's bound on one boot: four 20 s effects plus start-up, with room to spare."""

_CONFIG_NAME: Final = "aura-device.json"

Capture = Callable[[], list[str]]
"""Deploys and boots the benchmark once, returning the device's lines from that boot."""


class SweepError(Exception):
    """The sweep can't go on: a refused config, or a boot that failed other than by a drop."""


class Sweep:
    """What a sweep measured: frame rates per effect and count, and the counts it dropped."""

    __slots__ = ("dropped", "fps", "kept")

    def __init__(self) -> None:
        self.fps: dict[tuple[str, int], list[float]] = {}
        self.kept: list[int] = []
        self.dropped: dict[int, str] = {}


def resize_strip(config_text: str, count: int) -> str:
    """Return *config_text* with its first NeoPixel strip set to *count* pixels in one segment.

    Raises:
        SweepError: the config has no NeoPixel strip.
    """
    config = json.loads(config_text)
    for entry in config.get("pixels", []):
        if entry.get("type") == "neopixel":
            entry["count"] = count
            entry["scope_pixels"] = {SCOPE.keys[0]: [0, count]}
            return json.dumps(config, indent=2) + "\n"
    raise SweepError(f"{_CONFIG_NAME} has no NeoPixel strip to resize")


def _parse_boot(lines: Iterable[str]) -> tuple[dict[str, float], bool, bool]:
    """Return a boot's frame rate per effect, whether it raised MemoryError and whether it ended."""
    fps: dict[str, float] = {}
    memory_error = False
    ended = False
    for line in lines:
        if "MemoryError" in line:
            memory_error = True
        elif line.strip() == END_MARKER:
            ended = True
        elif line.startswith(TAG + " ") and " fps=" in line:
            effect, _, value = line[len(TAG) + 1 :].partition(" fps=")
            fps[effect] = float(value)
    return fps, memory_error, ended


def _measure(
    count: int, boots: int, capture: Capture, sweep: Sweep, progress: Callable[[str], None]
) -> None:
    measured: list[dict[str, float]] = []
    for boot in range(boots):
        progress(f"{count} px: boot {boot + 1} of {boots}")
        fps, memory_error, ended = _parse_boot(capture())
        if memory_error:
            sweep.dropped[count] = "MemoryError"
            return
        if not ended:
            raise SweepError(f"the boot at {count} px ended without '{END_MARKER}'")
        for effect in EFFECTS:
            if effect not in fps:
                raise SweepError(f"the boot at {count} px printed no frame rate for {effect}")
            if fps[effect] < MIN_FPS:
                sweep.dropped[count] = f"{effect} at {fps[effect]} FPS"
                return
        measured.append(fps)
    sweep.kept.append(count)
    for fps in measured:
        for effect in EFFECTS:
            sweep.fps.setdefault((effect, count), []).append(fps[effect])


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
            a boot failed other than by a drop. The config is restored first.
    """
    config_path = mount / _CONFIG_NAME
    original = config_path.read_bytes()
    resized = {count: resize_strip(original.decode(), count) for count in counts}
    sweep = Sweep()
    try:
        for count in counts:
            config_path.write_text(resized[count])
            _measure(count, boots, capture, sweep, progress)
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
            fps = sweep.fps[(effect, count)]
            mean = sum(fps) / len(fps)
            lines.append(f"| {effect} | {count} | {mean:.1f} | {min(fps):.1f}-{max(fps):.1f} |")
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
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
    print(format_report(sweep))


if __name__ == "__main__":
    main()
