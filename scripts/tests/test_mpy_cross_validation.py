"""Tests for mpy-cross version validation against the device's CircuitPython version."""

import re
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts.build import (
    EXPECTED_CIRCUITPYTHON_MAJOR,
    MpyCross,
    VersionError,
    get_mpy_cross_major,
    parse_circuitpython_major_from_boot_out,
    validate_mpy_cross_version,
)

_REPO_ROOT = Path(__file__).parents[2]


def test_parses_major_version_from_standard_boot_out() -> None:
    boot_out = "Adafruit CircuitPython 11.0.0 on 2026-12-08; Adafruit Feather RP2040"
    assert parse_circuitpython_major_from_boot_out(boot_out) == 11


def test_parses_major_version_from_different_major() -> None:
    boot_out = "Adafruit CircuitPython 9.1.0 on 2024-06-01; Adafruit Feather M4"
    assert parse_circuitpython_major_from_boot_out(boot_out) == 9


def test_parses_major_version_when_extra_lines_present() -> None:
    boot_out = (
        "Adafruit CircuitPython 11.0.0-beta.1 on 2026-03-01; Some Board\nBoard ID: some-board\n"
    )
    assert parse_circuitpython_major_from_boot_out(boot_out) == 11


def test_raises_version_error_when_boot_out_has_no_circuitpython_line() -> None:
    boot_out = "something unexpected"
    with pytest.raises(VersionError, match=r"boot_out\.txt"):
        parse_circuitpython_major_from_boot_out(boot_out)


def test_returns_major_version_from_mpy_cross_output() -> None:
    with patch("subprocess.run") as mock_run:
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = (
            b"CircuitPython 11.0.0 on 2026-12-08; mpy-cross emitting mpy v6.3\n"
        )
        assert get_mpy_cross_major("mpy-cross") == 11


def test_parses_major_version_for_different_release() -> None:
    with patch("subprocess.run") as mock_run:
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = (
            b"CircuitPython 9.0.0 on 2025-01-01; mpy-cross emitting mpy v5.3\n"
        )
        assert get_mpy_cross_major("mpy-cross") == 9


def test_raises_version_error_when_mpy_cross_not_found() -> None:
    with patch("subprocess.run") as mock_run:
        mock_run.side_effect = FileNotFoundError("mpy-cross not found")
        with pytest.raises(VersionError, match="mpy-cross"):
            get_mpy_cross_major("mpy-cross")


def test_raises_version_error_when_mpy_cross_output_is_unparseable() -> None:
    with patch("subprocess.run") as mock_run:
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = b"something unexpected\n"
        with pytest.raises(VersionError, match="mpy-cross"):
            get_mpy_cross_major("mpy-cross")


def test_raises_version_error_when_mpy_cross_exits_nonzero() -> None:
    with patch("subprocess.run") as mock_run:
        mock_run.return_value.returncode = 1
        mock_run.return_value.stderr = b"some error\n"
        with pytest.raises(VersionError, match="mpy-cross"):
            get_mpy_cross_major("mpy-cross")


def test_matching_mpy_cross_and_device_version_does_not_raise(tmp_path: Path) -> None:
    mount = tmp_path / "mount"
    mount.mkdir()
    (mount / "boot_out.txt").write_text(
        "Adafruit CircuitPython 11.0.0 on 2026-12-08; Adafruit Feather RP2040"
    )
    with patch("scripts.build.get_mpy_cross_major", return_value=11):
        validate_mpy_cross_version(mount=mount, mpy_cross_bin="mpy-cross")


def test_mismatched_major_version_raises_version_error(tmp_path: Path) -> None:
    mount = tmp_path / "mount"
    mount.mkdir()
    (mount / "boot_out.txt").write_text(
        "Adafruit CircuitPython 11.0.0 on 2026-12-08; Adafruit Feather RP2040"
    )
    with (
        patch("scripts.build.get_mpy_cross_major", return_value=10),
        pytest.raises(VersionError, match="mpy-cross"),
    ):
        validate_mpy_cross_version(mount=mount, mpy_cross_bin="mpy-cross")


