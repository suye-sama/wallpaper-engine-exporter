import re

import pytest
from PySide6.QtGui import QImage

from wallpaper_exporter.frame_extractor import (
    save_frame_image,
    scaled_size,
    timestamped_frame_stem,
)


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


def test_timestamped_frame_stem_appends_timestamp():
    stem = timestamped_frame_stem("Beach [100]")
    assert re.fullmatch(r"Beach \[100\] - \d{8}-\d{6}-\d{6}", stem)


def test_save_frame_image_rejects_null_image(tmp_path):
    target = tmp_path / "null.png"
    assert not save_frame_image(QImage(), target, None)
    assert not target.exists()


def test_save_frame_image_saves_original_and_scaled_png(tmp_path):
    image = QImage(64, 32, QImage.Format.Format_RGB32)
    image.fill(0xFF112233)

    original = tmp_path / "original.png"
    scaled = tmp_path / "scaled.png"
    assert save_frame_image(image, original, None)
    assert save_frame_image(image, scaled, 32)

    orig_img = QImage(str(original))
    scaled_img = QImage(str(scaled))
    assert (orig_img.width(), orig_img.height()) == (64, 32)
    assert (scaled_img.width(), scaled_img.height()) == (32, 16)
    assert orig_img.pixel(0, 0) == image.pixel(0, 0)
    assert scaled_img.pixel(0, 0) == image.pixel(0, 0)
