"""SVG 图标加载与缓存。

按名字加载 resources/icons/{name}.svg,带内存缓存。
路径解析失败返回空 QIcon(QIcon() 是 null icon,不报错),
按钮/树照常工作只是没图标——容错优先。
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QIcon

from hwtransmib.ui.resources import resource_dir

_cache: dict[str, QIcon] = {}


def _icon_path(name: str) -> str | None:
    """返回 resources/icons/{name}.svg 路径;找不到返回 None。"""
    base = resource_dir("hwtransmib/ui/resources")
    if base is None:
        return None
    candidate = Path(base) / "icons" / f"{name}.svg"
    return str(candidate) if candidate.is_file() else None


def icon(name: str) -> QIcon:
    """按名字加载 SVG 图标,带内存缓存。找不到返回空 QIcon。"""
    if name not in _cache:
        path = _icon_path(name)
        _cache[name] = QIcon(path) if path else QIcon()
    return _cache[name]
