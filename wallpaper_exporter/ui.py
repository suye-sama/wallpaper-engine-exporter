from __future__ import annotations

import os
import subprocess
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from threading import Event
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, QTimer, Signal, QThread
from PySide6.QtGui import QColor, QImageReader, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QStatusBar,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .indexer import (
    DIRECT_IMAGE_SUFFIXES,
    DIRECT_VIDEO_SUFFIXES,
    WallpaperEntry,
    scan_workshop,
)
from .settings import AppSettings, load_settings
from .theme import STYLESHEET, configure_search, entry_context_menu, ui_icon

if TYPE_CHECKING:
    from .exporter import ExportOptions, ExportResult
    from .video_page import VideoFramePage


def export_wallpaper(
    entry: WallpaperEntry, settings: AppSettings, options: ExportOptions
) -> ExportResult:
    from .exporter import export_wallpaper as _export_wallpaper

    return _export_wallpaper(entry, settings, options)


GRID_CARD_WIDTH = 236
GRID_GAP = 16
MAX_GRID_COLUMNS = 6
PREVIEW_SIZE = QSize(480, 270)


def grid_column_count(available_width: int) -> int:
    slots = max(
        1,
        (max(0, available_width) + GRID_GAP)
        // (GRID_CARD_WIDTH + GRID_GAP),
    )
    return min(MAX_GRID_COLUMNS, slots)


class CoverLabel(QLabel):
    """Paint the cropped preview with rounded corners, including at fractional screen scales."""

    def __init__(self, path: Path | None, load_cover: Callable[[Path], QPixmap | None]):
        super().__init__("没有预览" if path is None else "")
        self.path = path
        self.load_cover = load_cover
        self.setAccessibleName(self.text() or "壁纸预览")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        bounds = QRectF(self.rect())
        clip = QPainterPath()
        clip.addRoundedRect(bounds, 11, 11)
        painter.setClipPath(clip)
        preview = self.load_cover(self.path) if self.path is not None else None
        if preview is not None:
            painter.drawPixmap(bounds, preview, QRectF(preview.rect()))
            return
        painter.fillRect(bounds, QColor("#e6edf7"))
        painter.setPen(QColor("#556c88"))
        icon_rect = self.rect()
        icon_rect.setSize(QSize(28, 28))
        icon_rect.moveCenter(self.rect().center())
        icon_rect.translate(0, -10)
        ui_icon("image", "#617c9f").paint(painter, icon_rect)
        painter.drawText(self.rect().translated(0, 17), Qt.AlignmentFlag.AlignCenter, self.text() or "预览不可读")


def load_cover(path: Path) -> QPixmap | None:
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    # Decode a bounded image even for unusually wide or tall Workshop previews.
    if reader.size().isValid():
        reader.setScaledSize(reader.size().scaled(720, 720, Qt.AspectRatioMode.KeepAspectRatio))
    image = reader.read()
    if image.isNull():
        return None
    crop = PREVIEW_SIZE.scaled(image.size(), Qt.AspectRatioMode.KeepAspectRatio)
    x = (image.width() - crop.width()) // 2
    y = (image.height() - crop.height()) // 2
    cover = image.copy(x, y, max(1, crop.width()), max(1, crop.height()))
    return QPixmap.fromImage(cover.scaled(
        PREVIEW_SIZE, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation
    ))


