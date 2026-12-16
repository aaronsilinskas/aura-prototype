"""Tests for the build stage: compile .py -> .mpy into a staging tree."""

import os
from pathlib import Path

import pytest

from scripts.build import BuildError, build
from scripts.ship_list import ship_list


def fake_compile(src: Path, dest: Path, arch: str | None) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(f"FAKE_MPY:{src.name}")


def make_source_tree(root: Path) -> None:
    """Create a minimal fake source tree that mirrors the real repo layout."""
    (root / "app").mkdir()
    (root / "app" / "__init__.py").write_text("# effects init")
    (root / "app" / "render.py").write_text("# render")

    (root / "engine").mkdir()
    (root / "engine" / "timer.py").write_text("# timer")

    (root / "magic").mkdir()
    (root / "magic" / "aura.py").write_text("# aura")

    (root / "packs").mkdir()
    (root / "packs" / "__init__.py").write_text("")
    (root / "packs" / "data.json").write_text('{"key": "value"}')
    (root / "packs" / "readme.txt").write_text("notes")
    (root / "packs" / "sounds").mkdir()
    (root / "packs" / "sounds" / "click.wav").write_bytes(b"RIFF")

    (root / "hardware").mkdir()
    (root / "hardware" / "__init__.py").write_text("")
    (root / "hardware" / "shared").mkdir()
    (root / "hardware" / "shared" / "__init__.py").write_text("# hw shared init")
    (root / "hardware" / "shared" / "matrix_output.py").write_text("# matrix_output")


