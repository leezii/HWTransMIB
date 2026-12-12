"""共享资源路径解析(兼容源码、PyInstaller 与 zipimport 安装形态)。

从 app.py 提取为公共模块,供 styles.py / icons.py 复用,避免反向依赖。
"""
from __future__ import annotations

import importlib.resources
import logging
import shutil
import sys
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)

#: 非文件系统安装形态(zipapp/egg)下解压出的资源目录。
#: 必须存活到进程结束——调用方会随时按该路径读图标/QSS,不能返回会失效的路径。
_extracted_dirs: list[tempfile.TemporaryDirectory] = []


def resource_dir(subpath: str) -> str | None:
    """返回随包分发的资源目录;找不到返回 None。

    PyInstaller onefile:资源解压到 sys._MEIPASS,优先用它。
    源码/常规安装:importlib.resources 给出真实目录路径,直接返回。
    zipapp/egg:解压到进程级临时目录并保留,避免返回的路径在 as_file
    上下文退出后失效(那会变成一个悬空路径)。
    """
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidate = Path(meipass) / subpath
        if candidate.is_dir():
            return str(candidate)
    try:
        parts = subpath.split("/")
        res = importlib.resources.files(".".join(parts[:-1])) / parts[-1]
        if isinstance(res, Path):
            # 常规安装:直接就是真实路径,不要经 as_file(它只保证上下文内有效)
            return str(res) if res.is_dir() else None
        return _extract_resource_dir(res, parts[-1])
    except Exception:
        logger.debug("资源路径解析失败: %s", subpath, exc_info=True)
        return None


def _extract_resource_dir(res, name: str) -> str | None:
    """把非文件系统的资源目录复制到进程级临时目录。

    Python 3.12+ 的 as_file 支持目录;3.11 会抛异常,由调用方兜底为 None。
    """
    holder = tempfile.TemporaryDirectory(prefix="hwtransmib_res_")
    try:
        with importlib.resources.as_file(res) as source:
            src = Path(source)
            if not src.is_dir():
                holder.cleanup()
                return None
            dest = Path(holder.name) / name
            shutil.copytree(src, dest)
    except BaseException:
        holder.cleanup()
        raise
    _extracted_dirs.append(holder)  # 进程存活期间保留解压结果
    return str(dest)


def app_icon_path() -> str | None:
    """应用图标路径(app-icon.png);找不到返回 None。

    窗口图标与任务栏图标共用,避免各调用方各自拼路径。
    """
    base = resource_dir("hwtransmib/ui/resources")
    if base is None:
        return None
    candidate = Path(base) / "app-icon.png"
    return str(candidate) if candidate.exists() else None
