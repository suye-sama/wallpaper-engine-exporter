import os
import time
from threading import get_ident

import pytest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from wallpaper_exporter import ui as ui_module
from wallpaper_exporter.exporter import (
    ExportResult,
)
from wallpaper_exporter.indexer import WallpaperEntry
from wallpaper_exporter.settings import AppSettings
from wallpaper_exporter.ui import MainWindow, _status_for_entry, grid_column_count


def _settings(tmp_path) -> AppSettings:
    return AppSettings(
        workshop_dir=tmp_path / "workshop",
        export_root=tmp_path / "exports",
        repkg_path=tmp_path / "RePKG.exe",
        wallpaper_exe=tmp_path / "wallpaper64.exe",
    )


def test_grid_column_count_preserves_large_covers_across_window_sizes():
    assert grid_column_count(1600) == 6
    assert grid_column_count(1130) == 4
    assert grid_column_count(992) == 4
    assert grid_column_count(991) == 3
    assert grid_column_count(179) == 1


def test_main_window_can_be_created_without_scanning(tmp_path):
    app = QApplication.instance() or QApplication([])
    settings = _settings(tmp_path)

    window = MainWindow(settings=settings, auto_scan=False)

    assert window.windowTitle() == "Wallpaper 原图导出"
    assert window.open_button.text() == "打开输出"
    assert not window.open_button.isEnabled()
    window.close()
    app.processEvents()


def test_filter_rebuilds_a_wallpaper_card_for_each_matching_entry(tmp_path):
    app = QApplication.instance() or QApplication([])
    window = MainWindow(settings=_settings(tmp_path), auto_scan=False)
    first = WallpaperEntry("100", "First beach", tmp_path / "100")
    second = WallpaperEntry("200", "Second beach", tmp_path / "200")
    third = WallpaperEntry("300", "Mountain", tmp_path / "300")

    window.entries = [first, second, third]
    window._apply_filter()

    assert [card.entry for card in window.cards] == [first, second, third]
    assert window.count_label.text() == "3 项"

    window.search_edit.setText("beach")

    assert [card.entry for card in window.cards] == [first, second]
    assert window.count_label.text() == "2 项"
    window.close()
    app.processEvents()


def test_resizing_the_gallery_reflows_existing_cards_with_widescreen_covers(tmp_path):
    app = QApplication.instance() or QApplication([])
    window = MainWindow(settings=_settings(tmp_path), auto_scan=False)
    window.entries = [WallpaperEntry(str(i), f"Wallpaper {i}", tmp_path) for i in range(8)]
    window._apply_filter()
    window.show()
    app.processEvents()
    first = window.cards[0]
    assert window.gallery_layout.itemAtPosition(0, 3).widget() is window.cards[3]

    window.resize(800, 600)
    app.processEvents()
    assert window.cards[0] is first
    assert window.gallery_layout.itemAtPosition(1, 0).widget() is window.cards[3]
    preview = first.preview_label.size()
    assert preview.height() == pytest.approx(preview.width() * 9 / 16, abs=1)
    assert window.gallery_scroll.horizontalScrollBar().maximum() == 0
    window.close()


def wait_until(app, condition):
    deadline = time.monotonic() + 3
    while not condition():
        assert time.monotonic() < deadline
        app.processEvents()
        time.sleep(0.002)


