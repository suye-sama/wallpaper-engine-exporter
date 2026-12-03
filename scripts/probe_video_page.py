"""Probe: first-frame rendering on video widget."""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from wallpaper_exporter.indexer import WallpaperEntry
from wallpaper_exporter.video_page import VideoFramePage

VIDEO = Path(
    r"D:\GAME\steam\steamapps\workshop\content\431960\2680392402\HuTao-Genshin Impact.mp4"
)


def probe_first_frame() -> None:
    app = QApplication.instance() or QApplication([])
    page = VideoFramePage()
    entry = WallpaperEntry(
        workshop_id="2680392402",
        title="probe",
        root=VIDEO.parent,
        project_type="video",
        main_file=VIDEO,
    )
    page.set_entries([entry])

    frames: list[int] = []
    sink = page.video_widget.videoSink()
    sink.videoFrameChanged.connect(lambda frame: frames.append(1))

    state = {"done": False}

    def kick() -> None:
        page.player.play()
        QTimer.singleShot(400, page.player.pause)
        QTimer.singleShot(2_000, lambda: state.update(done=True))

    QTimer.singleShot(500, kick)

    while not state["done"]:
        app.processEvents()

    print(
        "| poster shown first:", page.poster_label.text() or "pixmap",
        "| frames delivered while playing:", len(frames),
        "| stack on video:", page.player_stack.currentWidget() is page.video_widget,
        "| resolution:", page._video_resolution,
        "| final state:", page.player.playbackState(),
    )


if __name__ == "__main__":
    probe_first_frame()
    sys.exit(0)
