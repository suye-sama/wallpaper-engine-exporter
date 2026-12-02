import pytest

from wallpaper_exporter.frame_extractor import (
    clear_old_frames,
    compute_timestamps,
    frame_filename,
    scaled_size,
)
from wallpaper_exporter.paths import frames_folder_for


def test_compute_timestamps_spreads_frames_from_start():
    assert compute_timestamps(1000, 60000, 1.5, 4) == [1000, 2500, 4000, 5500]


def test_compute_timestamps_drops_frames_beyond_duration():
    assert compute_timestamps(59000, 60000, 1.0, 5) == [59000]


def test_compute_timestamps_returns_empty_when_start_is_at_the_end():
    assert compute_timestamps(60000, 60000, 1.0, 5) == []


def test_compute_timestamps_keeps_all_frames_without_duration():
    assert compute_timestamps(0, None, 2.0, 3) == [0, 2000, 4000]
    assert compute_timestamps(0, 0, 2.0, 3) == [0, 2000, 4000]


def test_compute_timestamps_rounds_interval_to_milliseconds():
    assert compute_timestamps(0, None, 0.333, 3) == [0, 333, 666]


@pytest.mark.parametrize(
    "start_ms, duration_ms, interval_s, count",
    [
        (0, None, 1.0, 0),
        (0, None, 1.0, -3),
        (0, None, 0.0, 5),
        (0, None, -1.0, 5),
        (-1, None, 1.0, 5),
    ],
)
def test_compute_timestamps_rejects_invalid_parameters(
    start_ms, duration_ms, interval_s, count
):
    with pytest.raises(ValueError):
        compute_timestamps(start_ms, duration_ms, interval_s, count)


def test_frame_filename_is_zero_padded():
    assert frame_filename(1) == "frame_001.png"
    assert frame_filename(12) == "frame_012.png"
    assert frame_filename(123) == "frame_123.png"
    assert frame_filename(1234) == "frame_1234.png"


def test_frame_filename_rejects_non_positive_index():
    with pytest.raises(ValueError):
        frame_filename(0)


def test_scaled_size_keeps_original_when_no_target_width():
    assert scaled_size((3840, 2160), None) == (3840, 2160)
    assert scaled_size((3840, 2160), 0) == (3840, 2160)


def test_scaled_size_scales_width_and_keeps_aspect_ratio():
    assert scaled_size((3840, 2160), 1920) == (1920, 1080)
    assert scaled_size((1920, 1080), 960) == (960, 540)
    assert scaled_size((1080, 1920), 540) == (540, 960)


def test_scaled_size_rejects_invalid_frame_size():
    with pytest.raises(ValueError):
        scaled_size((0, 100), 1920)
    with pytest.raises(ValueError):
        scaled_size((100, 0), 1920)


def test_frames_folder_for_sanitizes_title(tmp_path):
    folder = frames_folder_for(tmp_path, 'My/Video: "Cool"')

    assert folder == tmp_path / "视频帧" / "My_Video_ _Cool_"
    assert folder.name != "My/Video: \"Cool\""


def test_clear_old_frames_removes_only_frame_pngs(tmp_path):
    for name in ["frame_001.png", "frame_007.png"]:
        (tmp_path / name).write_bytes(b"png")
    (tmp_path / "notes.txt").write_text("keep")
    (tmp_path / "other.png").write_bytes(b"png")
    sub = tmp_path / "frame_sub"
    sub.mkdir()

    removed = clear_old_frames(tmp_path)

    assert removed == 2
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "frame_sub",
        "notes.txt",
        "other.png",
    ]


def test_clear_old_frames_handles_empty_or_missing_dir(tmp_path):
    assert clear_old_frames(tmp_path) == 0
    assert clear_old_frames(tmp_path / "missing") == 0


def test_cancel_and_timeout_keep_previous_batch_and_manual_files(tmp_path):
    from wallpaper_exporter.frame_extractor import VideoFrameExtractor
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QUrl

    app = QApplication.instance() or QApplication([])
    extractor = VideoFrameExtractor()
    existing = tmp_path / "frame_001.png"
    existing.write_bytes(b"previous")
    favorite = tmp_path / "frame_favorite.png"
    favorite.write_bytes(b"favorite")
    errors = []
    extractor.failed.connect(errors.append)
    for cancel in (True, False):
        assert extractor.start(tmp_path / "clip.mp4", [1000], tmp_path)
        if cancel:
            extractor.cancel()
        else:
            extractor._on_frame_timeout()
        assert sorted(tmp_path.iterdir()) == sorted([existing, favorite])
        assert existing.read_bytes() == b"previous"
    assert len(errors) == 2
    assert extractor._player.source() == QUrl()


def test_accept_only_decoded_frame_covering_requested_time(tmp_path):
    from unittest.mock import Mock
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QApplication
    from wallpaper_exporter.frame_extractor import VideoFrameExtractor

    app = QApplication.instance() or QApplication([])
    extractor = VideoFrameExtractor()
    extractor._active = extractor._accept_frame = True
    extractor._target_ms = 1000
    extractor._save_image = Mock()
    frame = Mock()
    frame.startTime.return_value = 500_000
    frame.endTime.return_value = 530_000
    extractor._on_frame_changed(frame)
    frame.toImage.assert_not_called()
    frame.startTime.return_value = 990_000
    frame.endTime.return_value = 1_020_000
    frame.toImage.return_value = QImage(2, 2, QImage.Format.Format_RGB32)
    extractor._on_frame_changed(frame)
    extractor._save_image.assert_called_once()
