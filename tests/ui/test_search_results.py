"""搜索结果列表测试。"""
import threading

import pytest

from hwtransmib.kernel.model import MibNode, NodeType
from hwtransmib.persistence.user_data import UserData
from hwtransmib.services.import_service import ImportService
from hwtransmib.services.search_service import SearchService
from hwtransmib.ui.main_window import MainWindow
from hwtransmib.ui.mib_tree_model import MibTreeModel


@pytest.fixture
def make_window(fixtures_mibs_dir, tmp_path):
    def _make():
        imp = ImportService(extra_sources=[str(fixtures_mibs_dir)])
        return MainWindow(imp, UserData(base_dir=tmp_path))
    return _make


def _build_tree() -> MibNode:
    root = MibNode("1", "iso", NodeType.SUBTREE)
    a = MibNode("1.3.6.1.2.1.2.2.1.2", "ifDescr", NodeType.COLUMN, parent=root)
    b = MibNode("1.3.6.1.2.1.1.1", "sysDescr", NodeType.SCALAR, parent=root)
    root.children = [a, b]
    return root


def test_search_populates_results_list(make_window, qtbot):
    """搜索触发后,结果列表显示匹配项。"""
    w = make_window()
    qtbot.addWidget(w)
    w._model = MibTreeModel(_build_tree())
    w._tree.setModel(w._model)
    w._search_svc = SearchService(root=_build_tree())
    w._on_search("descr")
    qtbot.waitUntil(lambda: w._search_results.count() >= 2, timeout=3000)
    texts = [w._search_results.item(i).text()
             for i in range(w._search_results.count())]
    assert any("ifDescr" in t for t in texts)


def test_search_empty_query_clears_results(make_window, qtbot):
    """空查询清空结果列表。"""
    w = make_window()
    qtbot.addWidget(w)
    w._search_svc = SearchService(root=_build_tree())
    w._on_search("descr")
    qtbot.waitUntil(lambda: w._search_results.count() > 0, timeout=3000)
    w._on_search("")
    assert w._search_results.count() == 0


def test_search_result_click_selects_node(make_window, qtbot):
    """点击结果项跳转到节点。"""
    w = make_window()
    qtbot.addWidget(w)
    w._model = MibTreeModel(_build_tree())
    w._tree.setModel(w._model)
    w._search_svc = SearchService(root=_build_tree())
    w.show()
    w._on_search("ifDescr")
    qtbot.waitUntil(lambda: len(w._last_search_results) > 0, timeout=3000)
    w._search_results.setCurrentRow(0)
    w._on_search_result_activated()
    cur = w._tree.currentIndex()
    node = w._model.node_from_index(cur)
    assert node.name == "ifDescr"


def test_search_runs_off_ui_thread(make_window, qtbot, monkeypatch):
    """搜索必须在线程池里执行,避免大 MIB 库阻塞主线程。"""
    w = make_window()
    qtbot.addWidget(w)
    w._search_svc = SearchService(root=_build_tree())
    seen: dict[str, object] = {}
    original = w._search_svc.search

    def spy(query: str, limit: int = 100):
        seen["thread"] = threading.current_thread()
        return original(query, limit=limit)

    monkeypatch.setattr(w._search_svc, "search", spy)

    w._on_search("descr")

    qtbot.waitUntil(lambda: "thread" in seen, timeout=5000)
    assert seen["thread"] is not threading.main_thread()


def test_stale_search_results_are_discarded(make_window, qtbot):
    """连续输入时只呈现最后一次查询的结果,旧任务结果必须丢弃。"""
    w = make_window()
    qtbot.addWidget(w)
    w._model = MibTreeModel(_build_tree())
    w._tree.setModel(w._model)
    w._search_svc = SearchService(root=_build_tree())

    w._on_search("ifDescr")
    w._on_search("sysDescr")

    qtbot.waitUntil(
        lambda: w._search_results.count() > 0 and bool(w._last_search_results),
        timeout=5000,
    )
    texts = [
        w._search_results.item(i).text()
        for i in range(w._search_results.count())
        if "未找到" not in w._search_results.item(i).text()
    ]
    assert texts, "最后一次查询应产生结果"
    assert all("sysDescr" in text for text in texts)
