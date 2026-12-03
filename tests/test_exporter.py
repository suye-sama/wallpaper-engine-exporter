import json

import pytest

from wallpaper_exporter.exporter import (
    ExportNeedsRenderCapture,
    ExportOptions,
    extract_scene_pkg,
    export_wallpaper,
)
from wallpaper_exporter.indexer import WallpaperEntry
from wallpaper_exporter.settings import AppSettings


def make_settings(tmp_path):
    return AppSettings(
        workshop_dir=tmp_path / "workshop",
        export_root=tmp_path / "exports",
        repkg_path=tmp_path / "RePKG.exe",
        wallpaper_exe=tmp_path / "wallpaper64.exe",
    )


def test_export_wallpaper_copies_direct_image_and_writes_info(tmp_path):
    source = tmp_path / "image.png"
    source.write_bytes(b"png")
    entry = WallpaperEntry(
        workshop_id="1",
        title="A:B",
        root=tmp_path,
        project_type="image",
        main_file=source,
    )

    result = export_wallpaper(entry, make_settings(tmp_path), ExportOptions())

    output_dir = tmp_path / "exports" / "导出原图"
    info = json.loads((output_dir / "A_B [1] - 信息.json").read_text(encoding="utf-8"))
    assert result.method == "direct"
    assert result.output_dir == output_dir
    assert (output_dir / "A_B [1].png").read_bytes() == b"png"
    assert info["workshop_id"] == "1"
    assert info["method"] == "direct"


def test_export_wallpaper_copies_direct_video_and_writes_info(tmp_path):
    source = tmp_path / "[ 4K-60 ] SilverVale.mp4"
    source.write_bytes(b"mp4")
    entry = WallpaperEntry(
        workshop_id="3611760129",
        title="Silvervale Summer 2025 [4K-60FPS]",
        root=tmp_path,
        project_type="video",
        main_file=source,
    )

    result = export_wallpaper(entry, make_settings(tmp_path), ExportOptions())

    output_dir = tmp_path / "exports" / "导出视频"
    stem = "Silvervale Summer 2025 [4K-60FPS] [3611760129]"
    info = json.loads((output_dir / f"{stem} - 信息.json").read_text(encoding="utf-8"))
    assert result.method == "direct"
    assert result.output_dir == output_dir
    assert (output_dir / f"{stem}.mp4").read_bytes() == b"mp4"
    assert info["workshop_id"] == "3611760129"
    assert info["files"]["original"].endswith(f"{stem}.mp4")


def test_export_wallpaper_requires_confirmation_for_render_scene(tmp_path, monkeypatch):
    scene_dir = tmp_path / "scene"
    scene_dir.mkdir()
    (scene_dir / "scene.json").write_text(
        '{"general":{"orthogonalprojection":{"width":1,"height":1}},"objects":[]}',
        encoding="utf-8",
    )
    entry = WallpaperEntry(
        workshop_id="2",
        title="Render",
        root=scene_dir,
        project_type="scene",
        main_file=scene_dir / "scene.pkg",
        has_scene_json=True,
    )

    def fake_compose_auto(*args, **kwargs):
        return {
            "method": "render",
            "output": str(kwargs.get("output_path") or args[1]),
            "analysis": {"reasons": ["puppet"]},
        }

    monkeypatch.setattr("wallpaper_exporter.exporter.compose_auto", fake_compose_auto)

    with pytest.raises(ExportNeedsRenderCapture):
        export_wallpaper(
            entry,
            make_settings(tmp_path),
            ExportOptions(allow_render_capture=False),
        )


