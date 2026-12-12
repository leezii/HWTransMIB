"""MIB 树的 QAbstractItemModel 实现。

两列:名称(带图标)、OID。树按 OID 层级组织。
用一个不可见根包装真实根,使顶层只显示 iso(1)。
"""
from __future__ import annotations

from typing import cast

from PySide6.QtCore import (
    QAbstractItemModel,
    QModelIndex,
    QPersistentModelIndex,
    Qt,
)

from hwtransmib.kernel.model import MibNode, NodeType
from hwtransmib.ui.icons import icon

# 节点类型 → 图标名(对应 resources/icons/*.svg)
#: 父节点子女数超过该值才建行号索引:窄节点线性扫描更快,也省内存
_WIDE_PARENT = 64

_ICON_NAME = {
    NodeType.MODULE: "module",
    NodeType.SUBTREE: "subtree",
    NodeType.SCALAR: "scalar",
    NodeType.TABLE: "table",
    NodeType.ROW: "row",
    NodeType.COLUMN: "column",
}


class MibTreeModel(QAbstractItemModel):
    """两列:节点名称(带图标)、OID。"""

    def __init__(self, root: MibNode) -> None:
        super().__init__()
        # 不可见根,使顶层只有一个节点
        self._invisible = MibNode(oid="", name="", node_type=NodeType.SUBTREE)
        self._invisible.children = [root]
        root.parent = self._invisible
        # 宽父节点的 子节点 id -> 行号 缓存(树是只读快照,无需失效)
        self._row_maps: dict[int, tuple[MibNode, dict[int, int]]] = {}

    def index(self, row, column, parent=QModelIndex()):
        if not self.hasIndex(row, column, parent):
            return QModelIndex()
        parent_node = self._node_from_index(parent)
        if row < 0 or row >= len(parent_node.children):
            return QModelIndex()
        child = parent_node.children[row]
        return self.createIndex(row, column, child)

    def parent(self, index: QModelIndex | QPersistentModelIndex = QModelIndex()) -> QModelIndex:  # type: ignore[override]
        if not index.isValid():
            return QModelIndex()
        node = self._node_from_index(cast(QModelIndex, index))
        parent = node.parent
        if parent is None or parent is self._invisible:
            return QModelIndex()
        return self.createIndex(self._row_of(parent), 0, parent)

    def rowCount(self, parent=QModelIndex()):
        return len(self._node_from_index(parent).children)

    def columnCount(self, parent=QModelIndex()):
        return 2

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        node = self._node_from_index(index)
        if role == Qt.ItemDataRole.DecorationRole and index.column() == 0:
            return icon(_ICON_NAME.get(node.node_type, ""))
        if role == Qt.ItemDataRole.DisplayRole:
            if index.column() == 0:
                return node.name
            return node.oid
        if role == Qt.ItemDataRole.UserRole:
            return node
        return None

    def headerData(self, section, orientation,
                   role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole and \
                orientation == Qt.Orientation.Horizontal:
            return ["节点", "OID"][section]
        return None

    def iter_oid_strings(self):
        """按深度优先产出所有 OID 字符串(列宽估算用,避免逐行测量)。

        只读遍历,不构造 QModelIndex;20 万节点约几十毫秒。
        """
        stack = [self._invisible]
        while stack:
            node = stack.pop()
            if node.oid:
                yield node.oid
            stack.extend(reversed(node.children))

    def _node_from_index(self, index) -> MibNode:
        if index.isValid():
            return index.internalPointer()
        return self._invisible

    def node_from_index(self, index) -> MibNode:
        """公开方法:UI 通过 index 取 MibNode。"""
        return self._node_from_index(index)

    def index_from_oid(self, oid: str) -> QModelIndex:
        """按完整 OID 查找对应的 QModelIndex(用于搜索跳转/收藏定位)。

        沿父链递归构造 index。找不到返回空 index。
        """
        node = self._invisible.children[0].find(oid) if self._invisible.children else None
        if node is None:
            return QModelIndex()
        return self._index_of_node(node)

    def _index_of_node(self, node: MibNode) -> QModelIndex:
        """递归构造指向 node 的 QModelIndex。"""
        if node.parent is None or node.parent is self._invisible:
            return self.index(0, 0)
        parent_idx = self._index_of_node(node.parent)
        return self.index(self._row_of(node), 0, parent_idx)

    def _row_of(self, node: MibNode) -> int:
        """node 在其父节点 children 中的行号。

        窄父节点直接 `list.index()`(少量元素比建字典更快);宽父节点(厂商
        MIB 里上千个兄弟并不罕见)先建一次 id→行号 映射,避免 Qt 每次调用
        `parent()` 都做 O(n) 扫描。树构建完成后视为只读快照,缓存无需失效。
        """
        parent = node.parent
        assert parent is not None
        siblings = parent.children
        if len(siblings) <= _WIDE_PARENT:
            return siblings.index(node)
        entry = self._row_maps.get(id(parent))
        if entry is None or entry[0] is not parent:
            entry = (parent, {id(child): i for i, child in enumerate(siblings)})
            self._row_maps[id(parent)] = entry
        return entry[1][id(node)]