def test_python_module_is_compiled_to_mpy_in_staging_tree(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    staging = tmp_path / "build"

    build(ship_list(source).modules, source_root=source, staging_root=staging, compile=fake_compile)

    assert (staging / "app" / "render.mpy").exists()


def test_init_py_is_compiled_to_mpy(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    staging = tmp_path / "build"

    build(ship_list(source).modules, source_root=source, staging_root=staging, compile=fake_compile)

    assert (staging / "app" / "__init__.mpy").exists()


def test_source_py_is_not_present_in_staging_tree(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    staging = tmp_path / "build"

    build(ship_list(source).modules, source_root=source, staging_root=staging, compile=fake_compile)

    assert not (staging / "app" / "render.py").exists()
    assert not (staging / "app" / "__init__.py").exists()


def test_python_modules_in_every_module_directory_are_compiled(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    staging = tmp_path / "build"

    build(ship_list(source).modules, source_root=source, staging_root=staging, compile=fake_compile)

    assert (staging / "app" / "render.mpy").exists()
    assert (staging / "engine" / "timer.mpy").exists()
    assert (staging / "magic" / "aura.mpy").exists()
    assert (staging / "packs" / "__init__.mpy").exists()


def test_hardware_subdirectory_modules_are_compiled(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    staging = tmp_path / "build"

    build(ship_list(source).modules, source_root=source, staging_root=staging, compile=fake_compile)

    assert (staging / "hardware" / "shared" / "matrix_output.mpy").exists()
    assert (staging / "hardware" / "shared" / "__init__.mpy").exists()


def test_intermediate_package_inits_are_compiled(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    staging = tmp_path / "build"

    build(ship_list(source).modules, source_root=source, staging_root=staging, compile=fake_compile)

    assert (staging / "hardware" / "__init__.mpy").exists()


def test_json_file_is_copied_raw(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    staging = tmp_path / "build"

    build(ship_list(source).modules, source_root=source, staging_root=staging, compile=fake_compile)

    assert (staging / "packs" / "data.json").read_text() == '{"key": "value"}'


def test_txt_file_is_copied_raw(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    staging = tmp_path / "build"

    build(ship_list(source).modules, source_root=source, staging_root=staging, compile=fake_compile)

    assert (staging / "packs" / "readme.txt").read_text() == "notes"


def test_wav_file_is_copied_raw(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    staging = tmp_path / "build"

    build(ship_list(source).modules, source_root=source, staging_root=staging, compile=fake_compile)

    assert (staging / "packs" / "sounds" / "click.wav").read_bytes() == b"RIFF"


def test_compile_failure_raises_build_error(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    staging = tmp_path / "build"
    target_file = "render.py"

    def failing_compile(src: Path, dest: Path, arch: str | None) -> None:
        if src.name == target_file:
            raise BuildError(f"mpy-cross failed on {src}: SyntaxError: bad syntax")
        fake_compile(src, dest, arch)

    with pytest.raises(BuildError) as exc_info:
        build(
            ship_list(source).modules,
            source_root=source,
            staging_root=staging,
            compile=failing_compile,
        )

    assert "render.py" in str(exc_info.value)
    assert "SyntaxError" in str(exc_info.value)


def test_compile_failure_leaves_no_partial_staging_tree(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    staging = tmp_path / "build"
    compiled: list[str] = []

    def first_fails_compile(src: Path, dest: Path, arch: str | None) -> None:
        if not compiled:
            compiled.append(src.name)
            raise BuildError(f"mpy-cross failed on {src}: error")
        fake_compile(src, dest, arch)

    with pytest.raises(BuildError):
        build(
            ship_list(source).modules,
            source_root=source,
            staging_root=staging,
            compile=first_fails_compile,
        )

    assert not staging.exists() or not any(staging.rglob("*.mpy"))


def test_build_returns_compiled_count(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    staging = tmp_path / "build"

    result = build(
        ship_list(source).modules, source_root=source, staging_root=staging, compile=fake_compile
    )

    assert result.compiled > 0


def test_build_compiled_count_matches_py_files_processed(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "app").mkdir()
    (source / "app" / "render.py").write_text("# render")
    staging = tmp_path / "build"

    result = build(
        ship_list(source).modules, source_root=source, staging_root=staging, compile=fake_compile
    )

    assert result.compiled == 1


def test_unchanged_module_is_skipped_on_second_build(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_source_tree(source)
    staging = tmp_path / "build"
    compile_calls: list[str] = []

    def tracking_compile(src: Path, dest: Path, arch: str | None) -> None:
        compile_calls.append(src.name)
        fake_compile(src, dest, arch)

    build(
        ship_list(source).modules,
        source_root=source,
        staging_root=staging,
        compile=tracking_compile,
    )
    compile_calls.clear()

    result = build(
        ship_list(source).modules,
        source_root=source,
        staging_root=staging,
        compile=tracking_compile,
    )

    assert compile_calls == []
    assert result.skipped > 0


def test_changed_module_is_recompiled_on_second_build(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "app").mkdir()
    render_py = source / "app" / "render.py"
    render_py.write_text("# original")
    staging = tmp_path / "build"
    compile_calls: list[str] = []

    def tracking_compile(src: Path, dest: Path, arch: str | None) -> None:
        compile_calls.append(src.name)
        fake_compile(src, dest, arch)

    build(
        ship_list(source).modules,
        source_root=source,
        staging_root=staging,
        compile=tracking_compile,
    )
    compile_calls.clear()

    render_py.write_text("# modified")

    result = build(
        ship_list(source).modules,
        source_root=source,
        staging_root=staging,
        compile=tracking_compile,
    )

    assert "render.py" in compile_calls
    assert result.compiled >= 1


def test_only_changed_module_is_recompiled_not_unchanged_sibling(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "app").mkdir()
    render_py = source / "app" / "render.py"
    render_py.write_text("# original render")
    (source / "app" / "palette.py").write_text("# palette")
    staging = tmp_path / "build"
    compile_calls: list[str] = []

    def tracking_compile(src: Path, dest: Path, arch: str | None) -> None:
        compile_calls.append(src.name)
        fake_compile(src, dest, arch)

    build(
        ship_list(source).modules,
        source_root=source,
        staging_root=staging,
        compile=tracking_compile,
    )
    compile_calls.clear()

    render_py.write_text("# modified render")

    result = build(
        ship_list(source).modules,
        source_root=source,
        staging_root=staging,
        compile=tracking_compile,
    )

    assert "render.py" in compile_calls
    assert "palette.py" not in compile_calls
    assert result.compiled == 1
    assert result.skipped >= 1


def test_deleted_source_py_is_pruned_from_staging_tree(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "app").mkdir()
    render_py = source / "app" / "render.py"
    render_py.write_text("# render")
    (source / "app" / "palette.py").write_text("# palette")
    staging = tmp_path / "build"

    build(ship_list(source).modules, source_root=source, staging_root=staging, compile=fake_compile)
    render_py.unlink()

    result = build(
        ship_list(source).modules, source_root=source, staging_root=staging, compile=fake_compile
    )

    assert not (staging / "app" / "render.mpy").exists()
    assert result.pruned >= 1


def test_multiple_deleted_sources_are_all_pruned_from_staging_tree(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "app").mkdir()
    (source / "app" / "a.py").write_text("# a")
    (source / "app" / "b.py").write_text("# b")
    (source / "app" / "c.py").write_text("# c")
    staging = tmp_path / "build"

    build(ship_list(source).modules, source_root=source, staging_root=staging, compile=fake_compile)

    (source / "app" / "a.py").unlink()
    (source / "app" / "b.py").unlink()

    result = build(
        ship_list(source).modules, source_root=source, staging_root=staging, compile=fake_compile
    )

    assert result.pruned == 2
    assert not (staging / "app" / "a.mpy").exists()
    assert not (staging / "app" / "b.mpy").exists()
    assert (staging / "app" / "c.mpy").exists()


def test_skip_decision_uses_content_hash_not_mtime(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "app").mkdir()
    render_py = source / "app" / "render.py"
    render_py.write_text("# original")
    staging = tmp_path / "build"
    compile_calls: list[str] = []

    def tracking_compile(src: Path, dest: Path, arch: str | None) -> None:
        compile_calls.append(src.name)
        fake_compile(src, dest, arch)

    build(
        ship_list(source).modules,
        source_root=source,
        staging_root=staging,
        compile=tracking_compile,
    )
    compile_calls.clear()

    # Backdate mtime to simulate an edit within the FAT32 2-second tolerance window.
    orig_mtime = render_py.stat().st_mtime
    render_py.write_text("# different content — should trigger recompile")
    os.utime(render_py, (orig_mtime, orig_mtime))

    result = build(
        ship_list(source).modules,
        source_root=source,
        staging_root=staging,
        compile=tracking_compile,
    )

    assert "render.py" in compile_calls
    assert result.compiled >= 1


def test_module_with_identical_content_is_skipped_even_when_mtime_advances(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "app").mkdir()
    render_py = source / "app" / "render.py"
    render_py.write_text("# same content")
    staging = tmp_path / "build"
    compile_calls: list[str] = []

    def tracking_compile(src: Path, dest: Path, arch: str | None) -> None:
        compile_calls.append(src.name)
        fake_compile(src, dest, arch)

    build(
        ship_list(source).modules,
        source_root=source,
        staging_root=staging,
        compile=tracking_compile,
    )
    compile_calls.clear()

    new_mtime = render_py.stat().st_mtime + 10
    os.utime(render_py, (new_mtime, new_mtime))

    result = build(
        ship_list(source).modules,
        source_root=source,
        staging_root=staging,
        compile=tracking_compile,
    )

    assert compile_calls == []
    assert result.skipped >= 1


def test_first_build_compiles_all_modules_with_no_prior_staging_tree(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "app").mkdir()
    (source / "app" / "render.py").write_text("# render")
    (source / "app" / "palette.py").write_text("# palette")
    staging = tmp_path / "build"
    compile_calls: list[str] = []

    def tracking_compile(src: Path, dest: Path, arch: str | None) -> None:
        compile_calls.append(src.name)
        fake_compile(src, dest, arch)

    result = build(
        ship_list(source).modules,
        source_root=source,
        staging_root=staging,
        compile=tracking_compile,
    )

    assert sorted(compile_calls) == ["palette.py", "render.py"]
    assert result.compiled == 2
    assert result.skipped == 0


def test_deleted_raw_data_file_is_pruned_from_staging_tree(tmp_path: Path) -> None:
    source = tmp_path / "source"
    (source / "packs").mkdir(parents=True)
    data = source / "packs" / "data.json"
    data.write_text("{}")
    staging = tmp_path / "build"

    build(ship_list(source).modules, source_root=source, staging_root=staging, compile=fake_compile)
    data.unlink()

    result = build(
        ship_list(source).modules, source_root=source, staging_root=staging, compile=fake_compile
    )

    assert not (staging / "packs" / "data.json").exists()
    assert result.pruned == 1


def test_staged_file_the_ship_list_does_not_produce_is_pruned(tmp_path: Path) -> None:
    source = tmp_path / "source"
    (source / "app").mkdir(parents=True)
    (source / "app" / "render.py").write_text("# render")
    staging = tmp_path / "build"
    (staging / "rules").mkdir(parents=True)
    (staging / "rules" / "__init__.mpy").write_text("left by an older build")

    build(ship_list(source).modules, source_root=source, staging_root=staging, compile=fake_compile)

    assert not (staging / "rules").exists()


def test_board_boot_py_is_not_staged(tmp_path: Path) -> None:
    source = tmp_path / "source"
    (source / "hardware" / "circuitpython").mkdir(parents=True)
    (source / "hardware" / "circuitpython" / "boot.py").write_text("# boot")
    staging = tmp_path / "build"

    build(ship_list(source).modules, source_root=source, staging_root=staging, compile=fake_compile)

    assert not any(path.is_file() for path in staging.rglob("*"))


def test_module_under_a_native_path_is_compiled_for_its_architecture(tmp_path: Path) -> None:
    source = tmp_path / "source"
    (source / "effects" / "layers").mkdir(parents=True)
    (source / "effects" / "layers" / "sparkle_layer.py").write_text("# sparkle")
    (source / "engine").mkdir()
    (source / "engine" / "timer.py").write_text("# timer")
    staging = tmp_path / "staging"
    archs: dict[str, str | None] = {}

    def tracking_compile(src: Path, dest: Path, arch: str | None) -> None:
        archs[dest.relative_to(staging).as_posix()] = arch
        fake_compile(src, dest, arch)

    build(
        ship_list(source).modules,
        source_root=source,
        staging_root=staging,
        compile=tracking_compile,
    )

    assert archs == {
        "effects/layers/sparkle_layer.armv7emsp.mpy": "armv7emsp",
        "engine/timer.mpy": None,
    }