def test_export_wallpaper_renders_burst_candidates_when_allowed(tmp_path, monkeypatch):
    scene_dir = tmp_path / "scene"
    scene_dir.mkdir()
    (scene_dir / "scene.json").write_text(
        '{"general":{"orthogonalprojection":{"width":1,"height":1}},"objects":[]}',
        encoding="utf-8",
    )
    entry = WallpaperEntry(
        workshop_id="2",
        title="Render",
        root=scene_dir,
        project_type="scene",
        main_file=scene_dir / "scene.pkg",
        has_scene_json=True,
    )
    calls = []

    class RenderAnalysis:
        method = "render"
        reasons = ["puppet"]

    def fake_compose_auto(input_path, output_path, **kwargs):
        calls.append((input_path, output_path, kwargs))
        second = output_path.with_stem(f"{output_path.stem}_02")
        output_path.write_bytes(b"frame1")
        second.write_bytes(b"frame2")
        return {
            "method": "render",
            "summary": {"outputs": [str(output_path), str(second)]},
        }

    monkeypatch.setattr("wallpaper_exporter.exporter.analyze_scene", lambda path: RenderAnalysis())
    monkeypatch.setattr("wallpaper_exporter.exporter.compose_auto", fake_compose_auto)

    result = export_wallpaper(
        entry,
        make_settings(tmp_path),
        ExportOptions(allow_render_capture=True),
    )

    assert result.method == "render"
    assert calls[0][2]["capture_count"] == 5
    assert calls[0][2]["capture_interval"] == 0.3
    assert result.output_dir == tmp_path / "exports" / "导出原图"
    assert result.files["render"].name == "Render [2] - 抓图.png"
    assert result.files["render_02"].name == "Render [2] - 抓图_02.png"


def test_export_wallpaper_extracts_scene_pkg_before_composing(tmp_path, monkeypatch):
    item = tmp_path / "item"
    item.mkdir()
    scene_pkg = item / "scene.pkg"
    scene_pkg.write_bytes(b"pkg")
    (item / "scene.json").write_text("stale extraction")
    entry = WallpaperEntry(
        workshop_id="3",
        title="Packed",
        root=item,
        project_type="scene",
        main_file=scene_pkg,
        has_scene_pkg=True,
    )
    settings = make_settings(tmp_path)
    settings.repkg_path.write_bytes(b"exe")
    calls = []

    def fake_extract(pkg, destination, repkg):
        calls.append((pkg, destination, repkg))
        (destination / "scene.json").write_text(
            '{"general":{"orthogonalprojection":{"width":1,"height":1}},"objects":[]}',
            encoding="utf-8",
        )

    def fake_compose_auto(input_path, output_path, **kwargs):
        output_path.write_bytes(b"png")
        return {"method": "static", "analysis": {"reasons": ["regular"]}}

    monkeypatch.setattr(
        "wallpaper_exporter.exporter.extract_scene_pkg",
        fake_extract,
        raising=False,
    )
    monkeypatch.setattr("wallpaper_exporter.exporter.compose_auto", fake_compose_auto)

    from wallpaper_exporter.wallpaper_engine.compose_we_auto import SceneAnalysis
    monkeypatch.setattr("wallpaper_exporter.exporter.analyze_scene", lambda path: SceneAnalysis("static"))
    result = export_wallpaper(entry, settings, ExportOptions())

    assert result.method == "static"
    pkg, destination, tool = calls[0]
    assert (pkg, tool) == (scene_pkg, settings.repkg_path)
    assert not destination.is_relative_to(item)
    assert not destination.exists()
    assert (item / "scene.json").read_text() == "stale extraction"


def test_extract_scene_pkg_uses_overwrite_flag(tmp_path, monkeypatch):
    repkg = tmp_path / "RePKG.exe"
    repkg.write_bytes(b"exe")
    scene_pkg = tmp_path / "scene.pkg"
    scene_pkg.write_bytes(b"pkg")
    destination = tmp_path / "out"
    commands = []

    class Completed:
        returncode = 0
        stdout = "ok"
        stderr = ""

    def fake_run(command, **kwargs):
        commands.append(command)
        (destination / "scene.json").write_text("{}", encoding="utf-8")
        return Completed()

    monkeypatch.setattr("wallpaper_exporter.exporter.subprocess.run", fake_run)

    extract_scene_pkg(scene_pkg, destination, repkg)

    assert commands == [
        [str(repkg), "extract", str(scene_pkg), "-o", str(destination), "--overwrite"]
    ]
