"""搜索结果列表测试。"""
import threading

from hwtransmib.kernel.model import MibNode, NodeType
from hwtransmib.services.search_service import SearchService
from hwtransmib.ui.mib_tree_model import MibTreeModel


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
    w._search_ctl.service = SearchService(root=_build_tree())
    w._search_ctl.search("descr")
    qtbot.waitUntil(lambda: w._search_results.count() >= 2, timeout=3000)
    texts = [w._search_results.item(i).text()
             for i in range(w._search_results.count())]
    assert any("ifDescr" in t for t in texts)


def test_search_empty_query_clears_results(make_window, qtbot):
    """空查询清空结果列表。"""
    w = make_window()
    qtbot.addWidget(w)
    w._search_ctl.service = SearchService(root=_build_tree())
    w._search_ctl.search("descr")
    qtbot.waitUntil(lambda: w._search_results.count() > 0, timeout=3000)
    w._search_ctl.search("")
    assert w._search_results.count() == 0


def test_search_result_click_selects_node(make_window, qtbot):
    """点击结果项跳转到节点。"""
    w = make_window()
    qtbot.addWidget(w)
    w._model = MibTreeModel(_build_tree())
    w._tree.setModel(w._model)
    w._search_ctl.service = SearchService(root=_build_tree())
    w.show()
    w._search_ctl.search("ifDescr")
    qtbot.waitUntil(lambda: len(w._search_ctl.nodes) > 0, timeout=3000)
    w._search_results.setCurrentRow(0)
    w._search_ctl.activate_current()
    cur = w._tree.currentIndex()
    node = w._model.node_from_index(cur)
    assert node.name == "ifDescr"


def test_search_runs_off_ui_thread(make_window, qtbot, monkeypatch):
    """搜索必须在线程池里执行,避免大 MIB 库阻塞主线程。"""
    w = make_window()
    qtbot.addWidget(w)
    w._search_ctl.service = SearchService(root=_build_tree())
    seen: dict[str, object] = {}
    original = w._search_ctl.service.search

    def spy(query: str, limit: int = 100):
        seen["thread"] = threading.current_thread()
        return original(query, limit=limit)

    monkeypatch.setattr(w._search_ctl.service, "search", spy)

    w._search_ctl.search("descr")

    qtbot.waitUntil(lambda: "thread" in seen, timeout=5000)
    assert seen["thread"] is not threading.main_thread()


def test_stale_search_results_are_discarded(make_window, qtbot):
    """连续输入时只呈现最后一次查询的结果,旧任务结果必须丢弃。"""
    w = make_window()
    qtbot.addWidget(w)
    w._model = MibTreeModel(_build_tree())
    w._tree.setModel(w._model)
    w._search_ctl.service = SearchService(root=_build_tree())

    w._search_ctl.search("ifDescr")
    w._search_ctl.search("sysDescr")

    qtbot.waitUntil(
        lambda: w._search_results.count() > 0 and bool(w._search_ctl.nodes),
        timeout=5000,
    )
    texts = [
        w._search_results.item(i).text()
        for i in range(w._search_results.count())
        if "未找到" not in w._search_results.item(i).text()
    ]
    assert texts, "最后一次查询应产生结果"
    assert all("sysDescr" in text for text in texts)


class _FakePool:
    """记录 clear/start 调用,不真正执行任务。"""

    def __init__(self) -> None:
        self.cleared = 0
        self.started = 0

    def clear(self) -> None:
        self.cleared += 1

    def start(self, task) -> None:
        self.started += 1


def test_new_search_discards_pending_tasks(make_window, qtbot):
    """派发新搜索前清掉排队中的旧查询。

    线程池只有一个线程,排队的旧查询会让最新结果排在它们之后才出来。
    """
    w = make_window()
    qtbot.addWidget(w)
    pool = _FakePool()
    w._search_ctl._pool = pool
    w._search_ctl.service = SearchService(root=_build_tree())

    w._search_ctl.search("a")
    w._search_ctl.search("ab")

    assert pool.cleared == 2
    assert pool.started == 2
