from __future__ import annotations

import re
from pathlib import Path

EXPORT_GROUP_NAME = "导出原图"
VIDEO_GROUP_NAME = "导出视频"
_INVALID_WINDOWS_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def sanitize_windows_name(value: str, fallback: str = "untitled") -> str:
    cleaned = _INVALID_WINDOWS_NAME.sub("_", value).strip().rstrip(". ")
    return cleaned or fallback


def wallpaper_file_stem(title: str, workshop_id: str) -> str:
    return f"{sanitize_windows_name(title)[:100]} [{sanitize_windows_name(workshop_id)}]"


def export_folder_for(root: Path, *, video: bool = False) -> Path:
    return Path(root) / (VIDEO_GROUP_NAME if video else EXPORT_GROUP_NAME)
