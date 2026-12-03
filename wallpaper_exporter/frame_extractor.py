from __future__ import annotations

from datetime import datetime
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from PySide6.QtCore import QIODevice, QObject, QSaveFile, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QImage
from PySide6.QtMultimedia import QMediaPlayer, QVideoSink

from .paths import sanitize_windows_name

FRAME_TIMEOUT_MS = 4000
MEDIA_LOAD_TIMEOUT_MS = 15_000


def compute_timestamps(
    start_ms: int,
    duration_ms: int | None,
    interval_s: float,
    count: int,
) -> list[int]:
    """Compute millisecond timestamps for frame extraction.

    Starts at ``start_ms`` and takes ``count`` frames spaced by
    ``interval_s`` seconds. Timestamps at or beyond ``duration_ms`` are
    dropped; a missing (``None``/non-positive) duration disables the check.
    """

    if count < 1:
        raise ValueError("frame count must be at least 1")
    if interval_s <= 0:
        raise ValueError("sampling interval must be positive")
    if start_ms < 0:
        raise ValueError("start position must not be negative")

    step_ms = max(1, round(interval_s * 1000))
    timestamps = [start_ms + index * step_ms for index in range(count)]
    if duration_ms is not None and duration_ms > 0:
        timestamps = [ts for ts in timestamps if ts < duration_ms]
    return timestamps


def frame_filename(index: int) -> str:
    if index < 1:
        raise ValueError("frame index starts at 1")
    return f"frame_{index:03d}.png"


def clear_old_frames(output_dir: Path) -> int:
    """Remove previously extracted ``frame_*.png`` files from ``output_dir``.

    Extraction reuses fixed filenames (frame_001.png ...), so stale frames
    from an earlier run would otherwise mix into the new results. Only
    files matching the extraction naming pattern are removed.
    """

    removed = 0
    for path in Path(output_dir).glob("frame_*.png"):
        if re.fullmatch(r"frame_[0-9]{3,}\.png", path.name) and path.is_file():
            path.unlink()
            removed += 1
    return removed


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
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    return f"{file_stem} - {stamp}"


def save_frame_image(image: QImage, path: Path, target_width: int | None) -> bool:
    if image.isNull():
        return False
    if target_width and target_width > 0:
        image = image.scaledToWidth(target_width, Qt.TransformationMode.SmoothTransformation)
    output = QSaveFile(str(path))
    return output.open(QIODevice.OpenModeFlag.WriteOnly) and image.save(output, "PNG") and output.commit()


