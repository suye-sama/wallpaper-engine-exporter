from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Callable
from contextlib import ExitStack
from tempfile import TemporaryDirectory
from threading import Event
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .wallpaper_engine.compose_we_auto import analyze_scene, compose_auto

from .wallpaper_engine.compose_we_static import EmptyComposition
from .indexer import DIRECT_MEDIA_SUFFIXES, DIRECT_VIDEO_SUFFIXES, WallpaperEntry
from .paths import export_folder_for, wallpaper_file_stem
from .settings import AppSettings


@dataclass(frozen=True)
class ExportOptions:
    allow_render_capture: bool = False
    width: int | None = None
    height: int | None = None
    render_capture_count: int = 5
    render_capture_interval: float = 0.3
    confirm_render: Callable[[str], bool] | None = None
    cancel_event: Event | None = None


@dataclass(frozen=True)
class ExportResult:
    method: str
    output_dir: Path
    files: dict[str, Path] = field(default_factory=dict)
    message: str = ""


class ExportNeedsRenderCapture(RuntimeError):
    pass


def export_wallpaper(
    entry: WallpaperEntry, settings: AppSettings, options: ExportOptions
) -> ExportResult:
    stem = wallpaper_file_stem(entry.title, entry.workshop_id)
    if _is_direct_media(entry.main_file):
        suffix = entry.main_file.suffix.lower()
        output_dir = export_folder_for(settings.export_root, video=suffix in DIRECT_VIDEO_SUFFIXES)
        output_dir.mkdir(parents=True, exist_ok=True)
        return _export_direct_media(entry, output_dir, stem, suffix)

    scene_root = _scene_root_for(entry)
    if scene_root is None:
        raise RuntimeError(f"找不到可导出的媒体或场景：{entry.title}")

    output_dir = export_folder_for(settings.export_root)
    with ExitStack() as cleanup:
        package = _scene_pkg_for(entry, scene_root)
        if package.is_file():
            scene_root = Path(cleanup.enter_context(TemporaryDirectory(prefix="we_scene_")))
            extract_scene_pkg(package, scene_root, settings.repkg_path)
        if not (scene_root / "scene.json").is_file():
            raise RuntimeError(f"找不到 scene.json：{scene_root}")

        analysis = analyze_scene(scene_root)
        reason = "；".join(analysis.reasons)
        if analysis.method == "static":
            output_dir.mkdir(parents=True, exist_ok=True)
            output_path = output_dir / f"{stem} - 合成.png"
            try:
                result = compose_auto(scene_root, output_path, force="static", fallback_to_render=False)
            except EmptyComposition as exc:
                reason = str(exc)
            else:
                if "summary" in result and package.is_file():
                    result["summary"]["input"] = str(package)
                return _finish_scene_export(entry, output_dir, stem, "static", output_path, result)

        if not options.allow_render_capture:
            if options.confirm_render is None:
                raise ExportNeedsRenderCapture(reason)
            if not options.confirm_render(reason):
                raise InterruptedError("已取消抓图")

        # Publish only after all candidate frames were captured successfully.
        output_dir.mkdir(parents=True, exist_ok=True)
        staging = Path(cleanup.enter_context(TemporaryDirectory(dir=output_dir)))
        output_path = output_dir / f"{stem} - 抓图.png"
        render_input = entry.root / "project.json"
        if not render_input.is_file():
            render_input = package if package.is_file() else scene_root
        result = compose_auto(
            scene_root, staging / output_path.name, render_input=render_input, force="render",
            width=options.width, height=options.height, wallpaper_exe=settings.wallpaper_exe,
            capture_count=options.render_capture_count,
            capture_interval=options.render_capture_interval, background=True,
            cancel_event=options.cancel_event,
        )
        if options.cancel_event is not None and options.cancel_event.is_set():
            raise InterruptedError("已取消抓图")
        summary = result["summary"]
        destinations = []
        for candidate in summary["outputs"]:
            captured = Path(candidate)
            dest = output_dir / captured.name
            captured.replace(dest)
            destinations.append(str(dest))
        summary["outputs"] = destinations
        summary["output"] = result["output"] = str(output_path)
        return _finish_scene_export(entry, output_dir, stem, "render", output_path, result)


