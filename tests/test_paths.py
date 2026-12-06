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


def test_data_dir_prefers_legacy_when_present(home, monkeypatch):
    """旧版 ~/.hwtransmib 存在时沿用,避免升级后收藏/历史"消失"。"""
    monkeypatch.setattr(sys, "platform", "darwin")
    legacy = home / ".hwtransmib"
    legacy.mkdir()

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
    """缓存路径带 pysnmp/pysmi 版本:升级依赖后旧产物自动失效。"""
    monkeypatch.setattr(sys, "platform", "darwin")

    compiled = paths.compiled_cache_dir()

    assert compiled.parent.name == "compiled"
    assert compiled.parent.parent == paths.cache_dir()
    assert "pysnmp-" in compiled.name
    assert "pysmi-" in compiled.name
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
