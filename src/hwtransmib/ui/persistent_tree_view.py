"""持久化展开状态的 QTreeView 子类。

QTreeView 的视图项(view items)是懒创建的:setExpanded 在子项尚未实例化时
只设置内部标志,视觉上不渲染(需点击/滚动才触发)。标准 setExpanded 恢复
在大树上因此失效。

解决方案:重写 rowsInserted——每当模型的行被插入(即 view item 创建)时,
检查该节点是否应展开,若是则展开。这与视图项创建时机绑定,确定性生效。
"""
from __future__ import annotations

from typing import cast

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, Qt
from PySide6.QtWidgets import QTreeView

from hwtransmib.ui.layout_persistence import MIN_NAME_WIDTH, MIN_OID_WIDTH


class PersistentTreeView(QTreeView):
    """在行插入时自动应用记录的展开状态。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        # 记录"应展开"的节点 OID 集合
        self._expanded_oids: set[str] = set()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fill_tree_width()

    def _fill_tree_width(self) -> None:
        """窗口宽度变化时让两列始终填满树区。

        变宽:名称列吸收全部新增宽度;变窄:先压名称列到最小宽度,
        再压 OID 列,仍不够时保留水平滚动条。
        """
        if self.model() is None or self.header().count() < 2:
            return
        viewport = self.viewport().width()
        if viewport <= 0:
            return
        w0, w1 = self.columnWidth(0), self.columnWidth(1)
        total = w0 + w1
        if total < viewport:
            w0 += viewport - total
        elif total > viewport:
            overflow = total - viewport
            shrink_name = min(overflow, max(0, w0 - MIN_NAME_WIDTH))
            w0 -= shrink_name
            overflow -= shrink_name
            if overflow > 0:
                w1 = max(MIN_OID_WIDTH, w1 - overflow)
        self.setColumnWidth(0, w0)
        self.setColumnWidth(1, w1)

    def set_expanded_oids(self, oids: set[str]) -> None:
        """设置应展开的节点 OID 集合,并对当前模型立即应用。

        自顶向下逐层 setExpanded,并对每个节点 scrollTo 强制 Qt 创建并
        渲染该节点的 view item。setExpanded 对未实例化的 item 只设标志,
        scrollTo 才是强制渲染的标准方法。
        """
        self._expanded_oids = set(oids)
        model = self.model()
        if model is None:
            return
        # 按 OID 深度排序(父先于子),逐个展开 + scrollTo 强制渲染
        for oid in sorted(self._expanded_oids):
            idx = self._find_index_by_oid(model, oid)
            if idx.isValid():
                self.setExpanded(idx, True)
                self.scrollTo(idx)

    def _find_index_by_oid(self, model, oid: str) -> QModelIndex:
        """在模型中按 OID 查找 QModelIndex。

        模型若有 index_from_oid 方法(MibTreeModel)则用它;否则遍历。
        """
        if hasattr(model, "index_from_oid"):
            return model.index_from_oid(oid)
        return QModelIndex()

    def expanded_oids(self) -> set[str]:
        return set(self._expanded_oids)

    def add_expanded(self, oid: str) -> None:
        self._expanded_oids.add(oid)

    def remove_expanded(self, oid: str) -> None:
        self._expanded_oids.discard(oid)

    def rowsInserted(self, parent: QModelIndex | QPersistentModelIndex,
                     start: int, end: int) -> None:
        """行插入时(视图项创建),自动展开应展开的节点。

        这是确定性渲染的关键:setExpanded 展开父节点会创建子项,
        触发本方法;在此检查新创建的子项是否也应展开,递归实例化。
        """
        super().rowsInserted(parent, start, end)
        model = self.model()
        if model is None:
            return
        parent_index = cast(QModelIndex, parent)
        for row in range(start, end + 1):
            child = model.index(row, 0, parent_index)
            if not child.isValid():
                continue
            oid = child.data(Qt.ItemDataRole.UserRole)
            if oid and oid in self._expanded_oids:
                self.setExpanded(child, True)
