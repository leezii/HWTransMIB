"""共享资源路径解析(兼容源码运行与 PyInstaller 打包)。

从 app.py 提取为公共模块,供 styles.py / icons.py 复用,避免反向依赖。
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

logger = logging.getLogger(__name__)


def resource_dir(subpath: str) -> str | None:
    """返回随包分发的资源目录(兼容源码与 PyInstaller 打包)。

    PyInstaller onefile 模式:资源解压到 sys._MEIPASS,用它在临时目录定位。
    源码运行:回退到 importlib.resources 定位安装路径。
    """
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidate = Path(meipass) / subpath
        if candidate.is_dir():
            return str(candidate)
    try:
        import importlib.resources
        parts = subpath.split("/")
        pkg = ".".join(parts[:-1])
        name = parts[-1]
        res = importlib.resources.files(pkg) / name
        with importlib.resources.as_file(res) as p:
            return str(p) if p.is_dir() else None
    except Exception:
        logger.debug("资源路径解析失败: %s", subpath, exc_info=True)
        return None
    return None
