"""JsonStore 测试:原子写入 + 损坏回退。"""
import json
from pathlib import Path

import pytest

from hwtransmib.persistence.json_store import JsonStore


def test_write_then_read(tmp_path: Path):
    store = JsonStore(tmp_path / "data.json", default={"items": []})
    store.write({"items": [1, 2, 3]})
    assert store.read() == {"items": [1, 2, 3]}


def test_default_when_missing(tmp_path: Path):
    store = JsonStore(tmp_path / "missing.json", default={"a": 1})
    assert store.read() == {"a": 1}


def test_corrupt_file_falls_back_to_default(tmp_path: Path):
    path = tmp_path / "bad.json"
    path.write_text("{ not valid json")
    store = JsonStore(path, default={"x": 0})
    assert store.read() == {"x": 0}


def test_corrupt_file_is_backed_up(tmp_path: Path):
    path = tmp_path / "bad.json"
    path.write_text("{ broken")
    JsonStore(path, default={})
    backups = list(tmp_path.glob("bad.json.corrupt.*"))
    assert len(backups) == 1


def test_atomic_write_no_partial_file(tmp_path: Path):
    path = tmp_path / "data.json"
    store = JsonStore(path, default={})
    store.write({"k": "v"})
    assert json.loads(path.read_text()) == {"k": "v"}
    # 不应残留临时文件
    assert list(tmp_path.glob("*.tmp")) == []


def test_non_dict_json_falls_back_to_default(tmp_path: Path):
    """顶层是数组等非对象 → 视为损坏,返回默认值而非把 list 交给调用方。"""
    path = tmp_path / "list.json"
    path.write_text("[1, 2, 3]", encoding="utf-8")
    store = JsonStore(path, default={"x": 0})
    assert store.read() == {"x": 0}


def test_non_dict_json_backed_up(tmp_path: Path):
    """非对象 JSON 在构造时即被备份,便于诊断。"""
    path = tmp_path / "list.json"
    path.write_text('["bad"]', encoding="utf-8")
    JsonStore(path, default={})
    assert len(list(tmp_path.glob("list.json.corrupt.*"))) == 1


def test_write_failure_cleans_temp_file(tmp_path: Path, monkeypatch):
    """写入中途失败(如磁盘满)→ 清理临时文件并抛原异常,不留垃圾。"""
    import hwtransmib.persistence.json_store as js

    store = JsonStore(tmp_path / "data.json", default={})

    def _raise(*_args):
        raise OSError("disk full")

    monkeypatch.setattr(js.os, "replace", _raise)
    with pytest.raises(OSError):
        store.write({"k": "v"})
    assert list(tmp_path.glob("*.tmp")) == []


def test_backup_failure_is_tolerated(tmp_path: Path, monkeypatch):
    """损坏备份失败(如权限问题)不应阻断读取,文件保持原样。"""
    import hwtransmib.persistence.json_store as js

    path = tmp_path / "bad.json"
    path.write_text("{ broken", encoding="utf-8")

    def _raise(*_args):
        raise OSError("permission denied")

    monkeypatch.setattr(js.os, "replace", _raise)
    store = JsonStore(path, default={"x": 0})  # 不应抛异常
    assert store.read() == {"x": 0}
    assert path.exists()