class WallpaperCard(QFrame):
    export_requested = Signal(object)
    open_folder_requested = Signal(object)

    def __init__(
        self,
        entry: WallpaperEntry,
        status: str,
        load_preview: Callable[[Path], QPixmap | None],
    ) -> None:
        super().__init__()
        self.entry = entry
        self.setObjectName("wallpaperCard")
        self.setToolTip(f"{entry.title}\nID: {entry.workshop_id}\n{entry.root}")
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(7, 7, 7, 10)
        layout.setSpacing(0)

        self.preview_label = CoverLabel(entry.preview_path, load_preview)
        layout.addWidget(self.preview_label)

        details = QHBoxLayout()
        details.setContentsMargins(6, 9, 4, 0)
        details.setSpacing(8)
        labels = QVBoxLayout()
        labels.setSpacing(2)
        self.title_label = QLabel(entry.title)
        self.title_label.setTextFormat(Qt.TextFormat.PlainText)
        self.title_label.setObjectName("cardTitle")
        self.title_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.title_label.setToolTip(entry.title)
        self.title_label.installEventFilter(self)
        labels.addWidget(self.title_label)

        self.status_label = QLabel(status)
        self.status_label.setObjectName("cardStatus")
        self.status_label.setProperty("invalid", bool(entry.error))
        labels.addWidget(self.status_label)
        details.addLayout(labels, 1)

        if entry.error:
            self.export_button = QPushButton("打开目录")
            self.export_button.setObjectName("cardExport")
            self.export_button.setAccessibleName(f"打开目录 {entry.title}")
            self.export_button.setToolTip("打开所在文件夹以检查或手动删除")
            self.export_button.setIcon(ui_icon("folder", "#154c96"))
            self.export_button.setIconSize(QSize(15, 15))
            self.export_button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.export_button.clicked.connect(
                lambda: self.open_folder_requested.emit(self.entry)
            )
        else:
            self.export_button = QPushButton("导出")
            self.export_button.setObjectName("cardExport")
            self.export_button.setAccessibleName(f"导出 {entry.title}")
            self.export_button.setIcon(ui_icon("export", "#154c96"))
            self.export_button.setIconSize(QSize(15, 15))
            self.export_button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.export_button.clicked.connect(
                lambda: self.export_requested.emit(self.entry)
            )
        details.addWidget(self.export_button)
        layout.addLayout(details)

    def _build_context_menu(self) -> QMenu:
        return entry_context_menu(
            self,
            self.entry.workshop_id,
            lambda: self.open_folder_requested.emit(self.entry),
        )

    def _show_context_menu(self, pos) -> None:
        self._build_context_menu().exec(self.mapToGlobal(pos))

    def set_card_width(self, width: int) -> None:
        self.setFixedWidth(width)
        self.preview_label.setFixedHeight(round((width - 16) * 9 / 16))
        self.setFixedHeight(self.sizeHint().height())

    def eventFilter(self, watched, event) -> bool:
        if watched is self.title_label and event.type() == QEvent.Type.Resize:
            self.title_label.setText(self.title_label.fontMetrics().elidedText(
                self.entry.title, Qt.TextElideMode.ElideRight, event.size().width()
            ))
        return super().eventFilter(watched, event)


class ExportWorker(QThread):
    confirmation_needed = Signal(str)

    def __init__(self, entry: WallpaperEntry, settings: AppSettings, parent: QWidget):
        super().__init__(parent)
        self.entry = entry
        self.settings = settings
        self.cancel_event = Event()
        self.decision = Event()
        self.result: ExportResult | None = None
        self.error = ""

    def confirm_render(self, reason: str) -> bool:
        self.confirmation_needed.emit(reason)
        self.decision.wait()
        return not self.cancel_event.is_set()

    def cancel(self) -> None:
        self.cancel_event.set()
        self.decision.set()

    def run(self) -> None:
        from .exporter import ExportOptions

        try:
            self.result = export_wallpaper(
                self.entry, self.settings,
                ExportOptions(confirm_render=self.confirm_render, cancel_event=self.cancel_event),
            )
        except InterruptedError:
            self.error = "已取消抓图"
        except Exception as exc:
            self.error = f"导出失败：{exc}"


