from pathlib import Path

from wallpaper_exporter import settings


ROOT = Path(__file__).resolve().parents[1]


def test_runtime_root_uses_pyinstaller_meipass(monkeypatch, tmp_path):
    monkeypatch.setattr(settings.sys, "frozen", True, raising=False)
    monkeypatch.setattr(settings.sys, "_MEIPASS", str(tmp_path), raising=False)

    assert settings.runtime_root() == tmp_path


def test_settings_root_uses_executable_directory_when_frozen(monkeypatch, tmp_path):
    exe = tmp_path / "WallpaperExporter.exe"
    exe.write_bytes(b"")
    monkeypatch.setattr(settings.sys, "frozen", True, raising=False)
    monkeypatch.setattr(settings.sys, "executable", str(exe), raising=False)

    assert settings.settings_root() == tmp_path


def test_default_settings_path_uses_settings_root_when_frozen(monkeypatch, tmp_path):
    exe = tmp_path / "WallpaperExporter.exe"
    exe.write_bytes(b"")
    monkeypatch.setattr(settings.sys, "frozen", True, raising=False)
    monkeypatch.setattr(settings.sys, "executable", str(exe), raising=False)

    assert (
        settings.default_settings_path()
        == tmp_path / "wallpaper_exporter_settings.json"
    )


def test_windows_build_script_bundles_repkg_and_entrypoint():
    script = ROOT / "scripts" / "build_windows.ps1"

    text = script.read_text(encoding="utf-8")

    assert "PyInstaller" in text
    assert "tools\\RePKG\\RePKG.exe" in text
    assert "pyinstaller_entry.py" in text
    assert "--add-data" in text


def test_windows_build_script_strips_unused_heavy_binaries():
    text = (ROOT / "scripts" / "build_windows.ps1").read_text(encoding="utf-8")

    for name in ("opengl32sw.dll", "qt6quick.dll", "qt6pdf.dll", "PIL._avif"):
        assert name in text


def test_build_requirements_include_pyinstaller():
    text = (ROOT / "requirements-build.txt").read_text(encoding="utf-8")

    assert "PyInstaller" in text
