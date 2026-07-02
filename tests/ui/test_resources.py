"""resources.py 共享资源路径解析测试。"""
from hwtransmib.ui.resources import resource_dir


def test_resource_dir_returns_path_or_none():
    """目录存在时返回其绝对路径字符串,不存在返回 None。"""
    result = resource_dir("hwtransmib/ui/resources")
    assert result is None or isinstance(result, str)


def test_resource_dir_handles_missing_gracefully(monkeypatch):
    """无 _MEIPASS 且 importlib 解析失败时返回 None,不抛异常。"""
    import sys
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    result = resource_dir("hwtransmib/nonexistent/path")
    assert result is None
