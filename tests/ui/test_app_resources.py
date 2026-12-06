"""应用资源加载测试(兼容 PyInstaller)。"""
import json
from pathlib import Path

from hwtransmib.ui.app import _app_icon_path, _standard_mibs_dir
from hwtransmib.ui.resources import resource_dir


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
    path = _app_icon_path()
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

