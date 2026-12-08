"""MIB 内核领域模型。纯 dataclass,无 Qt 依赖。"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class NodeType(Enum):
    """MIB 节点类型。决定节点能否构造 OID。"""
    MODULE = "module"        # 📦 MIB 模块根
    SUBTREE = "subtree"      # 📁 中间子树节点
    SCALAR = "scalar"        # 🟢 标量(0 索引, OID 固定)
    TABLE = "table"          # 🔴 表对象
    ROW = "row"              # 🔴 表行(entry)
    COLUMN = "column"        # 🟢 表列对象(可构造)


@dataclass
class IndexSpec:
    """表的索引列定义。"""
    column_name: str
    column_oid: str
    implied: bool
    syntax: str
    is_integer: bool = False  # 是否整数类型(含 TC 包装,如 InetVersion/InterfaceIndex)
    # 枚举值(名称,数字)列表;空表示无枚举(纯整数,如 InterfaceIndex)
    named_values: list[tuple[str, int]] = field(default_factory=list)
    # 编码类型:string / integer / enum / dateandtime
    value_kind: str = "string"


@dataclass
class MibNode:
    """MIB 树中的一个节点。解析完成后视为只读快照。"""
    oid: str
    name: str
    node_type: NodeType
    syntax: str | None = None
    access: str | None = None
    status: str | None = None
    description: str | None = None
    units: str | None = None
    parent: MibNode | None = None
    children: list[MibNode] = field(default_factory=list)
    module_name: str | None = None
    # 仅 TABLE/ROW 节点相关:该表的索引列定义
    index_specs: list[IndexSpec] | None = None

    @property
    def is_constructible(self) -> bool:
        """该节点是否可构造 OID(标量或表列对象)。"""
        return self.node_type in (NodeType.SCALAR, NodeType.COLUMN)

    def row_ancestor(self) -> MibNode | None:
        """最近的表行节点:自身是 ROW 时返回自身,否则沿父链向上找。"""
        node: MibNode | None = self
        while node is not None:
            if node.node_type == NodeType.ROW:
                return node
            node = node.parent
        return None

    def first_row_child(self) -> MibNode | None:
        """TABLE 节点的第一个 ROW 子节点(没有则 None)。"""
        for child in self.children:
            if child.node_type == NodeType.ROW:
                return child
        return None

    def index_specs_of(self) -> list[IndexSpec]:
        """自身或最近祖先定义的表索引规格(无则空列表)。"""
        node: MibNode | None = self
        while node is not None:
            if node.index_specs:
                return node.index_specs
            node = node.parent
        return []

    def find(self, oid: str) -> MibNode | None:
        """在本子树中按完整 OID 查找节点。"""
        if self.oid == oid:
            return self
        if not oid.startswith(self.oid + "."):
            return None
        for child in self.children:
            found = child.find(oid)
            if found is not None:
                return found
        return None
