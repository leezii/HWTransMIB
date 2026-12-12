"""数据/缓存目录的唯一出处:平台惯例 + 旧目录兼容 + 缓存版本化。"""
from __future__ import annotations

import pathlib
import sys

import pytest

from hwtransmib import paths
from hwtransmib.logging_setup import default_log_path
from hwtransmib.persistence.user_data import UserData


@pytest.fixture
def home(tmp_path, monkeypatch):
    """把 Path.home() 指向临时目录。

    不能只设置 HOME 环境变量:Windows 上 Path.home() 走 USERPROFILE,
    不会读 HOME,测试会落到真实用户目录。
    """
    monkeypatch.setattr(pathlib.Path, "home", classmethod(lambda cls: tmp_path))
    return tmp_path


def test_data_dir_migrates_legacy_contents(home, monkeypatch):
    """旧目录有数据、平台目录还没有时,复制过来且保留源目录。"""
    monkeypatch.setattr(sys, "platform", "darwin")
    legacy = home / ".hwtransmib"
    legacy.mkdir()
    (legacy / "config.json").write_text('{"a": 1}', encoding="utf-8")

    target = home / "Library" / "Application Support" / "hwtransmib"

    assert paths.data_dir() == target
    assert (target / "config.json").read_text(encoding="utf-8") == '{"a": 1}'
    # 源目录不做破坏性移动
    assert (legacy / "config.json").exists()


def test_data_dir_migration_skips_cache_subdirs(home, monkeypatch):
    """可重建的编译缓存不参与迁移。"""
    monkeypatch.setattr(sys, "platform", "darwin")
    legacy = home / ".hwtransmib"
    (legacy / "compiled").mkdir(parents=True)
    (legacy / "config.json").write_text("{}", encoding="utf-8")

    target = paths.data_dir()

    assert (target / "config.json").exists()
    assert not (target / "compiled").exists()


def test_data_dir_keeps_existing_platform_data(home, monkeypatch):
    """平台目录已有数据时不再迁移,避免覆盖较新的配置。"""
    monkeypatch.setattr(sys, "platform", "darwin")
    target = home / "Library" / "Application Support" / "hwtransmib"
    target.mkdir(parents=True)
    (target / "config.json").write_text('{"new": 1}', encoding="utf-8")
    legacy = home / ".hwtransmib"
    legacy.mkdir()
    (legacy / "config.json").write_text('{"old": 1}', encoding="utf-8")

    assert paths.data_dir() == target
    assert (target / "config.json").read_text(encoding="utf-8") == '{"new": 1}'


def test_data_dir_ignores_empty_legacy(home, monkeypatch):
    """旧目录存在但为空时直接用平台目录。"""
    monkeypatch.setattr(sys, "platform", "darwin")
    (home / ".hwtransmib").mkdir()

    assert paths.data_dir() == home / "Library" / "Application Support" / "hwtransmib"


def test_data_dir_falls_back_to_legacy_when_migration_fails(home, monkeypatch):
    """迁移失败(如磁盘满/权限)时继续用旧目录,不丢数据。"""
    monkeypatch.setattr(sys, "platform", "darwin")
    legacy = home / ".hwtransmib"
    legacy.mkdir()
    (legacy / "config.json").write_text("{}", encoding="utf-8")

    def _boom(*_args, **_kwargs):
        raise OSError("no space left")

    monkeypatch.setattr(paths.shutil, "copytree", _boom)

    assert paths.data_dir() == legacy


def test_data_dir_uses_macos_platform_dir_without_legacy(home, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")

    assert paths.data_dir() == home / "Library" / "Application Support" / "hwtransmib"


def test_data_dir_respects_xdg_data_home(home, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(home / "xdg"))

    assert paths.data_dir() == home / "xdg" / "hwtransmib"


def test_data_dir_falls_back_to_local_share(home, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)

    assert paths.data_dir() == home / ".local" / "share" / "hwtransmib"


def test_data_dir_uses_localappdata_on_windows(home, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(home / "AppData" / "Local"))

    assert paths.data_dir() == home / "AppData" / "Local" / "hwtransmib"


def test_cache_dir_is_separate_from_data_dir(home, monkeypatch):
    """缓存属于可丢弃数据,不应混在用户数据目录里。"""
    monkeypatch.setattr(sys, "platform", "darwin")

    cache = paths.cache_dir()

    assert cache == home / "Library" / "Caches" / "hwtransmib"
    assert paths.data_dir() != cache


def test_compiled_cache_dir_carries_dependency_versions(home, monkeypatch):
    """缓存路径带 pysnmp/pysmi 版本与产物格式版本:升级后旧产物自动失效。"""
    monkeypatch.setattr(sys, "platform", "darwin")

    compiled = paths.compiled_cache_dir()

    assert compiled.parent.name == "compiled"
    assert compiled.parent.parent == paths.cache_dir()
    assert "pysnmp-" in compiled.name
    assert "pysmi-" in compiled.name
    # 产物格式版本:打开 loadTexts 之前的缓存无 DESCRIPTION,必须区分开
    assert paths._COMPILE_SCHEMA in compiled.name
    # 版本号必须来自实际安装的包,而不是写死的字符串
    import importlib.metadata as metadata

    assert metadata.version("pysnmp") in compiled.name
    assert metadata.version("pysmi") in compiled.name


def test_user_data_defaults_to_data_dir(home, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")

    assert UserData().base_dir == paths.data_dir()


def test_log_path_defaults_to_data_dir(home, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")

    assert default_log_path().parent == paths.data_dir()


def test_app_compile_cache_uses_paths(home, monkeypatch):
    from hwtransmib.ui.app import _compile_cache_dir

    monkeypatch.setattr(sys, "platform", "darwin")

    assert _compile_cache_dir() == paths.compiled_cache_dir()


def test_data_dir_falls_back_when_localappdata_missing(home, monkeypatch):
    """Windows 上 LOCALAPPDATA 缺失时回退到 ~/AppData/Local。"""
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.delenv("LOCALAPPDATA", raising=False)

    assert paths.data_dir() == home / "AppData" / "Local" / "hwtransmib"


def test_cache_dir_uses_localappdata_on_windows(home, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(home / "AppData" / "Local"))

    assert paths.cache_dir() == home / "AppData" / "Local" / "hwtransmib" / "cache"


def test_cache_dir_respects_xdg_cache_home(home, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("XDG_CACHE_HOME", str(home / "xdg-cache"))

    assert paths.cache_dir() == home / "xdg-cache" / "hwtransmib"


def test_cache_dir_falls_back_to_dot_cache(home, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)

    assert paths.cache_dir() == home / ".cache" / "hwtransmib"


def test_legacy_data_dir_is_home_dot_dir(home):
    assert paths.legacy_data_dir() == home / ".hwtransmib"


def test_installed_version_unknown_when_metadata_missing(monkeypatch):
    """包元数据不可用(裁剪/开发环境)时返回 unknown,不抛异常。"""
    import importlib.metadata

    def _boom(_name):
        raise importlib.metadata.PackageNotFoundError("pysnmp")

    monkeypatch.setattr(importlib.metadata, "version", _boom)

    assert paths._installed_version("pysnmp") == "unknown"