def test_card_export_uses_its_own_entry_and_enables_open_output(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    window = MainWindow(settings=_settings(tmp_path), auto_scan=False)
    entry = WallpaperEntry("100", "Export me", tmp_path / "100")
    calls = []

    def export(selected, settings, options):
        calls.append((selected, get_ident()))
        return ExportResult(method="direct", output_dir=settings.export_root)

    monkeypatch.setattr(ui_module, "export_wallpaper", export)
    window.entries = [entry]
    window._apply_filter()
    window.cards[0].export_button.click()
    wait_until(app, lambda: window.worker is None)
    assert calls[0][0] is entry
    assert calls[0][1] != get_ident()
    assert window.last_output_dir == window.settings.export_root
    assert window.open_button.isEnabled()
    window.close()


def test_invalid_entry_card_offers_open_folder_and_missing_preview_keeps_export(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    window = MainWindow(settings=_settings(tmp_path), auto_scan=False)
    broken_dir = tmp_path / "100"
    broken_dir.mkdir()
    invalid = WallpaperEntry(
        "100",
        "Broken",
        broken_dir,
        error="project.json not found",
    )
    valid_without_preview = WallpaperEntry("200", "No preview", tmp_path / "200")
    opened: list[Path] = []
    monkeypatch.setattr(ui_module.os, "startfile", lambda path: opened.append(Path(path)), raising=False)

    window.entries = [invalid, valid_without_preview]
    window._apply_filter()

    assert window.cards[0].export_button.isEnabled()
    assert window.cards[0].export_button.text() == "打开目录"
    assert window.cards[0].preview_label.text() == "没有预览"
    assert window.cards[1].export_button.isEnabled()
    assert window.cards[1].export_button.text() == "导出"
    assert window.cards[1].preview_label.text() == "没有预览"

    window.cards[0].export_button.click()
    assert opened == [broken_dir]
    assert window.worker is None
    window.close()
    app.processEvents()


def test_card_context_menu_opens_folder_and_copies_workshop_id(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    window = MainWindow(settings=_settings(tmp_path), auto_scan=False)
    existing_dir = tmp_path / "100"
    existing_dir.mkdir()
    present = WallpaperEntry("100", "Present", existing_dir)
    missing = WallpaperEntry("200", "Missing", tmp_path / "missing")
    opened: list[Path] = []
    monkeypatch.setattr(ui_module.os, "startfile", lambda path: opened.append(Path(path)), raising=False)

    window.entries = [present, missing]
    window._apply_filter()

    menu = window.cards[0]._build_context_menu()
    actions = {action.text(): action for action in menu.actions()}
    assert {"打开所在文件夹", "复制 Workshop ID"} <= actions.keys()

    actions["打开所在文件夹"].trigger()
    assert opened == [existing_dir]

    QApplication.clipboard().clear()
    actions["复制 Workshop ID"].trigger()
    assert QApplication.clipboard().text() == "100"

    window.open_entry_folder(missing)
    assert opened == [existing_dir]
    assert "不存在" in window.statusBar().currentMessage()
    window.close()
    app.processEvents()


@pytest.mark.parametrize("action", ["approve", "cancel", "fail", "close"])
def test_waiting_for_capture_keeps_gallery_interactive(tmp_path, monkeypatch, action):
    app = QApplication.instance() or QApplication([])
    window = MainWindow(settings=_settings(tmp_path), auto_scan=False)
    entry = WallpaperEntry("100", "Dynamic", tmp_path / "100")

    def export(selected, settings, options):
        if not options.confirm_render("需要渲染文字层"):
            raise InterruptedError()
        if action == "fail":
            raise RuntimeError("引擎超时")
        return ExportResult(method="render", output_dir=settings.export_root)

    monkeypatch.setattr(ui_module, "export_wallpaper", export)
    window.entries = [entry]
    window._apply_filter()
    window.cards[0].export_button.click()
    wait_until(app, lambda: not window.capture_button.isHidden())
    window.search_edit.setText("other")
    assert not window.cards
    if action == "close":
        window.close()
    elif action == "cancel":
        window.cancel_button.click()
    else:
        window.capture_button.click()
    wait_until(app, lambda: window.worker is None)
    if action == "approve":
        assert window.last_output_dir == window.settings.export_root
    elif action == "fail":
        assert "引擎超时" in window.export_status.text()
    else:
        assert "取消" in window.export_status.text()
    window.close()


def test_status_for_video_entry_is_direct_video(tmp_path):
    entry = WallpaperEntry(
        workshop_id="3611760129",
        title="Silvervale Summer 2025 [4K-60FPS]",
        root=tmp_path,
        project_type="video",
        main_file=tmp_path / "[ 4K-60 ] SilverVale.mp4",
    )

    assert _status_for_entry(entry) == "直接视频"


def test_missing_workshop_explains_that_automatic_discovery_was_retried(tmp_path):
    app = QApplication.instance() or QApplication([])
    settings = AppSettings(
        workshop_dir=tmp_path / "missing-workshop",
        export_root=tmp_path / "exports",
        repkg_path=tmp_path / "RePKG.exe",
        wallpaper_exe=tmp_path / "wallpaper64.exe",
    )
    window = MainWindow(settings=settings, auto_scan=False)

    window.scan_now()

    message = window.statusBar().currentMessage()
    assert "Workshop" in message
    assert "自动" in message
    window.close()
    app.processEvents()


def test_rescan_rediscovers_the_workshop_directory(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    old_settings = AppSettings(
        workshop_dir=tmp_path / "old-workshop",
        export_root=tmp_path / "exports",
        repkg_path=tmp_path / "RePKG.exe",
        wallpaper_exe=tmp_path / "wallpaper64.exe",
    )
    fresh_workshop = tmp_path / "fresh-workshop"
    fresh_workshop.mkdir()
    fresh_settings = AppSettings(
        workshop_dir=fresh_workshop,
        export_root=tmp_path / "exports",
        repkg_path=tmp_path / "RePKG.exe",
        wallpaper_exe=tmp_path / "wallpaper64.exe",
    )
    discovered = iter([old_settings, fresh_settings])
    scanned_paths: list[Path] = []
    monkeypatch.setattr(ui_module, "load_settings", lambda: next(discovered))
    monkeypatch.setattr(
        ui_module,
        "scan_workshop",
        lambda path: scanned_paths.append(path) or [],
    )

    window = MainWindow(auto_scan=False)
    window.scan_now()
    window.scan_now()

    assert scanned_paths == [fresh_workshop]
    window.close()
    app.processEvents()


def test_video_page_is_created_lazily_and_synced_on_tab_switch(tmp_path):
    app = QApplication.instance() or QApplication([])
    settings = _settings(tmp_path)
    video_dir = tmp_path / "100"
    video_dir.mkdir()
    video_file = video_dir / "loop.mp4"
    video_file.write_bytes(b"")
    entry = WallpaperEntry(
        workshop_id="100",
        title="Lazy clip",
        root=video_dir,
        project_type="video",
        main_file=video_file,
    )

    window = MainWindow(settings=settings, auto_scan=False)
    assert window._video_page is None

    window.entries = [entry]
    window._sync_video_page()
    assert window._video_page is None

    window.tabs.setCurrentIndex(1)
    assert window._video_page is not None
    assert window.tabs.widget(1) is window.video_page
    assert window.video_page.settings is settings
    assert window.video_page.entries == [entry]
    window.close()
    app.processEvents()