class MainWindow(QMainWindow):
    def __init__(
        self,
        *,
        settings: AppSettings | None = None,
        auto_scan: bool = True,
    ) -> None:
        super().__init__()
        self.settings = settings
        self._auto_discover_paths = settings is None
        self.entries: list[WallpaperEntry] = []
        self.filtered_entries: list[WallpaperEntry] = []
        self.last_output_dir: Path | None = None
        self.worker: ExportWorker | None = None
        self._close_after_export = False
        self.cards: list[WallpaperCard] = []
        self._grid_columns = 0
        self._card_width = 0
        self._load_cover = lru_cache(maxsize=96)(load_cover)
        self._video_page: VideoFramePage | None = None
        self._video_tab_placeholder: QWidget | None = None

        self.setWindowTitle("Wallpaper 原图导出")
        self.resize(1180, 760)
        self._build_ui()
        self._apply_style()

        if auto_scan:
            self.scan_now()
        else:
            self._apply_filter()

    def _build_ui(self) -> None:
        self.tabs = QTabWidget()
        self.tabs.setObjectName("workspace")
        self.tabs.setIconSize(QSize(18, 18))
        self.tabs.tabBar().setDrawBase(False)

        brand = QWidget()
        brand_row = QHBoxLayout(brand)
        brand_row.setContentsMargins(26, 10, 29, 10)
        brand_row.setSpacing(10)
        mark = QLabel()
        mark.setObjectName("brandMark")
        mark.setFixedSize(36, 36)
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setPixmap(ui_icon("gallery", "#0b57d0").pixmap(QSize(23, 23), self.devicePixelRatioF()))
        brand_row.addWidget(mark)
        name = QLabel("Wallpaper")
        name.setObjectName("appName")
        brand_row.addWidget(name)
        self.tabs.setCornerWidget(brand, Qt.Corner.TopLeftCorner)
        self.setWindowIcon(ui_icon("gallery", "#0b57d0"))

        self.tabs.addTab(self._build_gallery_page(), ui_icon("gallery"), "壁纸导出")
        self._video_tab_placeholder = QWidget()
        self.tabs.addTab(self._video_tab_placeholder, ui_icon("video"), "视频帧截图")
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self.setCentralWidget(self.tabs)

        self.setStatusBar(QStatusBar())

    def _build_gallery_page(self) -> QWidget:
        root = QWidget()
        root.setObjectName("galleryPage")
        outer = QVBoxLayout(root)
        outer.setContentsMargins(26, 22, 26, 0)
        outer.setSpacing(14)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(10)
        heading = QLabel("壁纸库")
        heading.setObjectName("pageTitle")
        toolbar.addWidget(heading)
        self.count_label = QLabel("0 项")
        self.count_label.setObjectName("itemCount")
        toolbar.addWidget(self.count_label)
        toolbar.addStretch(1)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("搜索标题或 ID")
        configure_search(self.search_edit)
        self.search_edit.setMaximumWidth(360)
        self.search_edit.setMinimumWidth(130)
        self.search_edit.textChanged.connect(self._apply_filter)
        toolbar.addWidget(self.search_edit, 3)

        rescan_button = QPushButton("重新扫描")
        rescan_button.setIcon(ui_icon("refresh"))
        rescan_button.clicked.connect(self.scan_now)
        toolbar.addWidget(rescan_button)

        self.open_button = QPushButton("打开输出")
        self.open_button.setIcon(ui_icon("folder"))
        self.open_button.clicked.connect(self.open_last_output)
        self.open_button.setEnabled(False)
        toolbar.addWidget(self.open_button)
        outer.addLayout(toolbar)

        self.feedback = QFrame()
        self.feedback.setObjectName("exportFeedback")
        self.feedback.hide()
        actions = QHBoxLayout(self.feedback)
        actions.setContentsMargins(14, 7, 10, 7)
        self.export_status = QLabel()
        self.export_status.setTextFormat(Qt.TextFormat.PlainText)
        self.export_status.setWordWrap(True)
        self.export_status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.export_status.hide()
        actions.addWidget(self.export_status, 1)
        self.capture_button = QPushButton("后台抓图")
        self.capture_button.setObjectName("primaryAction")
        self.capture_button.clicked.connect(self._approve_capture)
        self.cancel_button = QPushButton("取消抓图")
        self.cancel_button.clicked.connect(self._cancel_capture)
        for button in (self.capture_button, self.cancel_button):
            button.hide()
            actions.addWidget(button)
        outer.addWidget(self.feedback)

        self.gallery_stack = QStackedWidget()
        self.gallery_stack.setObjectName("galleryStack")
        self.gallery_scroll = QScrollArea()
        self.gallery_scroll.setObjectName("galleryScroll")
        self.gallery_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.gallery_scroll.setWidgetResizable(True)
        self.gallery_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.gallery = QWidget()
        self.gallery.setObjectName("gallery")
        self.gallery_layout = QGridLayout(self.gallery)
        self.gallery_layout.setContentsMargins(0, 0, 0, 4)
        self.gallery_layout.setHorizontalSpacing(GRID_GAP)
        self.gallery_layout.setVerticalSpacing(GRID_GAP)
        self.gallery_layout.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        )
        self.gallery_scroll.setWidget(self.gallery)
        self.gallery_scroll.viewport().installEventFilter(self)
        self.gallery_stack.addWidget(self.gallery_scroll)

        empty = QWidget()
        empty.setObjectName("galleryEmpty")
        empty_layout = QVBoxLayout(empty)
        empty_layout.setSpacing(10)
        empty_layout.addStretch(1)
        self.empty_icon = QLabel()
        self.empty_icon.setObjectName("emptyIcon")
        self.empty_icon.setFixedSize(58, 58)
        self.empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(self.empty_icon, 0, Qt.AlignmentFlag.AlignHCenter)
        self.empty_title = QLabel()
        self.empty_title.setObjectName("emptyTitle")
        empty_layout.addWidget(self.empty_title, 0, Qt.AlignmentFlag.AlignHCenter)
        self.empty_hint = QLabel()
        self.empty_hint.setObjectName("emptyHint")
        self.empty_hint.setWordWrap(True)
        self.empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(self.empty_hint)
        empty_layout.addStretch(1)
        self.gallery_stack.addWidget(empty)
        outer.addWidget(self.gallery_stack, 1)
        return root

    def _apply_style(self) -> None:
        self.setStyleSheet(STYLESHEET)

    def scan_now(self) -> None:
        self._load_cover.cache_clear()
        if self._auto_discover_paths:
            self.settings = load_settings()
        assert self.settings is not None

        workshop_dir = self.settings.workshop_dir
        if workshop_dir is None or not workshop_dir.is_dir():
            self.entries = []
            self._apply_filter()
            self._sync_video_page()
            self.statusBar().showMessage(
                "找不到 Wallpaper Engine Workshop，已重新自动查找 Steam 库。"
            )
            return

        self.statusBar().showMessage("扫描中...")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.entries = scan_workshop(workshop_dir)
            self._apply_filter()
            self._sync_video_page()
            self.statusBar().showMessage(f"扫描完成：{len(self.entries)} 项", 5000)
        except Exception as exc:
            QMessageBox.critical(self, "扫描失败", str(exc))
        finally:
            QApplication.restoreOverrideCursor()

    @property
    def video_page(self) -> VideoFramePage:
        if self._video_page is None:
            from .video_page import VideoFramePage

            page = VideoFramePage()
            self._video_page = page
            placeholder = self._video_tab_placeholder
            if placeholder is not None:
                index = self.tabs.indexOf(placeholder)
                if index >= 0:
                    was_current = self.tabs.currentIndex() == index
                    label = self.tabs.tabText(index)
                    icon = self.tabs.tabIcon(index)
                    self.tabs.blockSignals(True)
                    try:
                        self.tabs.removeTab(index)
                        self.tabs.insertTab(index, page, icon, label)
                        if was_current:
                            self.tabs.setCurrentIndex(index)
                    finally:
                        self.tabs.blockSignals(False)
                placeholder.deleteLater()
                self._video_tab_placeholder = None
            self._sync_video_page()
        return self._video_page

    def _on_tab_changed(self, index: int) -> None:
        if self._video_tab_placeholder is not None and self.tabs.widget(index) is self._video_tab_placeholder:
            _ = self.video_page

    def _sync_video_page(self) -> None:
        if self._video_page is None:
            return
        self._video_page.set_settings(self.settings)
        self._video_page.set_entries(self.entries)

    def _apply_filter(self) -> None:
        text = self.search_edit.text().strip().lower()
        self.filtered_entries = [
            entry
            for entry in self.entries
            if not text
            or text in entry.title.lower()
            or text in entry.workshop_id.lower()
        ]
        self.count_label.setText(f"{len(self.filtered_entries)} 项")
        if not self.filtered_entries:
            self.empty_icon.setPixmap(ui_icon("search" if text else "gallery", "#41688f").pixmap(
                QSize(28, 28), self.devicePixelRatioF()
            ))
            self.empty_title.setText("没有匹配的壁纸" if text else "还没有找到壁纸")
            self.empty_hint.setText(
                "试试其他标题或 Workshop ID，或清空搜索查看全部壁纸。"
                if text else "在 Steam 中下载订阅的壁纸后，点击「重新扫描」。"
            )
        self.gallery_stack.setCurrentIndex(0 if self.filtered_entries else 1)
        self.gallery_scroll.verticalScrollBar().setValue(0)
        self._rebuild_grid()

    def _clear_grid(self) -> None:
        while self.gallery_layout.count():
            item = self.gallery_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()
        self.cards = []

    def _rebuild_grid(self) -> None:
        self._clear_grid()
        for entry in self.filtered_entries:
            card = WallpaperCard(
                entry,
                _status_for_entry(entry),
                self._load_cover,
            )
            if self.worker is not None and not card.entry.error:
                card.export_button.setEnabled(False)
            card.export_requested.connect(self.export_entry)
            card.open_folder_requested.connect(self.open_entry_folder)
            self.cards.append(card)
        self._layout_cards(self.gallery_scroll.viewport().width(), rebuild=True)

    def _layout_cards(self, available: int, *, rebuild: bool = False) -> None:
        columns = grid_column_count(available)
        width = max(1, (available - (columns - 1) * GRID_GAP) // columns)
        if not rebuild and width == self._card_width and columns == self._grid_columns:
            return
        move_cards = rebuild or columns != self._grid_columns
        self._grid_columns = columns
        self._card_width = width
        for index, card in enumerate(self.cards):
            card.set_card_width(width)
            if move_cards:
                self.gallery_layout.addWidget(card, index // columns, index % columns)

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.Resize and watched is self.gallery_scroll.viewport():
            self._layout_cards(event.size().width())
        return super().eventFilter(watched, event)

    def export_entry(self, entry: WallpaperEntry) -> None:
        if self.worker is not None or self.settings is None:
            return
        self.worker = ExportWorker(entry, self.settings, self)
        self.worker.confirmation_needed.connect(self._ask_for_capture)
        self.worker.finished.connect(self._export_finished)
        for card in self.cards:
            if not card.entry.error:
                card.export_button.setEnabled(False)
        self.export_status.setText(f"正在导出「{entry.title}」…")
        self.export_status.show()
        self.feedback.show()
        self.worker.start()

    def _ask_for_capture(self, reason: str) -> None:
        if self.worker is None or self._close_after_export:
            return
        self.export_status.setText(f"「{self.worker.entry.title}」需要引擎抓图。{reason}")
        self.capture_button.show()
        self.cancel_button.setEnabled(True)
        self.cancel_button.show()

    def _approve_capture(self) -> None:
        if self.worker is None:
            return
        self.capture_button.hide()
        self.export_status.setText(f"正在后台抓取「{self.worker.entry.title}」，等待场景加载约 20 秒…")
        self.worker.decision.set()

    def _cancel_capture(self) -> None:
        if self.worker is not None:
            self.capture_button.hide()
            self.cancel_button.setEnabled(False)
            self.export_status.setText("正在取消抓图…")
            self.worker.cancel()

    def _export_finished(self) -> None:
        worker = self.worker
        if worker is None:
            return
        self.worker = None
        self.cancel_button.hide()
        self.capture_button.hide()
        for card in self.cards:
            if not card.entry.error:
                card.export_button.setEnabled(True)
        if worker.result is not None:
            self.last_output_dir = worker.result.output_dir
            self.open_button.setEnabled(True)
            self.export_status.setText(f"已导出「{worker.entry.title}」 · {self.last_output_dir}")
        else:
            self.export_status.setText(worker.error)
        worker.deleteLater()
        if self._close_after_export:
            self.close()

    def closeEvent(self, event) -> None:
        if self.worker is not None:
            self._close_after_export = True
            self._cancel_capture()
            event.ignore()
            return
        super().closeEvent(event)

    def open_entry_folder(self, entry: WallpaperEntry) -> None:
        if not entry.root.exists():
            self.statusBar().showMessage(f"文件夹不存在：{entry.root}", 5000)
            return
        os.startfile(entry.root)

    def open_last_output(self) -> None:
        if not self.last_output_dir:
            return
        os.startfile(self.last_output_dir)


def _status_for_entry(entry: WallpaperEntry) -> str:
    if entry.error:
        return "无法读取"
    if entry.main_file and entry.main_file.suffix.lower() in DIRECT_IMAGE_SUFFIXES:
        return "直接图片"
    if entry.main_file and entry.main_file.suffix.lower() in DIRECT_VIDEO_SUFFIXES:
        return "直接视频"
    if entry.has_scene_json:
        return "可尝试静态合成"
    if entry.has_scene_pkg:
        return "需要 RePKG"
    return "待判断"


def run_app() -> int:
    app = QApplication.instance() or QApplication([])
    window = MainWindow(auto_scan=False)
    window.show()
    QTimer.singleShot(0, window.scan_now)
    return app.exec()


def open_in_file_manager(path: Path) -> None:
    subprocess.Popen(["explorer", str(path)])