def _finish_scene_export(
    entry: WallpaperEntry, output_dir: Path, stem: str, method: str, output_path: Path,
    result: dict[str, Any],
) -> ExportResult:
    files = _render_files(method, output_path, result)
    _copy_preview(entry, output_dir, stem, files)
    _write_info(entry, output_dir, stem, method, files, result)
    return ExportResult(method=method, output_dir=output_dir, files=files)


def _export_direct_media(
    entry: WallpaperEntry, output_dir: Path, stem: str, suffix: str,
) -> ExportResult:
    assert entry.main_file is not None
    output_path = output_dir / f"{stem}{suffix}"
    shutil.copy2(entry.main_file, output_path)
    files = {"original": output_path}
    _copy_preview(entry, output_dir, stem, files)
    _write_info(entry, output_dir, stem, "direct", files, {})
    return ExportResult(method="direct", output_dir=output_dir, files=files)


def _is_direct_media(path: Path | None) -> bool:
    return bool(path and path.suffix.lower() in DIRECT_MEDIA_SUFFIXES and path.exists())


def _render_files(method: str, output_path: Path, result: dict[str, Any]) -> dict[str, Path]:
    if method != "render":
        return {method: output_path}

    outputs = result.get("summary", {}).get("outputs") or [str(output_path)]
    files: dict[str, Path] = {}
    for index, item in enumerate(outputs):
        key = "render" if index == 0 else f"render_{index + 1:02d}"
        files[key] = Path(item)
    return files


def _scene_root_for(entry: WallpaperEntry) -> Path | None:
    if entry.has_scene_json or (entry.root / "scene.json").exists():
        return entry.root
    if entry.main_file and entry.main_file.name.lower() == "scene.json":
        return entry.main_file.parent
    return entry.root if entry.project_type == "scene" else None


def _scene_pkg_for(entry: WallpaperEntry, scene_root: Path) -> Path:
    if entry.main_file and entry.main_file.name.lower() == "scene.pkg":
        return entry.main_file
    return scene_root / "scene.pkg"


def extract_scene_pkg(scene_pkg: Path, destination: Path, repkg_path: Path) -> None:
    if not repkg_path.exists():
        raise FileNotFoundError(f"RePKG.exe not found: {repkg_path}")
    if not scene_pkg.exists():
        raise FileNotFoundError(f"scene.pkg not found: {scene_pkg}")

    destination.mkdir(parents=True, exist_ok=True)
    command = [
        str(repkg_path),
        "extract",
        str(scene_pkg),
        "-o",
        str(destination),
        "--overwrite",
    ]
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if completed.returncode != 0:
        details = (completed.stderr or completed.stdout or "").strip()
        raise RuntimeError(f"RePKG extraction failed: {details}")
    if not (destination / "scene.json").exists():
        details = (completed.stdout or completed.stderr or "").strip()
        raise RuntimeError(f"RePKG extraction did not create scene.json: {details}")


def _copy_preview(
    entry: WallpaperEntry, output_dir: Path, stem: str, files: dict[str, Path]
) -> None:
    if not entry.preview_path or not entry.preview_path.exists():
        return
    preview_path = output_dir / f"{stem} - 预览{entry.preview_path.suffix.lower()}"
    shutil.copy2(entry.preview_path, preview_path)
    files["preview"] = preview_path


def _write_info(
    entry: WallpaperEntry,
    output_dir: Path,
    stem: str,
    method: str,
    files: dict[str, Path],
    detail: dict[str, Any],
) -> None:
    info_path = output_dir / f"{stem} - 信息.json"
    payload = {
        "title": entry.title,
        "workshop_id": entry.workshop_id,
        "source_path": str(entry.root),
        "method": method,
        "files": {key: str(value) for key, value in files.items()},
        "detail": detail,
        "exported_at": datetime.now(timezone.utc).isoformat(),
    }
    info_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    files["info"] = info_path
