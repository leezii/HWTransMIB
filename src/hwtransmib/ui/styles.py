"""全局样式加载:变量化 QSS + 双主题(跟随系统深浅)。

styles.qss 用 @变量占位符,theme-{light|dark}.json 提供配色。
应用时读模板 + 当前主题配色 → str.replace 替换 → setStyleSheet。
文件缺失/损坏均回退浅色或空样式,不阻断启动。
"""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtWidgets import QApplication

from hwtransmib.ui.resources import resource_dir


def _resource_base() -> str | None:
    """返回 resources 目录路径;找不到返回 None。"""
    return resource_dir("hwtransmib/ui/resources")


def _read_qss_template() -> str | None:
    """读 styles.qss 模板;找不到返回 None。"""
    base = _resource_base()
    if base is None:
        return None
    candidate = Path(base) / "styles.qss"
    if not candidate.is_file():
        return None
    try:
        return candidate.read_text(encoding="utf-8")
    except OSError:
        return None


def _read_theme(dark: bool) -> dict[str, str] | None:
    """读 theme-{dark|light}.json;找不到/损坏返回 None。"""
    base = _resource_base()
    if base is None:
        return None
    name = "theme-dark.json" if dark else "theme-light.json"
    candidate = Path(base) / name
    if not candidate.is_file():
        return None
    try:
        data = json.loads(candidate.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, json.JSONDecodeError, ValueError):
        pass
    return None


def _is_dark() -> bool:
    """检测系统当前是否深色主题。Unknown/不支持返回 False。

    ColorScheme 是 Qt 命名空间枚举(Qt.ColorScheme),不在 QStyleHints 实例上。
    """
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication
    return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark


def _resolve_qss() -> str:
    """读 QSS 模板 + 当前主题配色 → 变量替换 → 返回完整 QSS。

    按 key 长度降序替换,避免 @primary 误伤 @primary-hover/@primary-pressed
    这类前缀子串冲突。
    """
    qss = _read_qss_template()
    if qss is None:
        return ""
    theme = _read_theme(_is_dark())
    if theme is None:
        theme = _read_theme(False)  # 深色缺失回退浅色
    if theme is None:
        return qss  # 配色全缺失,返回未替换模板(容错)
    for key in sorted(theme.keys(), key=len, reverse=True):
        qss = qss.replace(f"@{key}", theme[key])
    return qss


def apply_app_style(app: QApplication) -> None:
    """应用当前主题的 QSS。文件缺失则跳过(不崩溃)。"""
    app.setStyleSheet(_resolve_qss())
