from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QLineEdit, QMenu, QStyle


# Windows ships these Fluent glyphs with both Segoe icon families.
_GLYPHS = {
    "search": (0xE721, QStyle.StandardPixmap.SP_FileDialogContentsView),
    "refresh": (0xE72C, QStyle.StandardPixmap.SP_BrowserReload),
    "folder": (0xE8B7, QStyle.StandardPixmap.SP_DirOpenIcon),
    "export": (0xE896, QStyle.StandardPixmap.SP_DialogSaveButton),
    "copy": (0xE8C8, QStyle.StandardPixmap.SP_FileDialogDetailedView),
    "gallery": (0xEB9F, QStyle.StandardPixmap.SP_FileDialogListView),
    "image": (0xE91B, QStyle.StandardPixmap.SP_FileIcon),
    "video": (0xE8B2, QStyle.StandardPixmap.SP_MediaPlay),
    "camera": (0xE722, QStyle.StandardPixmap.SP_ComputerIcon),
    "play": (0xE768, QStyle.StandardPixmap.SP_MediaPlay),
    "pause": (0xE769, QStyle.StandardPixmap.SP_MediaPause),
    "volume": (0xE767, QStyle.StandardPixmap.SP_MediaVolume),
    "mute": (0xE74F, QStyle.StandardPixmap.SP_MediaVolumeMuted),
}


def _glyph_pixmap(family: str, code: int, color: str) -> QPixmap:
    pixmap = QPixmap(72, 72)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    font = QFont(family)
    font.setPixelSize(60)
    painter.setFont(font)
    painter.setPen(QColor(color))
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, chr(code))
    painter.end()
    pixmap.setDevicePixelRatio(3)
    return pixmap


@lru_cache(maxsize=1)
def _icon_font_family() -> str | None:
    for family in ("Segoe Fluent Icons", "Segoe MDL2 Assets"):
        if QFontDatabase.hasFamily(family):
            return family
    return None


@lru_cache(maxsize=None)
def ui_icon(name: str, color: str = "#455568", disabled_color: str | None = None) -> QIcon:
    code, fallback = _GLYPHS[name]
    family = _icon_font_family()
    if family is None:
        return QApplication.style().standardIcon(fallback)
    icon = QIcon(_glyph_pixmap(family, code, color))
    if disabled_color is not None:
        icon.addPixmap(_glyph_pixmap(family, code, disabled_color), QIcon.Mode.Disabled)
    return icon


def configure_search(edit: QLineEdit) -> None:
    edit.setObjectName("searchField")
    edit.setClearButtonEnabled(True)
    edit.addAction(ui_icon("search"), QLineEdit.ActionPosition.LeadingPosition)
    edit.setAccessibleName(edit.placeholderText())


def entry_context_menu(parent, workshop_id: str, open_folder) -> QMenu:
    """Create a standard right-click menu for opening a wallpaper folder or copying its ID."""

    menu = QMenu(parent)
    open_action = menu.addAction(ui_icon("folder"), "打开所在文件夹")
    open_action.triggered.connect(lambda _checked=False: open_folder())
    copy_action = menu.addAction(ui_icon("copy"), "复制 Workshop ID")
    copy_action.triggered.connect(
        lambda _checked=False: QApplication.clipboard().setText(workshop_id)
    )
    return menu


