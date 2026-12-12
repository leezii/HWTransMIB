"""应用数据/缓存目录的唯一出处。

数据目录遵循平台惯例;首次升级时把旧版 `~/.hwtransmib` 的内容复制过来:
- macOS:   ~/Library/Application Support/hwtransmib
- Windows: %LOCALAPPDATA%/hwtransmib
- Linux:   $XDG_DATA_HOME/hwtransmib 或 ~/.local/share/hwtransmib

缓存目录与用户数据分开(可安全删除):
- macOS:   ~/Library/Caches/hwtransmib
- Windows: %LOCALAPPDATA%/hwtransmib/cache
- Linux:   $XDG_CACHE_HOME/hwtransmib 或 ~/.cache/hwtransmib

编译缓存路径带 pysnmp/pysmi 版本号与产物格式版本:依赖升级或产物格式
变更后旧缓存自动失效,避免 PyFileSearcher 按 mtime 复用旧版本生成的 .py
导致难查的导入异常。
"""
from __future__ import annotations

import logging
import os
import shutil
import sys
from pathlib import Path

APP_NAME = "hwtransmib"
_LEGACY_DIR_NAME = ".hwtransmib"

# 编译产物格式版本。打开 loadTexts/genTexts 之前生成的 .py 不含
# DESCRIPTION/STATUS 等文本块,升级后必须整体失效,否则用户仍会加载到
# 无文本的旧产物(缓存键里只有依赖版本,不会自动区分)。
_COMPILE_SCHEMA = "texts1"
# 迁移旧目录时跳过的子目录:缓存可重建,复制它们只是浪费时间和空间
_MIGRATION_SKIP = ("compiled", "cache")

logger = logging.getLogger(__name__)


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
    """用户数据目录:平台惯例目录,兼容旧版 `~/.hwtransmib`。

    平台目录已有数据时直接使用;否则把旧目录内容一次性复制过来
    (源目录保留,不做破坏性移动)。迁移失败时继续沿用旧目录,
    避免升级后收藏/历史/配置"消失"。
    """
    target = _base_data_dir()
    legacy = legacy_data_dir()
    if _has_entries(target):
        return target
    if not _has_entries(legacy):
        return target
    try:
        _migrate(legacy, target)
    except OSError:
        logger.warning("迁移旧数据目录失败,继续使用 %s", legacy, exc_info=True)
        return legacy
    return target


def _has_entries(path: Path) -> bool:
    """目录存在且非空(不可读时按空处理,不阻断启动)。"""
    try:
        return path.is_dir() and any(path.iterdir())
    except OSError:
        return False


def _migrate(legacy: Path, target: Path) -> None:
    """把旧目录内容复制到平台目录(跳过可重建的缓存子目录)。"""
    target.mkdir(parents=True, exist_ok=True)
    try:
        shutil.copytree(
            legacy,
            target,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns(*_MIGRATION_SKIP),
        )
    except OSError:
        # 复制到一半失败:清掉半成品再抛出,避免下次读到残缺数据。
        # 此处 target 在迁移前必为空(见 data_dir 的前置判断)。
        shutil.rmtree(target, ignore_errors=True)
        raise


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
    """MIB 编译产物缓存目录,带依赖版本与产物格式版本。"""
    versions = (
        f"pysnmp-{_installed_version('pysnmp')}"
        f"-pysmi-{_installed_version('pysmi')}"
        f"-{_COMPILE_SCHEMA}"
    )
    return cache_dir() / "compiled" / versions
