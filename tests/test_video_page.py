import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QImage
from PySide6.QtMultimedia import QMediaPlayer, QVideoFrame, QVideoFrameFormat
from PySide6.QtWidgets import QApplication, QSizePolicy

from wallpaper_exporter import video_page as video_page_module
from wallpaper_exporter.indexer import WallpaperEntry
from wallpaper_exporter.settings import AppSettings
from wallpaper_exporter.video_page import VideoFramePage, format_time, video_entries


def _settings(tmp_path) -> AppSettings:
    return AppSettings(
        workshop_dir=tmp_path / "workshop",
        export_root=tmp_path / "exports",
        repkg_path=tmp_path / "RePKG.exe",
        wallpaper_exe=tmp_path / "wallpaper64.exe",
    )


def _video_entry(tmp_path, workshop_id="100", title="Beach loop") -> WallpaperEntry:
    video = tmp_path / workshop_id / "video.mp4"
    video.parent.mkdir(parents=True, exist_ok=True)
    video.write_bytes(b"")
    return WallpaperEntry(
        workshop_id=workshop_id,
        title=title,
        root=video.parent,
        project_type="video",
        main_file=video,
    )


def _page() -> VideoFramePage:
    return VideoFramePage()


def test_format_time_renders_minutes_and_hours():
    assert format_time(0) == "0:00"
    assert format_time(65_000) == "1:05"
    assert format_time(3_600_000) == "1:00:00"
    assert format_time(3_661_000) == "1:01:01"


def test_video_entries_keeps_only_playable_videos(tmp_path):
    video_entry = _video_entry(tmp_path)
    image = tmp_path / "200" / "image.jpg"
    image.parent.mkdir(parents=True, exist_ok=True)
    image.write_bytes(b"")
    image_entry = WallpaperEntry(
        workshop_id="200",
        title="Image",
        root=image.parent,
        main_file=image,
    )
    scene_entry = WallpaperEntry(
        workshop_id="300",
        title="Scene",
        root=tmp_path / "300",
        project_type="scene",
    )
    broken_entry = WallpaperEntry(
        workshop_id="400",
        title="Broken",
        root=tmp_path / "400",
        error="project.json not found",
    )
    missing_video_entry = WallpaperEntry(
        workshop_id="500",
        title="Missing",
        root=tmp_path / "500",
        main_file=tmp_path / "500" / "gone.mp4",
    )

    result = video_entries(
        [video_entry, image_entry, scene_entry, broken_entry, missing_video_entry]
    )

    assert result == [video_entry]


def test_set_entries_lists_videos_and_selects_first(tmp_path):
    page = _page()
    video_entry = _video_entry(tmp_path)

    page.set_entries([video_entry])

    assert page.count_label.text() == "1 个视频"
    assert page.video_list.count() == 1
    assert page.current_entry is video_entry
    assert Path(page.player.source().toLocalFile()) == video_entry.main_file
    assert page.play_button.isEnabled()


def test_set_entries_without_videos_clears_selection(tmp_path):
    page = _page()
    video_entry = _video_entry(tmp_path)
    page.set_entries([video_entry])

    page.set_entries([])

    assert page.count_label.text() == "0 个视频"
    assert page.current_entry is None
    assert not page.play_button.isEnabled()
    assert page.player.source().isEmpty()


def test_search_filters_video_list(tmp_path):
    page = _page()
    first = _video_entry(tmp_path, "100", "First beach")
    second = _video_entry(tmp_path, "200", "Mountain")

    page.set_entries([first, second])
    page.search_edit.setText("beach")

    assert page.filtered_entries == [first]
    assert page.video_list.count() == 1
    assert page.count_label.text() == "1 个视频"