class VideoFrameExtractor(QObject):
    """Extract still frames from a video by seeking with QMediaPlayer.

    Signal-driven and non-blocking: run inside the Qt event loop, listen to
    ``progress``/``finished``/``failed``.
    """

    progress = Signal(int, int)  # completed frames, total frames
    finished = Signal(list)  # saved file paths
    failed = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._player = QMediaPlayer(self)
        self._sink = QVideoSink(self)
        self._player.setVideoSink(self._sink)
        self._player.mediaStatusChanged.connect(self._on_media_status)
        self._player.errorOccurred.connect(self._on_player_error)
        self._sink.videoFrameChanged.connect(self._on_frame_changed)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._on_frame_timeout)

        self._active = False
        self._accept_frame = False
        self._waiting_for_load = False
        self._timestamps: list[int] = []
        self._target_ms = 0
        self._index = 0
        self._target_width: int | None = None
        self._output_dir = Path()
        self._saved: list[Path] = []
        self._staging: TemporaryDirectory | None = None

    # -- public API ---------------------------------------------------------

    def start(
        self,
        video_path: Path,
        timestamps: list[int],
        output_dir: Path,
        target_width: int | None = None,
        *,
        file_stem: str | None = None,
    ) -> bool:
        """Begin extraction; returns False if already running."""

        if self._active:
            return False
        if not timestamps:
            self.failed.emit("没有可提取的帧")
            return False

        self._active = True
        self._timestamps = list(timestamps)
        self._index = 0
        self._saved = []
        self._target_width = target_width
        self._output_dir = Path(output_dir)
        self._batch_stem = timestamped_frame_stem(file_stem or sanitize_windows_name(Path(video_path).stem)[:100])
        try:
            self._output_dir.mkdir(parents=True, exist_ok=True)
            self._staging = TemporaryDirectory(prefix=".extract-", dir=self._output_dir)
        except OSError as exc:
            self._fail(f"无法创建截图目录：{exc}")
            return False

        self._waiting_for_load = True
        self._timer.start(MEDIA_LOAD_TIMEOUT_MS)
        self._player.setSource(QUrl.fromLocalFile(str(video_path)))
        return True

    def cancel(self) -> None:
        if not self._active:
            return
        self._fail("已取消提取")

    # -- internals ----------------------------------------------------------

    def _stop(self) -> None:
        self._timer.stop()
        self._active = False
        self._waiting_for_load = False
        self._player.pause()
        self._player.setSource(QUrl())
        if self._staging is not None:
            self._staging.cleanup()
            self._staging = None

    def _fail(self, message: str) -> None:
        self._stop()
        self.failed.emit(message)

    def _on_media_status(self, status) -> None:
        if not self._active or not self._waiting_for_load:
            return
        if status == QMediaPlayer.MediaStatus.LoadedMedia:
            self._waiting_for_load = False
            self._begin_frame()
        elif status == QMediaPlayer.MediaStatus.InvalidMedia:
            self._fail("无法加载视频（可能是缺少对应的解码器）")

    def _on_player_error(self, error, message: str) -> None:
        if not self._active:
            return
        self._fail(f"视频播放出错：{message or error}")

    def _begin_frame(self) -> None:
        if not self._active:
            return
        self._target_ms = self._timestamps[self._index]
        self._accept_frame = True
        self._timer.start(FRAME_TIMEOUT_MS)
        self._player.setPosition(self._target_ms)
        self._player.play()

    def _on_frame_changed(self, frame) -> None:
        if not self._active or not self._accept_frame:
            return
        start = frame.startTime()  # QVideoFrame timestamps are microseconds.
        end = frame.endTime()
        target = self._target_ms * 1000
        if start < 0 or start > target:
            return
        if end <= start:
            fps = frame.surfaceFormat().frameRate()
            end = start + (round(1_000_000 / fps) if fps > 0 else 1)
        if target >= end:
            return
        image = frame.toImage()
        if image.isNull():
            return
        self._save_image(image)

    def _on_frame_timeout(self) -> None:
        if not self._active:
            return
        if self._waiting_for_load:
            self._fail("视频加载超时")
            return
        self._advance()

    def _save_image(self, image: QImage) -> None:
        filename = f"{self._batch_stem} - {frame_filename(self._index + 1)}"
        output_path = Path(self._staging.name) / filename
        if not save_frame_image(image, output_path, self._target_width):
            self._fail(f"保存截图失败：{output_path.name}")
            return
        self._saved.append(output_path)
        self._advance()

    def _advance(self) -> None:
        self._accept_frame = False
        self._timer.stop()
        self._player.pause()
        self._index += 1
        self.progress.emit(self._index, len(self._timestamps))
        if self._index < len(self._timestamps):
            QTimer.singleShot(0, self, self._begin_frame)
            return
        if not self._saved:
            self._fail("没有解码到对应时间的画面")
            return

        saved = []
        try:
            for path in self._saved:
                destination = self._output_dir / path.name
                if destination.exists():
                    raise FileExistsError(destination.name)
                path.rename(destination)
                saved.append(destination)
        except OSError as exc:
            for path in saved:
                path.unlink(missing_ok=True)
            self._fail(f"保存截图批次失败：{exc}")
            return
        self._stop()
        self.finished.emit(saved)
