"""应用资源加载测试(兼容 PyInstaller)。"""
import json
from pathlib import Path

from hwtransmib.ui.app import _standard_mibs_dir
from hwtransmib.ui.resources import app_icon_path, resource_dir


def test_standard_mibs_dir_found():
    """标准 MIB 目录能被定位(用 importlib.resources,非 __file__)。"""
    path = _standard_mibs_dir()
    assert path is not None
    assert Path(path).is_dir()


def test_standard_mibs_dir_contains_files():
    """标准 MIB 目录含 MIB 文件。"""
    path = Path(_standard_mibs_dir())
    files = list(path.iterdir())
    assert len(files) > 0
    assert any("SNMPv2-SMI" in f.name for f in files)


def test_app_icon_path_found():
    """应用图标能被定位。"""
    path = app_icon_path()
    assert path is not None
    assert "app-icon.png" in path


def _bundled_templates_file() -> Path:
    """定位随包分发的内置模板文件。"""
    data_dir = resource_dir("hwtransmib/kernel/data")
    assert data_dir is not None, "找不到 kernel/data 资源目录"
    return Path(data_dir) / "templates.json"


def test_bundled_templates_file_found():
    """内置 templates.json 随包分发且是合法 JSON 对象。"""
    path = _bundled_templates_file()
    assert path.is_file()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    assert isinstance(data.get("templates"), list)


def test_bundled_templates_entries_well_formed():
    """内置模板每条都含非空字符串 oid/template(空数组时自然通过)。

    防止以后增补公共模板时写入缺字段或类型错误的条目。
    """
    data = json.loads(_bundled_templates_file().read_text(encoding="utf-8"))
    for entry in data["templates"]:
        assert isinstance(entry, dict)
        assert isinstance(entry.get("oid"), str) and entry["oid"]
        assert isinstance(entry.get("template"), str) and entry["template"]



class _FakeTraversable:
    """非 pathlib.Path 的 Traversable,模拟 zip/egg 包内资源。"""

    def __init__(self, name: str = "") -> None:
        self.name = name

    def __truediv__(self, other: str) -> "_FakeTraversable":
        return _FakeTraversable(other)

    def is_dir(self) -> bool:
        return True


def test_resource_dir_survives_as_file_context(monkeypatch, tmp_path):
    """zipimport 形态下返回的目录必须在 as_file 上下文退出后依然可用。

    回归点:此前直接 return as_file(...) 里的路径,上下文一退出临时目录
    就被删除,调用方拿到的是悬空路径(图标/QSS 静默失效)。
    """
    import contextlib
    import shutil

    from hwtransmib.ui import resources

    payload = tmp_path / "payload"
    (payload / "icons").mkdir(parents=True)
    (payload / "icons" / "star.svg").write_text("<svg/>", encoding="utf-8")

    @contextlib.contextmanager
    def fake_as_file(_res):
        extracted = tmp_path / "extracted"
        shutil.copytree(payload, extracted)
        try:
            yield extracted
        finally:
            shutil.rmtree(extracted)  # as_file 的语义:上下文结束即清理

    monkeypatch.setattr(
        resources.importlib.resources, "files", lambda _pkg: _FakeTraversable()
    )
    monkeypatch.setattr(
        resources.importlib.resources, "as_file", fake_as_file
    )

    result = resources.resource_dir("hwtransmib/ui/resources")

    assert result is not None
    assert Path(result, "icons", "star.svg").is_file()


def test_resource_dir_prefers_pyinstaller_meipass(monkeypatch, tmp_path):
    """PyInstaller onefile:优先用 sys._MEIPASS 下的解压目录。"""
    import sys

    target = tmp_path / "bundle" / "hwtransmib" / "ui" / "resources"
    target.mkdir(parents=True)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "bundle"), raising=False)

    assert resource_dir("hwtransmib/ui/resources") == str(target)


def test_resource_dir_returns_none_when_missing():
    assert resource_dir("hwtransmib/ui/does-not-exist") is None


def test_extract_resource_dir_returns_none_for_file(monkeypatch, tmp_path):
    """解压目标是文件而不是目录时返回 None,不抛异常。"""
    import contextlib

    from hwtransmib.ui import resources

    not_a_dir = tmp_path / "plain.txt"
    not_a_dir.write_text("x", encoding="utf-8")

    @contextlib.contextmanager
    def fake_as_file(_res):
        yield not_a_dir

    monkeypatch.setattr(
        resources.importlib.resources, "as_file", fake_as_file
    )

    assert resources._extract_resource_dir(_FakeTraversable(), "x") is None