def test_save_current_frame_is_primary_and_saves_original_and_scaled(tmp_path, monkeypatch):
    page = _page()
    assert page.save_frame_button.objectName() == "primaryAction"
    assert not hasattr(page, "extract_button")
    assert not hasattr(page, "interval_spin")
    assert not hasattr(page, "count_spin")

    settings = _settings(tmp_path)
    page.set_settings(settings)
    page.set_entries([_video_entry(tmp_path), _video_entry(tmp_path, "200")])
    page.player_stack.setCurrentWidget(page.video_widget)
    monkeypatch.setattr(page.player, "playbackState", lambda: QMediaPlayer.PlaybackState.PausedState)
    assert not page.save_frame_button.isEnabled()

    image = QImage(64, 32, QImage.Format.Format_RGB32)
    image.fill(0xFFFF0000)
    pixel_format = QVideoFrameFormat.pixelFormatFromImageFormat(image.format())
    frame = QVideoFrame(QVideoFrameFormat(image.size(), pixel_format))
    assert frame.map(QVideoFrame.MapMode.WriteOnly)
    frame.bits(0)[:] = image.bits()
    frame.unmap()
    page.preview_sink.setVideoFrame(frame)
    assert page.save_frame_button.isEnabled()

    page.size_combo.setCurrentIndex(0)
    page.save_frame_button.click()
    page.size_combo.setCurrentIndex(1)
    page.width_spin.setValue(16)
    page.save_frame_button.click()

    output_dir = settings.export_root / "导出原图"
    files = sorted(output_dir.iterdir())
    assert len(files) == 2
    sizes = set()
    for path in files:
        assert path.name.startswith("Beach loop [100] - ")
        assert path.name.endswith(" - 当前帧.png")
        saved = QImage(str(path))
        sizes.add((saved.width(), saved.height()))
        assert saved.pixel(0, 0) == image.pixel(0, 0)
    assert sizes == {(64, 32), (16, 8)}
    assert page._last_output_dir == output_dir
    assert page.open_button.isEnabled()

    page.video_list.setCurrentRow(1)
    assert not page.preview_sink.videoFrame().isValid()
    assert not page.save_frame_button.isEnabled()


def test_slider_enabled_only_when_duration_known(tmp_path):
    page = _page()
    video_entry = _video_entry(tmp_path)

    assert not page.position_slider.isEnabled()

    page.set_entries([video_entry])
    assert not page.position_slider.isEnabled()

    page.player.durationChanged.emit(30_000)
    assert page.position_slider.isEnabled()

    page.set_entries([])
    assert not page.position_slider.isEnabled()


def test_width_spin_only_visible_in_custom_size_mode(tmp_path):
    page = _page()

    assert page.width_spin.isHidden()

    page.size_combo.setCurrentIndex(1)
    assert not page.width_spin.isHidden()
    assert page.width_spin.isEnabled()

    page.size_combo.setCurrentIndex(0)
    assert page.width_spin.isHidden()


def test_output_hint_shows_original_and_scaled_sizes(tmp_path):
    page = _page()
    assert page.output_size_label.text() == ""

    page._video_resolution = (2560, 1440)
    page._update_output_hint()
    assert "2560×1440（原始）" in page.output_size_label.text()

    page.size_combo.setCurrentIndex(1)
    page.width_spin.setValue(1280)
    assert "2560×1440 → 1280×720" in page.output_size_label.text()


def test_loaded_media_reads_resolution_and_updates_hint(monkeypatch, tmp_path):
    page = _page()
    video_entry = _video_entry(tmp_path)
    page.set_entries([video_entry])

    def fake_read_resolution() -> None:
        page._video_resolution = (2560, 1440)
        page._update_output_hint()

    monkeypatch.setattr(page, "_read_video_resolution", fake_read_resolution)

    page.player.mediaStatusChanged.emit(QMediaPlayer.MediaStatus.LoadedMedia)

    assert "2560×1440（原始）" in page.output_size_label.text()


def test_selecting_video_shows_poster_page_with_preview_image(tmp_path):
    page = _page()
    video_entry = _video_entry(tmp_path)
    preview = video_entry.root / "preview.png"
    image = QImage(8, 8, QImage.Format.Format_RGB32)
    image.fill(0xFF0000)
    image.save(str(preview))
    video_entry.preview_path = preview

    page.set_entries([video_entry])

    assert page.player_stack.currentWidget() is page.poster_label
    assert page.poster_label._poster is not None
    assert not page.poster_label.pixmap().isNull()


def test_poster_without_preview_shows_placeholder_text(tmp_path):
    page = _page()
    video_entry = _video_entry(tmp_path)

    page.set_entries([video_entry])

    assert page.player_stack.currentWidget() is page.poster_label
    assert page.poster_label.text() == "没有预览"


def test_playing_switches_from_poster_to_video_widget(tmp_path):
    page = _page()
    video_entry = _video_entry(tmp_path)
    page.set_entries([video_entry])

    page.player.playbackStateChanged.emit(QMediaPlayer.PlaybackState.PlayingState)
    assert page.player_stack.currentWidget() is page.video_widget

    page.player.playbackStateChanged.emit(QMediaPlayer.PlaybackState.PausedState)
    assert page.player_stack.currentWidget() is page.video_widget


