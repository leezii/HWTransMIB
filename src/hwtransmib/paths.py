"""应用数据/缓存目录的唯一出处。

数据目录遵循平台惯例,并兼容旧版 `~/.hwtransmib`:
- macOS:   ~/Library/Application Support/hwtransmib
- Windows: %LOCALAPPDATA%/hwtransmib
- Linux:   $XDG_DATA_HOME/hwtransmib 或 ~/.local/share/hwtransmib

缓存目录与用户数据分开(可安全删除):
- macOS:   ~/Library/Caches/hwtransmib
- Windows: %LOCALAPPDATA%/hwtransmib/cache
- Linux:   $XDG_CACHE_HOME/hwtransmib 或 ~/.cache/hwtransmib

编译缓存路径带 pysnmp/pysmi 版本号:依赖升级后旧产物自动失效,
避免 PyFileSearcher 按 mtime 复用旧版本生成的 .py 导致难查的导入异常。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "hwtransmib"
_LEGACY_DIR_NAME = ".hwtransmib"


def legacy_data_dir() -> Path:
    """旧版本使用的数据目录(~/.hwtransmib)。"""
    return Path.home() / _LEGACY_DIR_NAME


def _base_data_dir() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    if sys.platform.startswith("win"):
        local = os.environ.get("LOCALAPPDATA")
        if local:
            return Path(local) / APP_NAME
        return Path.home() / "AppData" / "Local" / APP_NAME
    xdg = os.environ.get("XDG_DATA_HOME")
    return (Path(xdg) if xdg else Path.home() / ".local" / "share") / APP_NAME


def data_dir() -> Path:
    """用户数据目录:旧目录存在时沿用,否则用平台惯例目录。"""
    legacy = legacy_data_dir()
    if legacy.is_dir():
        return legacy
    return _base_data_dir()


def cache_dir() -> Path:
    """缓存根目录(与用户数据分离,可安全删除)。"""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / APP_NAME
    if sys.platform.startswith("win"):
        local = os.environ.get("LOCALAPPDATA")
        base = Path(local) if local else Path.home() / "AppData" / "Local"
        return base / APP_NAME / "cache"
    xdg = os.environ.get("XDG_CACHE_HOME")
    return (Path(xdg) if xdg else Path.home() / ".cache") / APP_NAME


def _installed_version(package: str) -> str:
    try:
        from importlib.metadata import version

        return version(package)
    except Exception:  # 包不可用(裁剪/开发环境)时不阻断启动
        return "unknown"


def compiled_cache_dir() -> Path:
    """MIB 编译产物缓存目录,带 pysnmp/pysmi 版本维度。"""
    versions = f"pysnmp-{_installed_version('pysnmp')}-pysmi-{_installed_version('pysmi')}"
    return cache_dir() / "compiled" / versions
