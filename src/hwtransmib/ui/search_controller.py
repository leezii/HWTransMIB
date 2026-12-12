"""搜索区控制器:输入框 + 结果列表 + 线程池执行。

从 MainWindow 抽出的搜索流程:防抖由 SearchBox 负责,实际匹配在线程池里
执行,generation 用于丢弃过期结果。MainWindow 只负责布局与接收节点跳转。
"""
from __future__ import annotations

import logging

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtWidgets import QListWidget, QListWidgetItem

from hwtransmib.kernel.model import MibNode
from hwtransmib.kernel.search_index import SEARCH_LIMIT
from hwtransmib.services.search_service import SearchService
from hwtransmib.ui.icons import icon
from hwtransmib.ui.search_box import SearchBox

logger = logging.getLogger(__name__)

_DIM_LABEL = {"name": "名称", "oid": "OID", "description": "描述"}


class _SearchSignals(QObject):
    """搜索任务回主线程用的信号载体(由控制器持有,避免随任务析构)。"""

    finished = Signal(int, list)


class _SearchTask(QRunnable):
    """在线程池中执行一次搜索,结果通过信号排队回主线程。

    搜索是纯 CPU 计算(遍历 SearchIndex),不触碰 Qt 对象;带回的
    SearchResult 只在主线程被使用。generation 用于丢弃过期任务的结果。
    """

    def __init__(
        self,
        service: SearchService,
        query: str,
        generation: int,
        signals: _SearchSignals,
    ) -> None:
        super().__init__()
        self._service = service
        self._query = query
        self._generation = generation
        self._signals = signals

    def run(self) -> None:
        try:
            results = self._service.search(self._query)
        except Exception:  # 搜索失败不应拖垮应用,降级为空结果
            logger.exception("搜索失败: %s", self._query)
            results = []
        self._signals.finished.emit(self._generation, results)


class SearchController(QObject):
    """搜索输入框 + 结果列表 + 异步执行。"""

    #: 自动跳转到首个结果
    node_selected = Signal(object)
    #: 结果节点列表(供窗口记录当前结果,便于点击跳转)
    results_changed = Signal(list)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.box = SearchBox()
        self.results = QListWidget()
        self.results.setMaximumHeight(160)
        self.results.setVisible(False)
        self.results.itemClicked.connect(lambda *_: self.activate_current())
        self.results.itemActivated.connect(lambda *_: self.activate_current())

        self._service: SearchService | None = None
        self._generation = 0
        self._nodes: list[MibNode] = []
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._signals = _SearchSignals(self)
        self._signals.finished.connect(self._on_finished)
        self.box.search_requested.connect(self.search)

    # ---- 对外 API ----

    @property
    def service(self) -> SearchService | None:
        return self._service

    @service.setter
    def service(self, value: SearchService | None) -> None:
        self._service = value
        # 索引已换,在途结果作废
        self._generation += 1

    @property
    def nodes(self) -> list[MibNode]:
        """最近一次结果对应的节点列表。"""
        return self._nodes

    def search(self, query: str) -> None:
        """搜索入口:清空/派发到线程池,结果在 _on_finished 填充。"""
        self._generation += 1
        generation = self._generation
        query = query.strip()
        if self._service is None or not query:
            self.results.clear()
            self.results.setVisible(False)
            self._nodes = []
            self.results_changed.emit([])
            return
        # 丢弃尚未开始的旧查询:线程池只有一个线程,排队的旧查询会让这次
        # 结果排在它们之后才出来。正在执行的那个无法中断,但 generation
        # 已作废,其结果会被丢弃。
        self._pool.clear()
        self._pool.start(_SearchTask(self._service, query, generation, self._signals))

    def invalidate(self) -> None:
        """索引重建后作废在途搜索结果。"""
        self._generation += 1

    # ---- 内部 ----

    def _on_finished(self, generation: int, results: list) -> None:
        if generation != self._generation:
            return
        self._nodes = [r.node for r in results]
        self.results.clear()
        for r in results:
            dims = " ".join(_DIM_LABEL[d] for d in r.matched)
            item = QListWidgetItem(f"{r.node.name} ({r.node.oid}) [{dims}]")
            item.setIcon(icon("scalar" if r.node.is_constructible else "subtree"))
            self.results.addItem(item)
        if results:
            self.node_selected.emit(results[0].node)
            if len(results) >= SEARCH_LIMIT:
                hint = QListWidgetItem(f"仅显示前 {SEARCH_LIMIT} 条结果,请细化关键词")
                hint.setFlags(hint.flags() & ~Qt.ItemFlag.ItemIsEnabled)
                self.results.addItem(hint)
        else:
            hint = QListWidgetItem("未找到匹配节点")
            hint.setFlags(hint.flags() & ~Qt.ItemFlag.ItemIsEnabled)
            self.results.addItem(hint)
        self.results.setVisible(True)
        self.results_changed.emit(list(self._nodes))

    def activate_current(self) -> None:
        """跳到当前选中的结果节点(点击/回车)。"""
        row = self.results.currentRow()
        if 0 <= row < len(self._nodes):
            self.node_selected.emit(self._nodes[row])