def test_slider_release_shows_video_and_prerolls_frame(monkeypatch, tmp_path):
    page = _page()
    video_entry = _video_entry(tmp_path)
    page.set_entries([video_entry])
    page.player.durationChanged.emit(30_000)

    played: list[bool] = []
    paused: list[bool] = []
    monkeypatch.setattr(page.player, "play", lambda: played.append(True))
    monkeypatch.setattr(page.player, "pause", lambda: paused.append(True))

    page.position_slider.setValue(5_000)
    page._on_slider_released()

    assert page.player_stack.currentWidget() is page.video_widget
    assert played == [True]
    assert page.audio_output.isMuted()

    monkeypatch.setattr(
        page.player,
        "playbackState",
        lambda: QMediaPlayer.PlaybackState.PlayingState,
    )
    page._finish_preroll(page._preroll_token)

    assert paused == [True]
    assert not page.audio_output.isMuted()


def test_user_play_cancels_preroll(monkeypatch, tmp_path):
    page = _page()
    video_entry = _video_entry(tmp_path)
    page.set_entries([video_entry])
    page.player.durationChanged.emit(30_000)

    monkeypatch.setattr(page.player, "play", lambda: None)
    paused: list[bool] = []
    monkeypatch.setattr(page.player, "pause", lambda: paused.append(True))

    page.position_slider.setValue(5_000)
    page._on_slider_released()
    stale_token = page._preroll_token

    page._toggle_playback()
    page._finish_preroll(stale_token)

    assert page._preroll_token > stale_token
    assert paused == []
    assert not page.audio_output.isMuted()


def test_mute_button_toggles_audio_output(tmp_path):
    page = _page()

    assert page.mute_button.objectName() == "muteButton"
    assert not page.audio_output.isMuted()
    assert not page.mute_button.isChecked()
    assert page.mute_button.text() == "声音开"
    assert page.mute_button.toolTip() == "点击静音"

    page.mute_button.click()
    assert page.audio_output.isMuted()
    assert page.mute_button.isChecked()
    assert page.mute_button.text() == "已静音"
    assert page.mute_button.toolTip() == "点击恢复声音"

    page.mute_button.click()
    assert not page.audio_output.isMuted()
    assert not page.mute_button.isChecked()
    assert page.mute_button.text() == "声音开"
    assert page.mute_button.toolTip() == "点击静音"


def test_mute_during_preroll_applies_after_preroll_finishes(monkeypatch, tmp_path):
    page = _page()
    video_entry = _video_entry(tmp_path)
    page.set_entries([video_entry])
    page.player.durationChanged.emit(30_000)
    monkeypatch.setattr(page.player, "play", lambda: None)

    page.position_slider.setValue(5_000)
    page._on_slider_released()
    assert page.audio_output.isMuted()

    page.mute_button.click()
    assert page._user_muted
    assert page.audio_output.isMuted()

    page._finish_preroll(page._preroll_token)
    assert page.audio_output.isMuted()


def test_preview_area_size_policy_allows_shrinking(tmp_path):
    page = _page()

    assert (
        page.video_widget.sizePolicy().horizontalPolicy()
        == QSizePolicy.Policy.Ignored
    )
    assert (
        page.video_widget.sizePolicy().verticalPolicy()
        == QSizePolicy.Policy.Ignored
    )
    assert (
        page.poster_label.sizePolicy().horizontalPolicy()
        == QSizePolicy.Policy.Ignored
    )
    assert (
        page.poster_label.sizePolicy().verticalPolicy()
        == QSizePolicy.Policy.Ignored
    )


def test_video_list_context_menu_opens_folder_and_copies_workshop_id(tmp_path, monkeypatch):
    page = _page()
    entry = _video_entry(tmp_path, "100", "Beach loop")
    missing = WallpaperEntry("200", "Missing", tmp_path / "missing")
    opened: list[Path] = []
    monkeypatch.setattr(video_page_module.os, "startfile", lambda path: opened.append(Path(path)), raising=False)

    menu = page._build_list_context_menu(entry)
    actions = {action.text(): action for action in menu.actions()}
    assert {"打开所在文件夹", "复制 Workshop ID"} <= actions.keys()

    actions["打开所在文件夹"].trigger()
    assert opened == [entry.root]

    QApplication.clipboard().clear()
    actions["复制 Workshop ID"].trigger()
    assert QApplication.clipboard().text() == "100"

    page.open_entry_folder(missing)
    assert opened == [entry.root]
    assert "不存在" in page.result_label.text()