def test_version_error_message_includes_both_versions(tmp_path: Path) -> None:
    mount = tmp_path / "mount"
    mount.mkdir()
    (mount / "boot_out.txt").write_text(
        "Adafruit CircuitPython 11.0.0 on 2026-12-08; Adafruit Feather RP2040"
    )
    with patch("scripts.build.get_mpy_cross_major", return_value=10):
        with pytest.raises(VersionError) as exc_info:
            validate_mpy_cross_version(mount=mount, mpy_cross_bin="mpy-cross")
        assert "10" in str(exc_info.value)
        assert "11" in str(exc_info.value)


def test_missing_boot_out_txt_raises_version_error(tmp_path: Path) -> None:
    mount = tmp_path / "mount"
    mount.mkdir()
    with (
        patch("scripts.build.get_mpy_cross_major", return_value=11),
        pytest.raises(VersionError, match=r"boot_out\.txt"),
    ):
        validate_mpy_cross_version(mount=mount, mpy_cross_bin="mpy-cross")


def test_dry_run_matching_mpy_cross_and_expected_version_does_not_raise() -> None:
    with patch("scripts.build.get_mpy_cross_major", return_value=EXPECTED_CIRCUITPYTHON_MAJOR):
        validate_mpy_cross_version(mount=None, mpy_cross_bin="mpy-cross")


def test_dry_run_mismatched_mpy_cross_and_expected_version_raises_version_error() -> None:
    wrong_major = EXPECTED_CIRCUITPYTHON_MAJOR + 1
    with (
        patch("scripts.build.get_mpy_cross_major", return_value=wrong_major),
        pytest.raises(VersionError, match="mpy-cross"),
    ):
        validate_mpy_cross_version(mount=None, mpy_cross_bin="mpy-cross")


def test_dry_run_version_error_message_mentions_expected_version() -> None:
    wrong_major = EXPECTED_CIRCUITPYTHON_MAJOR + 1
    with patch("scripts.build.get_mpy_cross_major", return_value=wrong_major):
        with pytest.raises(VersionError) as exc_info:
            validate_mpy_cross_version(mount=None, mpy_cross_bin="mpy-cross")
        assert str(EXPECTED_CIRCUITPYTHON_MAJOR) in str(exc_info.value)


def test_mpy_cross_toolchain_rejects_a_mount_running_another_major(tmp_path: Path) -> None:
    mount = tmp_path / "mount"
    mount.mkdir()
    (mount / "boot_out.txt").write_text(
        "Adafruit CircuitPython 11.0.0 on 2026-12-08; Adafruit Feather RP2040"
    )
    with (
        patch("scripts.build.get_mpy_cross_major", return_value=10),
        pytest.raises(VersionError, match="mpy-cross"),
    ):
        MpyCross().check_version(mount)


def test_expected_circuitpython_major_matches_setup_script_default() -> None:
    script = (_REPO_ROOT / "scripts" / "setup_mpy_cross.sh").read_text()
    default = re.search(r'CIRCUITPYTHON_VERSION="\$\{1:-(\d+)\.', script)
    assert default is not None
    assert int(default.group(1)) == EXPECTED_CIRCUITPYTHON_MAJOR


def test_expected_circuitpython_major_matches_stubs_pin() -> None:
    pyproject = (_REPO_ROOT / "pyproject.toml").read_text()
    pin = re.search(r'"circuitpython-stubs==(\d+)\.', pyproject)
    assert pin is not None
    assert int(pin.group(1)) == EXPECTED_CIRCUITPYTHON_MAJOR


def test_mpy_cross_compiles_bytecode_without_an_architecture(tmp_path: Path) -> None:
    with patch("subprocess.run") as mock_run:
        MpyCross().compile(tmp_path / "timer.py", tmp_path / "timer.mpy", None)

    args = mock_run.call_args.args[0]
    assert not any(arg.startswith("-march") for arg in args)
    assert "emit=native" not in args


def test_mpy_cross_compiles_native_code_for_an_architecture(tmp_path: Path) -> None:
    with patch("subprocess.run") as mock_run:
        MpyCross().compile(tmp_path / "pulse.py", tmp_path / "pulse.armv7emsp.mpy", "armv7emsp")

    args = mock_run.call_args.args[0]
    assert "-march=armv7emsp" in args
    assert args[args.index("-X") + 1] == "emit=native"
