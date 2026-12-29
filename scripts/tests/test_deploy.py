import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.build import BuildError, Toolchain, VersionError
from scripts.deploy import (
    CompiledBuild,
    DeployError,
    SourceBuild,
    execute_plan,
    main,
    plan_deploy,
    run_deploy_cli,
)
from scripts.ship_list import MODULE_DIRS, ship_list
from scripts.tests.helpers import FakeToolchain


def make_source_tree(root: Path) -> None:
    """Create a minimal fake source tree that mirrors the real repo layout."""
    (root / "app").mkdir()
    (root / "app" / "render.py").write_text("# render")

    (root / "engine").mkdir()
    (root / "engine" / "timer.py").write_text("# timer")

    (root / "magic").mkdir()
    (root / "magic" / "aura.py").write_text("# aura")

    (root / "hardware").mkdir()
    (root / "hardware" / "__init__.py").write_text("")
    (root / "hardware" / "shared").mkdir()
    (root / "hardware" / "shared" / "__init__.py").write_text("")
    (root / "hardware" / "shared" / "matrix_output.py").write_text("# matrix_output")
    (root / "hardware" / "circuitpython").mkdir()


def boot_py_source(root: Path) -> Path:
    """Return the fixture path for boot.py under hardware/circuitpython/."""
    return root / "hardware" / "circuitpython" / "boot.py"


def plan_and_execute(
    example_file: Path | None,
    mount: Path,
    *,
    source_root: Path,
    toolchain: Toolchain | None = None,
    scene: str | None = None,
    dry_run: bool = False,
    use_source: bool = False,
) -> None:
    """Plan a deploy (with a passing :class:`FakeToolchain` unless given one), then execute it."""
    plan = plan_deploy(
        example_file,
        mount,
        source_root,
        toolchain=toolchain if toolchain is not None else FakeToolchain(),
        scene=scene,
        dry_run=dry_run,
        use_source=use_source,
    )
    execute_plan(plan)


def test_dry_run_plans_a_compiled_dry_run_without_a_mount(tmp_path: Path) -> None:
    toolchain = FakeToolchain()

    plan = plan_deploy(None, tmp_path / "nonexistent", tmp_path, dry_run=True, toolchain=toolchain)

    assert plan.dry_run
    assert plan.build_choice == CompiledBuild(toolchain)


def test_dry_run_plan_checks_the_toolchain_version_against_the_expected_major(
    tmp_path: Path,
) -> None:
    toolchain = FakeToolchain()

    plan_deploy(None, tmp_path / "nonexistent", tmp_path, dry_run=True, toolchain=toolchain)

    assert toolchain.checked_mounts == [None]


def test_source_plan_holds_no_toolchain(tmp_path: Path) -> None:
    plan = plan_deploy(None, tmp_path, tmp_path, toolchain=FakeToolchain(), use_source=True)

    assert plan.build_choice == SourceBuild()


def test_compiled_plan_places_each_module_at_its_compiled_path_from_the_staging_tree(
    tmp_path: Path,
) -> None:
    make_source_tree(tmp_path)

    plan = plan_deploy(None, tmp_path, tmp_path, toolchain=FakeToolchain())

    staged = tmp_path / "build"
    assert plan.placements == {
        Path("app/render.mpy"): staged / "app/render.mpy",
        Path("engine/timer.mpy"): staged / "engine/timer.mpy",
        Path("hardware/__init__.mpy"): staged / "hardware/__init__.mpy",
        Path("hardware/shared/__init__.mpy"): staged / "hardware/shared/__init__.mpy",
        Path("hardware/shared/matrix_output.mpy"): staged / "hardware/shared/matrix_output.mpy",
        Path("magic/aura.mpy"): staged / "magic/aura.mpy",
    }


def test_source_plan_places_each_module_at_its_source_path_from_the_repo(
    tmp_path: Path,
) -> None:
    make_source_tree(tmp_path)

    plan = plan_deploy(None, tmp_path, tmp_path, toolchain=FakeToolchain(), use_source=True)

    assert plan.placements == {
        Path("app/render.py"): tmp_path / "app/render.py",
        Path("engine/timer.py"): tmp_path / "engine/timer.py",
        Path("hardware/__init__.py"): tmp_path / "hardware/__init__.py",
        Path("hardware/shared/__init__.py"): tmp_path / "hardware/shared/__init__.py",
        Path("hardware/shared/matrix_output.py"): tmp_path / "hardware/shared/matrix_output.py",
        Path("magic/aura.py"): tmp_path / "magic/aura.py",
    }


