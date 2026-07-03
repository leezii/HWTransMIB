"""icons.py SVG 图标加载测试。"""
from PySide6.QtGui import QIcon

from hwtransmib.ui.icons import _cache, icon


def test_icon_returns_qicon():
    """存在的图标名返回非空 QIcon。"""
    result = icon("module")
    assert isinstance(result, QIcon)
    assert not result.isNull()


def test_icon_caches():
    """同名图标二次调用返回缓存对象(同一 identity)。"""
    first = icon("scalar")
    second = icon("scalar")
    assert first is second  # 缓存命中,同一对象


def test_icon_missing_returns_empty():
    """不存在的图标名返回空 QIcon(null),不抛异常。"""
    result = icon("does-not-exist")
    assert isinstance(result, QIcon)
    assert result.isNull()


def test_icon_cache_isolated_between_tests():
    """清缓存后重新加载,确认缓存机制可重置(测试隔离)。"""
    _cache.pop("table", None)
    result = icon("table")
    assert not result.isNull()
