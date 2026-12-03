from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QIODevice, QSaveFile, Qt
from PySide6.QtGui import QImage


def scaled_size(
    frame_size: tuple[int, int], target_width: int | None
) -> tuple[int, int]:
    """Scale ``frame_size`` to ``target_width`` keeping the aspect ratio."""

    width, height = frame_size
    if width <= 0 or height <= 0:
        raise ValueError("frame size must be positive")
    if not target_width or target_width <= 0:
        return width, height
    scaled_height = max(1, round(height * target_width / width))
    return target_width, scaled_height


def timestamped_frame_stem(file_stem: str) -> str:
    """Return ``file_stem`` suffixed with the current timestamp."""

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    return f"{file_stem} - {stamp}"


def save_frame_image(image: QImage, path: Path, target_width: int | None) -> bool:
    """Save ``image`` as PNG, optionally scaling proportionally to ``target_width``."""

    if image.isNull():
        return False
    if target_width and target_width > 0:
        image = image.scaledToWidth(target_width, Qt.TransformationMode.SmoothTransformation)
    output = QSaveFile(str(path))
    return output.open(QIODevice.OpenModeFlag.WriteOnly) and image.save(output, "PNG") and output.commit()