@pytest.mark.parametrize(
    ("use_source", "prunes_every_mpy"), [(False, False), (True, True)], ids=["compiled", "source"]
)
def test_only_a_source_plan_marks_every_mpy_for_pruning(
    tmp_path: Path, use_source: bool, prunes_every_mpy: bool
) -> None:
    plan = plan_deploy(None, tmp_path, tmp_path, toolchain=FakeToolchain(), use_source=use_source)

    assert plan.prune_every_mpy is prunes_every_mpy


@pytest.mark.parametrize("use_source", [False, True], ids=["compiled", "source"])
def test_a_module_added_after_planning_does_not_ship_with_that_plan(
    tmp_path: Path, use_source: bool
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    plan = plan_deploy(None, mount, source, toolchain=FakeToolchain(), use_source=use_source)
    (source / "app" / "late.py").write_text("# late")

    execute_plan(plan)

    assert not list((mount / "app").glob("late.*"))


def test_nonexistent_mount_raises_deploy_error(tmp_path: Path) -> None:
    mount = tmp_path / "nonexistent"

    with pytest.raises(DeployError) as raised:
        plan_deploy(None, mount, tmp_path, toolchain=FakeToolchain())

    assert str(raised.value) == f"mount path '{mount}' does not exist or is not a directory."


def test_file_instead_of_directory_as_mount_raises_deploy_error(tmp_path: Path) -> None:
    mount_file = tmp_path / "not_a_dir"
    mount_file.write_text("oops")

    with pytest.raises(DeployError) as raised:
        plan_deploy(None, mount_file, tmp_path, toolchain=FakeToolchain())

    assert str(raised.value) == f"mount path '{mount_file}' does not exist or is not a directory."


def test_read_only_mount_raises_deploy_error_telling_the_user_to_stop_code_py(
    tmp_path: Path,
) -> None:
    mount = tmp_path / "mount"
    mount.mkdir()
    mount.chmod(0o555)
    try:
        with pytest.raises(DeployError) as raised:
            plan_deploy(None, mount, tmp_path, toolchain=FakeToolchain())
    finally:
        mount.chmod(0o755)

    assert str(raised.value) == (
        "CIRCUITPY is read-only. Press Ctrl+C on the device to stop code.py first."
    )


def test_read_only_mount_copies_nothing(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    mount.chmod(0o555)
    try:
        with pytest.raises(DeployError):
            plan_and_execute(None, mount, source_root=source)
        assert not list(mount.rglob("*"))
    finally:
        mount.chmod(0o755)


@pytest.mark.parametrize("dry_run", [False, True], ids=["live", "dry_run"])
def test_missing_example_file_raises_deploy_error_naming_it(tmp_path: Path, dry_run: bool) -> None:
    example = tmp_path / "nope.py"

    with pytest.raises(DeployError) as raised:
        plan_deploy(example, tmp_path, tmp_path, toolchain=FakeToolchain(), dry_run=dry_run)

    assert str(raised.value) == f"example file '{example}' does not exist or is not a file."


def test_directory_as_example_file_raises_deploy_error(tmp_path: Path) -> None:
    example = tmp_path / "examples"
    example.mkdir()

    with pytest.raises(DeployError) as raised:
        plan_deploy(example, tmp_path, tmp_path, toolchain=FakeToolchain())

    assert str(raised.value) == f"example file '{example}' does not exist or is not a file."


def test_example_file_is_deployed_as_code_py(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    example = source / "my_demo.py"
    example.write_text("# demo")

    plan_and_execute(example, mount, source_root=source)
    assert (mount / "code.py").read_text() == "# demo"


def test_example_file_is_always_deployed_even_when_up_to_date(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    example = source / "new_demo.py"
    example.write_text("# new demo")
    existing = mount / "code.py"
    existing.write_text("# old demo")
    os.utime(existing, (example.stat().st_mtime, example.stat().st_mtime))

    plan_and_execute(example, mount, source_root=source)

    assert existing.read_text() == "# new demo"


def test_no_example_file_leaves_code_py_untouched(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    existing = mount / "code.py"
    existing.write_text("# original")

    plan_and_execute(None, mount, source_root=source)

    assert existing.read_text() == "# original"


def test_boot_py_is_deployed_alongside_code_py(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    boot_py_source(source).write_text("# boot")
    mount = tmp_path / "mount"
    mount.mkdir()
    example = source / "my_demo.py"
    example.write_text("# demo")

    plan_and_execute(example, mount, source_root=source)

    assert (mount / "boot.py").read_text() == "# boot"


def test_boot_py_is_not_deployed_when_no_example_file_given(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    boot_py_source(source).write_text("# boot")
    mount = tmp_path / "mount"
    mount.mkdir()

    plan_and_execute(None, mount, source_root=source)

    assert not (mount / "boot.py").exists()


def test_boot_py_deploy_overwrites_a_stale_copy_already_on_mount(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    boot_source = boot_py_source(source)
    boot_source.write_text("# new boot")
    mount = tmp_path / "mount"
    mount.mkdir()
    example = source / "my_demo.py"
    example.write_text("# demo")
    existing_boot = mount / "boot.py"
    existing_boot.write_text("# old boot")
    # Same mtime as the source boot.py -- would normally look "up to date".
    os.utime(existing_boot, (boot_source.stat().st_mtime, boot_source.stat().st_mtime))

    plan_and_execute(example, mount, source_root=source)

    assert existing_boot.read_text() == "# new boot"


def test_boot_py_is_never_deleted_from_mount(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    boot_py = mount / "boot.py"
    boot_py.write_text("# running boot")

    plan_and_execute(None, mount, source_root=source)

    assert boot_py.exists()


def test_deploying_an_example_with_no_repo_boot_py_does_not_fail(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    example = source / "my_demo.py"
    example.write_text("# demo")

    plan_and_execute(example, mount, source_root=source)
    assert (mount / "code.py").read_text() == "# demo"
    assert not (mount / "boot.py").exists()


def test_boot_py_is_not_duplicated_into_mounts_hardware_circuitpython_on_compiled_path(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    boot_py_source(source).write_text("# boot")
    mount = tmp_path / "mount"
    mount.mkdir()
    example = source / "my_demo.py"
    example.write_text("# demo")

    plan_and_execute(example, mount, source_root=source)

    assert (mount / "boot.py").read_text() == "# boot"
    assert not (mount / "hardware" / "circuitpython" / "boot.py").exists()
    assert not (mount / "hardware" / "circuitpython" / "boot.mpy").exists()


def test_boot_py_is_not_duplicated_into_mounts_hardware_circuitpython_on_raw_source_path(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    boot_py_source(source).write_text("# boot")
    mount = tmp_path / "mount"
    mount.mkdir()
    example = source / "my_demo.py"
    example.write_text("# demo")

    plan_and_execute(example, mount, source_root=source, use_source=True)

    assert (mount / "boot.py").read_text() == "# boot"
    assert not (mount / "hardware" / "circuitpython" / "boot.py").exists()
    assert not (mount / "hardware" / "circuitpython" / "boot.mpy").exists()


def test_module_directories_are_synced_to_mount(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()

    plan_and_execute(None, mount, source_root=source)
    assert (mount / "app" / "render.mpy").exists()
    assert (mount / "engine" / "timer.mpy").exists()
    assert (mount / "magic" / "aura.mpy").exists()


def test_hardware_subdirectory_modules_are_deployed(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()

    plan_and_execute(None, mount, source_root=source)

    assert (mount / "hardware" / "__init__.mpy").exists()
    assert (mount / "hardware" / "shared" / "__init__.mpy").exists()
    assert (mount / "hardware" / "shared" / "matrix_output.mpy").exists()


_BASE_TIME = 1_000_000.0

# FakeToolchain writes "FAKE_MPY:<name>", so this is the staged render.mpy's content.
_STAGED_RENDER = "FAKE_MPY:render.py"
_SAME_SIZE_BOARD_COPY = "B" * len(_STAGED_RENDER)


def put_render_mpy_on_board(source: Path, mount: Path, content: str, offset: float) -> Path:
    """Put *content* on the board as render.mpy, *offset* seconds from its source's mtime.

    The skip is compared against the staged .mpy, which keeps its source .py's mtime.
    """
    os.utime(source / "app" / "render.py", (_BASE_TIME, _BASE_TIME))
    (mount / "app").mkdir()
    dest = mount / "app" / "render.mpy"
    dest.write_text(content)
    os.utime(dest, (_BASE_TIME + offset, _BASE_TIME + offset))
    return dest


@pytest.mark.parametrize("offset", [-2, -1, 0, 1, 2])
def test_board_copy_with_same_size_and_mtime_within_2_s_is_skipped(
    tmp_path: Path, offset: float
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    dest = put_render_mpy_on_board(source, mount, _SAME_SIZE_BOARD_COPY, offset)

    plan_and_execute(None, mount, source_root=source)

    assert dest.read_text() == _SAME_SIZE_BOARD_COPY


@pytest.mark.parametrize("offset", [-3, 3, 100])
def test_board_copy_with_same_size_and_mtime_outside_2_s_is_overwritten(
    tmp_path: Path, offset: float
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    dest = put_render_mpy_on_board(source, mount, _SAME_SIZE_BOARD_COPY, offset)

    plan_and_execute(None, mount, source_root=source)

    assert dest.read_text() == _STAGED_RENDER


@pytest.mark.parametrize("offset", [-100, 0, 1, 100])
def test_board_copy_with_different_size_is_overwritten_whatever_its_mtime(
    tmp_path: Path, offset: float
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    dest = put_render_mpy_on_board(source, mount, "DEVICE_MPY", offset)

    plan_and_execute(None, mount, source_root=source)

    assert dest.read_text() == _STAGED_RENDER


class SourceEchoToolchain(Toolchain):
    """Compiles each module to its source text, so two builds' outputs differ."""

    def check_version(self, mount: Path | None) -> None:
        pass

    def compile(self, src: Path, dest: Path, arch: str | None) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(src.read_text())


def test_redeploying_an_older_build_over_a_newer_one_restores_its_changed_module(
    tmp_path: Path,
) -> None:
    build_a = tmp_path / "build_a"
    build_b = tmp_path / "build_b"
    for root, render, mtime in (
        (build_a, "# render A", _BASE_TIME),
        (build_b, "# render B", _BASE_TIME + 100),
    ):
        root.mkdir()
        make_source_tree(root)
        src = root / "app" / "render.py"
        src.write_text(render)
        os.utime(src, (mtime, mtime))
    mount = tmp_path / "mount"
    mount.mkdir()
    dest = mount / "app" / "render.mpy"

    for root in (build_a, build_b):
        plan_and_execute(None, mount, source_root=root, toolchain=SourceEchoToolchain())

    plan_and_execute(None, mount, source_root=build_a, toolchain=SourceEchoToolchain())

    assert dest.read_text() == "# render A"


def test_dry_run_skips_mount_existence_check(tmp_path: Path, capsys) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)

    plan_and_execute(None, tmp_path / "nonexistent", source_root=source, dry_run=True)

    assert "[DRY RUN] COPY  engine/timer.mpy" in capsys.readouterr().out


def test_dry_run_writes_no_files(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()

    plan_and_execute(None, mount, source_root=source, dry_run=True)

    assert list(mount.rglob("*")) == []


def test_dry_run_output_shows_dry_run_prefix_for_copies(tmp_path: Path, capsys) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()

    plan_and_execute(None, mount, source_root=source, dry_run=True)

    captured = capsys.readouterr()
    assert "[DRY RUN] COPY" in captured.out


def test_stale_py_file_is_deleted_from_mount(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    (mount / "app").mkdir()
    stale = mount / "app" / "old_module.py"
    stale.write_text("# stale")

    plan_and_execute(None, mount, source_root=source)

    assert not stale.exists()


def test_live_mpy_file_is_not_deleted_from_mount(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    (mount / "app").mkdir()
    existing = mount / "app" / "render.mpy"
    existing.write_bytes(b"DEVICE_MPY")

    plan_and_execute(None, mount, source_root=source)

    assert existing.exists()


def test_stale_excluded_suffix_file_on_mount_is_not_pruned(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    (mount / "app").mkdir()
    stale_pyc = mount / "app" / "old_module.pyc"
    stale_pyc.write_text("")

    plan_and_execute(None, mount, source_root=source)

    assert stale_pyc.exists()


def test_stale_wav_file_is_deleted_from_mount(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    (source / "app" / "sounds").mkdir()
    (source / "app" / "sounds" / "active.wav").write_bytes(b"")
    mount = tmp_path / "mount"
    mount.mkdir()
    (mount / "app" / "sounds").mkdir(parents=True)
    stale_wav = mount / "app" / "sounds" / "old_sound.wav"
    stale_wav.write_bytes(b"")

    plan_and_execute(None, mount, source_root=source)

    assert not stale_wav.exists()


def test_code_py_is_never_deleted_from_mount(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    code_py = mount / "code.py"
    code_py.write_text("# running example")

    plan_and_execute(None, mount, source_root=source)

    assert code_py.exists()


def test_files_outside_module_dirs_are_not_deleted(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    lib = mount / "lib"
    lib.mkdir()
    lib_file = lib / "neopixel.py"
    lib_file.write_text("# neopixel")
    settings = mount / "settings.toml"
    settings.write_text("[wifi]")

    plan_and_execute(None, mount, source_root=source)

    assert lib_file.exists()
    assert settings.exists()


def test_excluded_path_files_on_mount_are_not_pruned(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    (mount / "app" / "tests").mkdir(parents=True)
    legacy_test = mount / "app" / "tests" / "old_test.py"
    legacy_test.write_text("# legacy test")

    plan_and_execute(None, mount, source_root=source)

    assert legacy_test.exists()


def test_empty_subdirectory_is_removed_after_pruning(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    (mount / "app" / "steps").mkdir(parents=True)
    stale = mount / "app" / "steps" / "old_step.py"
    stale.write_text("# stale step")

    plan_and_execute(None, mount, source_root=source)

    assert not stale.exists()
    assert not (mount / "app" / "steps").exists()


def test_empty_subdirectory_already_on_mount_is_removed(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    (mount / "app" / "steps").mkdir(parents=True)

    plan_and_execute(None, mount, source_root=source)

    assert not (mount / "app" / "steps").exists()


def test_module_root_removed_when_fully_pruned(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "engine").mkdir()
    (source / "engine" / "timer.py").write_text("# timer")
    (source / "magic").mkdir()
    (source / "magic" / "aura.py").write_text("# aura")
    mount = tmp_path / "mount"
    mount.mkdir()
    (mount / "app").mkdir()
    stale = mount / "app" / "render.py"
    stale.write_text("# stale render")

    plan_and_execute(None, mount, source_root=source)

    assert not stale.exists()
    assert not (mount / "app").exists()


def test_non_empty_directory_is_not_removed(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    (mount / "app" / "steps").mkdir(parents=True)
    stale = mount / "app" / "steps" / "old_step.py"
    stale.write_text("# stale")

    plan_and_execute(None, mount, source_root=source)

    assert (mount / "app").exists()


def test_first_time_deploy_with_no_module_dirs_on_mount(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()

    plan_and_execute(None, mount, source_root=source)

    assert (mount / "engine" / "timer.mpy").read_text() == "FAKE_MPY:timer.py"


def test_dry_run_does_not_delete_stale_files(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    (mount / "app").mkdir()
    stale = mount / "app" / "old_module.py"
    stale.write_text("# stale")

    plan_and_execute(None, mount, source_root=source, dry_run=True)

    assert stale.exists()


def test_dry_run_prune_output_shows_dry_run_prefix(tmp_path: Path, capsys) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    (mount / "app").mkdir()
    (mount / "app" / "old_module.py").write_text("# stale")

    plan_and_execute(None, mount, source_root=source, dry_run=True)

    captured = capsys.readouterr()
    assert "[DRY RUN] PRUNE" in captured.out


def test_summary_includes_pruned_count(tmp_path: Path, capsys) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    (mount / "app").mkdir()
    (mount / "app" / "old_a.py").write_text("# stale")
    (mount / "app" / "old_b.py").write_text("# stale")

    plan_and_execute(None, mount, source_root=source)

    captured = capsys.readouterr()
    assert "2 pruned" in captured.out


def test_scene_flag_sets_default_scene_in_existing_boot_file(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    (mount / "aura-boot.json").write_text(json.dumps({"default_scene": "tag"}))

    plan_and_execute(None, mount, source_root=source, scene="red_light_green_light")

    result = json.loads((mount / "aura-boot.json").read_text())
    assert result["default_scene"] == "red_light_green_light"


def test_scene_flag_preserves_other_boot_values_when_scene_is_set(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    existing_boot_values = {"default_scene": "tag", "brightness": 0.8}
    (mount / "aura-boot.json").write_text(json.dumps(existing_boot_values))

    plan_and_execute(None, mount, source_root=source, scene="hardware_test")

    result = json.loads((mount / "aura-boot.json").read_text())
    assert result["brightness"] == 0.8


def test_scene_flag_creates_boot_file_fresh_when_absent(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()

    plan_and_execute(None, mount, source_root=source, scene="hardware_test")

    result = json.loads((mount / "aura-boot.json").read_text())
    assert result["default_scene"] == "hardware_test"


def test_scene_flag_writes_a_scene_deploy_token_beside_default_scene(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()

    plan_and_execute(None, mount, source_root=source, scene="hardware_test")

    boot_values = json.loads((mount / "aura-boot.json").read_text())
    assert boot_values["default_scene"] == "hardware_test"
    assert boot_values["scene_deploy_token"]


def test_scene_flag_leaves_an_old_aura_settings_json_untouched(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    original_content = json.dumps({"default_scene": "tag"})
    old_path = mount / "aura-settings.json"
    old_path.write_text(original_content)

    plan_and_execute(None, mount, source_root=source, scene="hardware_test")

    assert old_path.read_text() == original_content


def test_each_scene_flag_deploy_writes_a_new_scene_deploy_token(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    boot_path = mount / "aura-boot.json"

    plan_and_execute(None, mount, source_root=source, scene="tag")
    first = json.loads(boot_path.read_text())["scene_deploy_token"]
    plan_and_execute(None, mount, source_root=source, scene="tag")
    second = json.loads(boot_path.read_text())["scene_deploy_token"]

    assert first != second


def test_scene_flag_does_not_write_scene_key_into_device_config(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    existing_config = {
        "pixels": [{"type": "matrix", "cols": 13, "scope_rows": {"personal": [0, 1]}}],
        "buttons": ["D9"],
    }
    original_content = json.dumps(existing_config)
    device_config_path = mount / "aura-device.json"
    device_config_path.write_text(original_content)

    plan_and_execute(None, mount, source_root=source, scene="tag")

    assert device_config_path.read_text() == original_content


def test_omitting_scene_flag_leaves_existing_boot_file_untouched(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    original_content = json.dumps({"default_scene": "tag", "scene_deploy_token": "a1b2"})
    boot_path = mount / "aura-boot.json"
    boot_path.write_text(original_content)

    plan_and_execute(None, mount, source_root=source)

    assert boot_path.read_text() == original_content


def test_scene_flag_with_dry_run_leaves_boot_file_untouched(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    original_content = json.dumps({"default_scene": "tag"})
    boot_path = mount / "aura-boot.json"
    boot_path.write_text(original_content)

    plan_and_execute(
        None,
        mount,
        source_root=source,
        scene="hardware_test",
        dry_run=True,
    )

    assert boot_path.read_text() == original_content


def test_scene_flag_with_dry_run_creates_no_boot_file_when_absent(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()

    plan_and_execute(
        None,
        mount,
        source_root=source,
        scene="hardware_test",
        dry_run=True,
    )

    assert not (mount / "aura-boot.json").exists()


def test_deploy_ships_mpy_not_py_for_compiled_modules(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()

    plan_and_execute(None, mount, source_root=source)

    assert (mount / "app" / "render.mpy").exists()
    assert not (mount / "app" / "render.py").exists()


def test_deploy_replaces_a_native_modules_bytecode_mpy_with_its_architecture_mpy(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source"
    (source / "effects" / "layers").mkdir(parents=True)
    (source / "effects" / "layers" / "pulse_layer.py").write_text("# pulse")
    mount = tmp_path / "mount"
    (mount / "effects" / "layers").mkdir(parents=True)
    (mount / "effects" / "layers" / "pulse_layer.mpy").write_text("old bytecode")

    plan_and_execute(None, mount, source_root=source)

    assert sorted(p.name for p in (mount / "effects" / "layers").iterdir()) == [
        "pulse_layer.armv7emsp.mpy"
    ]


def test_deploy_ships_data_files_raw(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    (source / "packs").mkdir()
    (source / "packs" / "data.json").write_text('{"key": "value"}')
    (source / "packs" / "sounds").mkdir()
    (source / "packs" / "sounds" / "click.wav").write_bytes(b"RIFF")
    mount = tmp_path / "mount"
    mount.mkdir()

    plan_and_execute(None, mount, source_root=source)

    assert (mount / "packs" / "data.json").read_text() == '{"key": "value"}'
    assert (mount / "packs" / "sounds" / "click.wav").read_bytes() == b"RIFF"


def test_deploy_summary_includes_compiled_count(tmp_path: Path, capsys) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()

    plan_and_execute(None, mount, source_root=source)

    captured = capsys.readouterr()
    assert "compiled" in captured.out


def test_deploy_compile_failure_raises_deploy_error_caused_by_the_build_error(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()

    with pytest.raises(DeployError) as raised:
        plan_and_execute(
            None, mount, source_root=source, toolchain=FakeToolchain(failing_compiles=1)
        )

    assert isinstance(raised.value.__cause__, BuildError)


def test_deploy_compile_failure_leaves_mount_untouched(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()

    with pytest.raises(DeployError):
        plan_and_execute(
            None, mount, source_root=source, toolchain=FakeToolchain(failing_compiles=1)
        )

    assert list(mount.rglob("*")) == []


def test_compile_failure_with_scene_flag_leaves_boot_file_untouched(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    original_content = json.dumps({"default_scene": "tag"})
    boot_path = mount / "aura-boot.json"
    boot_path.write_text(original_content)

    with pytest.raises(DeployError):
        plan_and_execute(
            None,
            mount,
            source_root=source,
            toolchain=FakeToolchain(failing_compiles=1),
            scene="hardware_test",
        )

    assert boot_path.read_text() == original_content


def test_deploy_compile_failure_error_names_the_file_and_toolchain_output(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    toolchain = FakeToolchain(failing_compiles=1)

    with pytest.raises(DeployError) as raised:
        plan_and_execute(None, mount, source_root=source, toolchain=toolchain)

    assert str(raised.value) == f"mpy-cross failed on {toolchain.failed[0]}: SyntaxError: oops"


def test_deploy_failure_prints_no_error_line_itself(tmp_path: Path, capsys) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()

    with pytest.raises(DeployError):
        plan_and_execute(
            None, mount, source_root=source, toolchain=FakeToolchain(failing_compiles=1)
        )

    assert capsys.readouterr().err == ""


def test_version_mismatch_with_device_mounted_raises_deploy_error_caused_by_the_version_error(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()

    with pytest.raises(DeployError) as raised:
        plan_and_execute(
            None, mount, source_root=source, toolchain=FakeToolchain(version_mismatch=True)
        )

    assert isinstance(raised.value.__cause__, VersionError)


def test_version_mismatch_with_device_mounted_error_carries_the_toolchain_message(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()

    with pytest.raises(DeployError) as raised:
        plan_and_execute(
            None, mount, source_root=source, toolchain=FakeToolchain(version_mismatch=True)
        )

    assert str(raised.value) == "mpy-cross major version 10 does not match CircuitPython 11.x"


def test_version_mismatch_with_device_mounted_writes_nothing_to_the_mount(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()

    with pytest.raises(DeployError):
        plan_and_execute(
            None,
            mount,
            source_root=source,
            toolchain=FakeToolchain(version_mismatch=True),
            scene="hardware_test",
        )

    assert list(mount.rglob("*")) == []


def test_matching_toolchain_version_deploys_compiled_modules(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()

    plan_and_execute(None, mount, source_root=source)
    assert (mount / "app" / "render.mpy").read_text() == "FAKE_MPY:render.py"


def test_version_mismatch_compiles_nothing(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    toolchain = FakeToolchain(version_mismatch=True)

    with pytest.raises(DeployError):
        plan_and_execute(None, mount, source_root=source, toolchain=toolchain)

    assert toolchain.compiled == []


def test_compiled_deploy_checks_the_toolchain_version_against_the_mount(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    toolchain = FakeToolchain()

    plan_and_execute(None, mount, source_root=source, toolchain=toolchain)

    assert toolchain.checked_mounts == [mount]


def test_dry_run_version_mismatch_raises_deploy_error(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)

    with pytest.raises(DeployError):
        plan_and_execute(
            None,
            tmp_path / "nonexistent",
            source_root=source,
            toolchain=FakeToolchain(version_mismatch=True),
            dry_run=True,
        )


def test_source_mode_ships_raw_py_files_not_compiled_mpy(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()

    plan_and_execute(None, mount, source_root=source, use_source=True)

    assert (mount / "app" / "render.py").exists()
    assert not (mount / "app" / "render.mpy").exists()


def test_source_mode_prunes_orphaned_mpy_left_by_previous_compiled_deploy(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    (mount / "app").mkdir()
    orphaned_mpy = mount / "app" / "render.mpy"
    orphaned_mpy.write_bytes(b"OLD_MPY")

    plan_and_execute(None, mount, source_root=source, use_source=True)

    assert not orphaned_mpy.exists()


def test_source_mode_prunes_every_mpy_under_a_module_directory(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    (mount / "app" / "tests").mkdir(parents=True)
    orphaned_mpy = mount / "app" / "tests" / "old_test.mpy"
    orphaned_mpy.write_bytes(b"OLD_MPY")

    plan_and_execute(None, mount, source_root=source, use_source=True)

    assert not orphaned_mpy.exists()


def test_compiled_mode_prunes_orphaned_py_left_by_previous_source_deploy(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    (mount / "app").mkdir()
    orphaned_py = mount / "app" / "render.py"
    orphaned_py.write_bytes(b"OLD_PY")

    plan_and_execute(None, mount, source_root=source)

    assert not orphaned_py.exists()


def test_source_mode_deploys_intermediate_init_py_for_nested_packages(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()

    plan_and_execute(None, mount, source_root=source, use_source=True)

    assert (mount / "hardware" / "__init__.py").exists()


def test_source_mode_summary_reports_zero_compiled(tmp_path: Path, capsys) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()

    plan_and_execute(None, mount, source_root=source, use_source=True)

    captured = capsys.readouterr()
    assert "0 compiled" in captured.out


@pytest.mark.parametrize("dry_run", [False, True], ids=["live", "dry_run"])
def test_source_mode_never_calls_the_toolchain(tmp_path: Path, dry_run: bool) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    toolchain = FakeToolchain(version_mismatch=True)

    plan_and_execute(
        None, mount, source_root=source, toolchain=toolchain, use_source=True, dry_run=dry_run
    )
    assert toolchain.checked_mounts == []
    assert toolchain.compiled == []


_REPO_ROOT = Path(__file__).parents[2]


@pytest.mark.parametrize("use_source", [False, True], ids=["compiled", "source"])
def test_real_repo_tree_lands_exactly_the_ship_list_and_code_py_on_the_mount(
    tmp_path: Path, use_source: bool
) -> None:
    source = tmp_path / "source"
    for top in {Path(module).parts[0] for module in MODULE_DIRS}:
        shutil.copytree(_REPO_ROOT / top, source / top, ignore=shutil.ignore_patterns("*.pyc"))
    mount = tmp_path / "mount"
    mount.mkdir()
    example = tmp_path / "example.py"
    example.write_text("# demo")

    plan_and_execute(example, mount, source_root=source, use_source=use_source)

    landed = {path.relative_to(mount) for path in mount.rglob("*") if path.is_file()}
    shipped = ship_list(source)
    entries = [*shipped.modules, shipped.boot]
    listed = {
        entry.source_device if use_source else entry.device
        for entry in entries
        if entry is not None
    }
    hardware_init = Path("hardware/__init__.py" if use_source else "hardware/__init__.mpy")
    assert {Path("code.py"), Path("boot.py"), hardware_init} <= landed
    assert landed == listed | {Path("code.py")}


def test_main_exits_1_with_the_error_line_when_the_mount_is_missing(tmp_path: Path, capsys) -> None:
    mount = tmp_path / "nonexistent"

    with pytest.raises(SystemExit) as exited:
        main(["--mount", str(mount)])

    assert exited.value.code == 1
    assert capsys.readouterr().err == (
        f"Error: mount path '{mount}' does not exist or is not a directory.\n"
    )


def test_main_exits_1_with_the_error_line_when_the_mount_is_read_only(
    tmp_path: Path, capsys
) -> None:
    mount = tmp_path / "mount"
    mount.mkdir()
    mount.chmod(0o555)
    try:
        with pytest.raises(SystemExit) as exited:
            main(["--mount", str(mount)])
    finally:
        mount.chmod(0o755)

    assert exited.value.code == 1
    assert capsys.readouterr().err == (
        "Error: CIRCUITPY is read-only. Press Ctrl+C on the device to stop code.py first.\n"
    )


def test_main_exits_1_with_the_error_line_when_the_example_file_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    mount = tmp_path / "mount"
    mount.mkdir()
    monkeypatch.chdir(tmp_path)

    with pytest.raises(SystemExit) as exited:
        main(["nope.py", "--source", "--mount", str(mount)])

    assert exited.value.code == 1
    assert capsys.readouterr().err == (
        "Error: example file 'nope.py' does not exist or is not a file.\n"
    )


def test_main_with_scene_flag_and_a_missing_example_file_leaves_the_mount_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    boot_path = mount / "aura-boot.json"
    original_content = b'{"default_scene": "tag"}'
    boot_path.write_bytes(original_content)
    monkeypatch.chdir(source)

    with pytest.raises(SystemExit):
        main(["nope.py", "--source", "--mount", str(mount), "--scene", "hardware_test"])

    assert boot_path.read_bytes() == original_content
    assert list(mount.rglob("*")) == [boot_path]


def test_main_deploys_source_modules_to_the_mount(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    monkeypatch.chdir(source)

    main(["--mount", str(mount), "--source"])

    assert (mount / "engine" / "timer.py").exists()


def test_main_with_dry_run_flag_writes_nothing_to_the_mount(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    monkeypatch.chdir(source)

    main(["--mount", str(mount), "--source", "--dry-run"])

    assert list(mount.rglob("*")) == []


def test_main_with_scene_flag_records_that_scene_on_the_mount(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    mount = tmp_path / "mount"
    mount.mkdir()
    monkeypatch.chdir(source)

    main(["--mount", str(mount), "--source", "--scene", "hardware_test"])

    boot_values = json.loads((mount / "aura-boot.json").read_text())
    assert boot_values["default_scene"] == "hardware_test"


def test_compiled_deploy_from_the_command_line_needs_the_boards_boot_out_txt(
    tmp_path: Path, capsys
) -> None:
    mount = tmp_path / "mount"
    mount.mkdir()

    rc = run_deploy_cli(None, mount)

    assert rc == 1
    assert capsys.readouterr().err == (
        f"Error: boot_out.txt not found at '{mount / 'boot_out.txt'}'. "
        "Ensure the device is mounted and has booted at least once.\n"
    )


def test_deploy_runs_as_a_script_file_outside_the_repo_root(tmp_path: Path) -> None:
    env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}

    result = subprocess.run(
        [sys.executable, str(_REPO_ROOT / "scripts" / "deploy.py"), "--help"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
