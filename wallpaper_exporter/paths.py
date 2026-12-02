from __future__ import annotations

import re
from pathlib import Path

EXPORT_GROUP_NAME = "导出原图"
FRAME_GROUP_NAME = "视频帧"
_INVALID_WINDOWS_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def sanitize_windows_name(value: str, fallback: str = "untitled") -> str:
    cleaned = _INVALID_WINDOWS_NAME.sub("_", value).strip().rstrip(". ")
    return cleaned or fallback


def _item_folder(title: str, workshop_id: str | None) -> str:
    name = sanitize_windows_name(title)
    if workshop_id is None:
        return name
    return f"{name[:100]} [{sanitize_windows_name(workshop_id)}]"


def export_folder_for(root: Path, title: str, workshop_id: str | None = None) -> Path:
    return Path(root) / EXPORT_GROUP_NAME / _item_folder(title, workshop_id)


def frames_folder_for(root: Path, title: str, workshop_id: str | None = None) -> Path:
    return Path(root) / FRAME_GROUP_NAME / _item_folder(title, workshop_id)
