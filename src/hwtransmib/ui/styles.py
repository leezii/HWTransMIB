"""全局扁平浅色样式加载。

QSS 作为随包资源(resources/styles.qss),通过 resource_dir 解析路径。
文件缺失则静默跳过——样式是锦上添花,不能阻断启动。
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QApplication

from hwtransmib.ui.resources import resource_dir


def _qss_path() -> str | None:
    """返回 styles.qss 路径;找不到返回 None。"""
    base = resource_dir("hwtransmib/ui/resources")
    if base is None:
        return None
    candidate = Path(base) / "styles.qss"
    return str(candidate) if candidate.is_file() else None


def apply_app_style(app: QApplication) -> None:
    """加载 resources/styles.qss 并应用到 app。文件缺失则跳过(不崩溃)。"""
    path = _qss_path()
    if path is None:
        return
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return
    app.setStyleSheet(text)