STYLESHEET = """
QWidget {
    color: #202124;
    font-family: "Roboto", "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 14px;
}
QMainWindow, QWidget#galleryPage, QWidget#gallery, QStackedWidget#galleryStack,
QWidget#galleryEmpty, QScrollArea#galleryScroll { background: #f8fafd; }
QLabel { background: transparent; border: none; }
QTabWidget#workspace { background: white; }
QTabWidget#workspace::pane { border: none; border-top: 1px solid #dce3eb; background: #f8fafd; }
QTabWidget#workspace::tab-bar { alignment: left; }
QLabel#appName { font-size: 18px; font-weight: 600; color: #253348; }
QLabel#brandMark { background: #d3e3fd; border-radius: 11px; }
QTabBar { background: transparent; }
QTabBar::tab {
    background: transparent; color: #445365; border: none;
    border-radius: 16px; margin: 12px 2px; padding: 7px 17px;
}
QTabBar::tab:hover { background: #edf2f9; }
QTabBar::tab:selected { color: #0b4190; background: #d3e3fd; font-weight: 600; }
QTabBar::tab:focus { border: 1px solid #0b57d0; padding: 6px 16px; }
QLabel#pageTitle { font-size: 28px; font-weight: 600; color: #1b2b40; }
QLabel#itemCount, QLabel#muted { color: #506070; }
QLabel#itemCount { padding: 1px 0; }
QLineEdit#searchField {
    background: #eaf0f8; color: #1f2d3d; border: 1px solid #eaf0f8;
    border-radius: 19px; padding: 5px 10px; min-height: 26px;
    selection-background-color: #b6d2ff; selection-color: #142d50;
}
QLineEdit#searchField:hover { background: #e4ecf6; }
QLineEdit#searchField:focus { background: white; border-color: #0b57d0; }
QPushButton {
    background: white; color: #32455c; border: 1px solid #c6d0dd;
    border-radius: 16px; padding: 5px 13px; min-height: 20px;
}
QPushButton:hover { background: #edf3fc; border-color: #a4b8d0; }
QPushButton:pressed { background: #dae6f7; }
QPushButton:focus { border-color: #0b57d0; }
QPushButton:disabled { background: #f0f2f5; color: #737e8b; border-color: #dfe4eb; }
QPushButton#primaryAction {
    background: #0b57d0; color: white; border-color: #0b57d0; font-weight: 600;
}
QPushButton#primaryAction:hover { background: #0849b5; }
QPushButton#primaryAction:pressed { background: #063888; }
QPushButton#primaryAction:focus { border-color: #172c54; }
QPushButton#primaryAction:disabled {
    background: #e4e9f0; border-color: #e4e9f0; color: #697587;
}
QScrollArea#galleryScroll { border: none; }
QFrame#wallpaperCard { background: white; border: 1px solid #dce3ec; border-radius: 16px; }
QFrame#wallpaperCard:hover { border-color: #9bb4d4; }
QLabel#cardTitle { color: #1c2838; font-size: 15px; font-weight: 600; }
QLabel#cardStatus { color: #536377; font-size: 12px; }
QLabel#cardStatus[invalid="true"] { color: #a0322b; }
QPushButton#cardExport {
    background: #edf3fd; border: 1px solid #edf3fd; border-radius: 15px;
    padding: 2px 9px; min-height: 24px; color: #154c96; font-size: 13px;
}
QPushButton#cardExport:hover { background: #d3e3fd; border-color: #c2d8f9; }
QPushButton#cardExport:focus { border-color: #0b57d0; }
QPushButton#cardExport:pressed { background: #c2d8f9; }
QPushButton#cardExport:disabled { background: #f0f2f5; color: #737e8b; border-color: #f0f2f5; }
QLabel#emptyIcon { background: #dfebfc; border-radius: 29px; }
QLabel#emptyTitle { font-size: 19px; font-weight: 600; color: #26384d; }
QLabel#emptyHint { color: #526276; }
QFrame#exportFeedback { background: #e6effc; border: none; border-radius: 12px; }
QStatusBar { color: #506070; background: #f8fafd; font-size: 12px; }
QStatusBar::item { border: none; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 0; }
QScrollBar::handle:vertical { background: #bac5d3; border-radius: 4px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: #899aae; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QMenu {
    background: white; color: #202124; border: 1px solid #dce3ec;
    border-radius: 10px; padding: 4px;
}
QMenu::item { padding: 6px 14px; border-radius: 6px; }
QMenu::item:selected { background: #edf3fc; color: #0b4190; }
"""
